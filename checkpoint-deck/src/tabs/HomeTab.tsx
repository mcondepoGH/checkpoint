import { ReactNode, useEffect, useState } from "react";
import { ButtonItem, Field, PanelSection, PanelSectionRow } from "@decky/ui";
import { testConnection } from "../api/callables";
import { CrashNotices } from "../components/CrashNotices";
import { Bar, LongText, MUTED, RunList, StatusBadge, WRAP } from "../components/ui";
import { getLastNotice } from "../events/autosync";
import { capture } from "../events/capture";
import { setShared } from "../state/shared";
import { FIRST_CHECKING, FIRST_TEXT, FIRST_TITLE, HOME_CONNECTION, HOME_HUB, HOME_LAST_SYNC, HOME_NEVER_SYNCED, HOME_PENDING_NONE, HOME_SEE_SUGGESTIONS, HOME_UNCONF_HELP, HOME_UNCONF_TITLE, SYNC_ALL, SYNC_CANCEL, SYNC_PER_GAME, SYNC_PROGRESS_TITLE, SYNC_REST, VER_CHECKING, lastNoticeText, pendingParts } from "../texts";
import { describe, describePing, progressText } from "../utils/describe";
import { canSyncRest, conflictGames, countStates, errorGames, homeStatus, latestSync, progressRows, syncBlockReason, whenText } from "../utils/panel";
import { Ctx } from "./ctx";

// Tarjeta de una tarea en marcha: texto, barra, lista por juego (solo en «Sincronizar todo») y Cancelar
export function RunCard({ ctx }: { ctx: Ctx }) {
  const { sync } = ctx;
  const pct = sync.total > 0 ? (sync.done / sync.total) * 100 : 0;
  const all = sync.kind === "sync_all" && (sync.plan?.length ?? 0) > 1;
  return (
    <PanelSection title={SYNC_PROGRESS_TITLE}>
      <PanelSectionRow>
        <div style={WRAP}>{progressText(sync, sync.games)}</div>
      </PanelSectionRow>
      <PanelSectionRow>
        <Bar pct={pct} />
      </PanelSectionRow>
      {all && (
        <PanelSectionRow>
          <div style={{ width: "100%" }}>
            <div style={MUTED}>{SYNC_PER_GAME}</div>
            <RunList rows={progressRows(sync.plan ?? [], sync.results ?? {}, sync.game, ctx.names, false)} />
          </div>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={ctx.cancel}>
          {SYNC_CANCEL}
        </ButtonItem>
      </PanelSectionRow>
    </PanelSection>
  );
}

// «Sincronizar todo» + qué hay pendiente + «Sincronizar los demás juegos» si hay un juego abierto
export function SyncBlock({ ctx }: { ctx: Ctx }) {
  const why = syncBlockReason(ctx.gate);
  const c = countStates(ctx.sync.games);
  const parts = pendingParts(c);
  const syncable = ctx.sync.games.some((g) => g.enabled);
  return (
    <PanelSection>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={!!why || ctx.preparing || !syncable} onClick={ctx.syncAllClick} description={why ?? (parts.length ? parts.join(" · ") : HOME_PENDING_NONE)}>
          {ctx.preparing ? FIRST_CHECKING : SYNC_ALL}
        </ButtonItem>
      </PanelSectionRow>
      {canSyncRest(ctx.gate) && (
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={ctx.syncRestClick}>
            {SYNC_REST}
          </ButtonItem>
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}

// ---- Inicio ----
export function HomeTab({ ctx, form }: { ctx: Ctx; form: ReactNode }) {
  const { state, sync, sh } = ctx;
  const [ping, setPing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(getLastNotice());
  useEffect(() => {
    const t = setInterval(() => setNotice(getLastNotice()), 1000);
    return () => clearInterval(t);
  }, []);
  const check = async () => {
    setBusy(true);
    setPing(VER_CHECKING);
    try {
      const p = await testConnection();
      setPing(describePing(p));
      setShared({ ...(p.result === "connection" ? { online: false } : p.result === "ok" ? { online: true } : {}), ...(p.compat ? { compat: p.compat } : {}) });
    } catch (e) {
      capture("probar la conexión")(e);
    } finally {
      setBusy(false);
    }
  };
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
        <PanelSectionRow>
          <Field label={state.device ?? state.device_name} description={describe(state)} focusable>
            <StatusBadge badge={badge} />
          </Field>
        </PanelSectionRow>
        <PanelSectionRow>
          <div style={MUTED}>{HOME_HUB(state.hub_url)}</div>
        </PanelSectionRow>
        <PanelSectionRow>
          <div style={MUTED}>{(() => { const at = latestSync(sync.games); return at === null ? HOME_NEVER_SYNCED : HOME_LAST_SYNC(whenText(at)); })()}</div>
        </PanelSectionRow>
      </PanelSection>
      {sync.running ? <RunCard ctx={ctx} /> : sh.firstSync && !sh.summary ? (
        <PanelSection title={FIRST_TITLE}>
          <PanelSectionRow>
            <div style={WRAP}>{FIRST_TEXT}</div>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={!!syncBlockReason(ctx.gate) || ctx.preparing} onClick={ctx.syncAllClick} description={syncBlockReason(ctx.gate) ?? undefined}>
              {ctx.preparing ? FIRST_CHECKING : SYNC_ALL}
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      ) : <SyncBlock ctx={ctx} />}
      {pend > 0 && (
        <PanelSection title={HOME_UNCONF_TITLE(pend)}>
          <PanelSectionRow>
            <div style={WRAP}>{HOME_UNCONF_HELP}</div>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => ctx.setTab("sugg")}>
              {HOME_SEE_SUGGESTIONS}
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      )}
      <PanelSection title="Avisos">
        <PanelSectionRow>
          <LongText>{lastNoticeText(notice)}</LongText>
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title={HOME_CONNECTION}>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy} onClick={check}>
            Probar conexión
          </ButtonItem>
        </PanelSectionRow>
        {ping && (
          <PanelSectionRow>
            <div role="status" style={WRAP}>{ping}</div>
          </PanelSectionRow>
        )}
      </PanelSection>
      {form}
    </>
  );
}
