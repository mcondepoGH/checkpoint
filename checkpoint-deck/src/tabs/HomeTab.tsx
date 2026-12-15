import { ReactNode, useEffect, useState } from "react";
import { PanelSection, PanelSectionRow } from "@decky/ui";
import { CrashNotices } from "../components/CrashNotices";
import { ConnectionCheck, useConnectionCheck } from "../components/ConnectionCheck";
import { SyncBlock, RunCard } from "../components/SyncCards";
import { BadgeField, HelpButtonRow, LongText, MUTED } from "../components/ui";
import { getLastNotice } from "../events/autosync";
import { subscribe } from "../state/tick";
import { FIRST_CHECKING, FIRST_TEXT, FIRST_TITLE, HOME_CONNECTION, HOME_HUB, HOME_LAST_SYNC, HOME_NEVER_SYNCED, HOME_SEE_SUGGESTIONS, HOME_UNCONF_HELP, HOME_UNCONF_TITLE, SYNC_ALL, lastNoticeText } from "../texts";
import { describe } from "../utils/describe";
import { conflictGames, errorGames, homeStatus, latestSync, syncBlockReason, whenText } from "../utils/panel";
import { Ctx } from "./ctx";

// ---- Inicio ----
export function HomeTab({ ctx, form }: { ctx: Ctx; form: ReactNode }) {
  const { state, sync, sh } = ctx;
  const conn = useConnectionCheck();
  const [notice, setNotice] = useState(getLastNotice());
  useEffect(() => {
    return subscribe(() => setNotice(getLastNotice()));
  }, []);
  const badge = homeStatus({
    link: state.status,
    online: ctx.online,
    outdated: ctx.outdated,
    playing: ctx.playing,
    running: sync.running,
    conflicts: conflictGames(sync.games).length,
    errors: errorGames(sync.games).length,
  });
  const pend = sync.unconfigured.length;
  return (
    <>
      <CrashNotices />
      <PanelSection title="Dispositivo">
        <BadgeField label={state.device ?? state.device_name} description={describe(state)} badge={badge} />
        <PanelSectionRow>
          <div style={MUTED}>{HOME_HUB(state.hub_url)}</div>
        </PanelSectionRow>
        <PanelSectionRow>
          <div style={MUTED}>{(() => { const at = latestSync(sync.games); return at === null ? HOME_NEVER_SYNCED : HOME_LAST_SYNC(whenText(at)); })()}</div>
        </PanelSectionRow>
      </PanelSection>
      {sync.running ? <RunCard ctx={ctx} /> : sh.firstSync && !sh.summary ? (
        <PanelSection title={FIRST_TITLE}>
          <HelpButtonRow help={FIRST_TEXT} label={ctx.preparing ? FIRST_CHECKING : SYNC_ALL} disabled={!!syncBlockReason(ctx.gate) || ctx.preparing} onClick={ctx.syncAllClick} description={syncBlockReason(ctx.gate) ?? undefined} />
        </PanelSection>
      ) : <SyncBlock ctx={ctx} />}
      {pend > 0 && (
        <PanelSection title={HOME_UNCONF_TITLE(pend)}>
          <HelpButtonRow help={HOME_UNCONF_HELP} label={HOME_SEE_SUGGESTIONS} onClick={() => ctx.setTab("sugg")} />
        </PanelSection>
      )}
      <PanelSection title="Avisos">
        <PanelSectionRow>
          <LongText>{lastNoticeText(notice)}</LongText>
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title={HOME_CONNECTION}>
        <ConnectionCheck check={conn.check} ping={conn.ping} disabled={conn.busy} />
      </PanelSection>
      {form}
    </>
  );
}
