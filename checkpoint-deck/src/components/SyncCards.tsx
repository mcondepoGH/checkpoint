import { ButtonItem, PanelSection, PanelSectionRow } from "@decky/ui";
import { FIRST_CHECKING, HOME_PENDING_NONE, SYNC_ALL, SYNC_CANCEL, SYNC_PER_GAME, SYNC_PROGRESS_TITLE, SYNC_REST, pendingParts } from "../texts";
import { progressText } from "../utils/describe";
import { canSyncRest, countStates, progressRows, syncBlockReason } from "../utils/panel";
import { Ctx } from "../tabs/ctx";
import { Bar, MUTED, RunList, WRAP } from "./ui";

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
