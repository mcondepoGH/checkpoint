import { useEffect, useRef, useState } from "react";
import { ButtonItem, DialogButton, Field, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { FaChevronDown, FaChevronUp } from "react-icons/fa";
import { changeGamePath, folderInfo, gameDetail, getGamePaths, getSyncState, ignoreSuggestion, listGames, refreshLibrary, resolveConflict, setGameEnabled, suggestChanges, syncGame } from "../api/callables";
import { ChangedItem, GameDetailData, GameRow } from "../api/types";
import { RunCard, SyncBlock } from "../components/SyncCards";
import { BadgeField, Callout, LINE, Note, MUTED, PathRow, SPACE, StatusBadge, TYPE, WRAP, confirm, showToast } from "../components/ui";
import { capture, pickerListeners } from "../events/capture";
import { CHANGED_IGNORE, CHANGED_TITLE, CHANGED_USE, CHANGE_FOLDER, CHANGE_FOLDER_HELP, CHANGE_UNDO, CHECK_HELP, CHECK_LABEL, DETAIL_ERROR, DETAIL_FOLDER_MISSING, DETAIL_HISTORY_NOTE, DETAIL_LAST_COPY, DETAIL_LOADING, DETAIL_NO_COPY, DETAIL_SIZE, FOLDER_CHANGED_TOAST, FOLDER_RESTORED_TOAST, GAMES_INTRO, GAME_BACK, GAME_DETAIL, GAME_ENABLED, GAME_ENABLED_HELP, GAME_FOLDER, GAME_OPEN_HINT, NewFolderInfo, OPEN_NOW, PICKER_FAIL_DETAIL, RESOLVE_DEVICE_LABEL, RESOLVE_HELP, RESOLVE_HUB_LABEL, SEARCH_HELP, SEARCH_LABEL, SYNC_ALL, TOGGLE_HELP, changeConfirm, changeError, filesText, formatDate, formatSize, gameError, newFolderInfoOf, resolveConfirm, syncError } from "../texts";
import { browseFolder } from "../utils/browse";
import { gameText, lastText } from "../utils/describe";
import { FolderChanges, canSync, changeFolderBlock, errorOnCard, gameBadge, gameExpanded, syncBlockReason, whenText } from "../utils/panel";
import { Ctx } from "./ctx";

// ---- Juegos ----
type Changed = ChangedItem;

// Cambio de carpeta de un juego ya configurado. El estado (último cambio para «Deshacer», último error) vive en módulo: el detalle se
// desmonta al «Volver» y el panel entero puede estar desmontado cuando el selector resuelve y se llama a `askFolder`.
const folders = new FolderChanges();
let detailGame: string | null = null; // detalle desde el que se abrió el selector: el panel remontado vuelve a él (solo una vez)

/** Repinta el componente cuando cambia el estado de `folders`; `onKind` además recibe de qué tipo fue (para recargar datos). */
function useFolders(onKind?: (kind: "changed" | "error") => void): void {
  const [, setTick] = useState(0);
  const cb = useRef(onKind);
  cb.current = onKind;
  useEffect(
    () =>
      folders.subscribe((k) => {
        setTick((n) => n + 1);
        cb.current?.(k);
      }),
    [],
  );
}

/** Aplica el cambio (o su Deshacer, que es la misma llamada con la ruta anterior). Nunca lanza: el resultado va a `folders` y a un toast. */
async function applyFolder(g: { id: string; name: string }, path: string, opts: { fromSuggestion?: boolean; undo?: boolean } = {}): Promise<void> {
  folders.clearError(g.id);
  try {
    const r = await changeGamePath(g.id, path);
    if (!r.ok || typeof r.path !== "string") {
      folders.fail(g.id, changeError(r, !!opts.fromSuggestion));
      return;
    }
    if (opts.undo) folders.undone(g.id);
    else folders.applied(g.id, { path: r.path, previous: r.previous ?? null });
    showToast("ok", opts.undo ? FOLDER_RESTORED_TOAST : FOLDER_CHANGED_TOAST);
  } catch (e) {
    capture("cambiar la carpeta del juego")(e);
    folders.fail(g.id, changeError({ error: "unexpected" }));
  }
}

/** Modal de confirmación del cambio de carpeta; al aceptar se aplica. `info`: lo que se sabe de la carpeta nueva (sugerida, o medida con `folder_info`). */
function askFolder(g: { id: string; name: string }, current: string | null, next: string, fromSuggestion: boolean, info?: NewFolderInfo): void {
  const c = changeConfirm(g.name, current, next, info);
  confirm(c, () => {
    applyFolder(g, next, { fromSuggestion }).catch(capture("cambiar la carpeta del juego"));
  });
}
const suggestedInfo = (c: ChangedItem): NewFolderInfo | undefined => (typeof c.files === "number" ? { size: c.size, files: c.files, mtime: c.mtime } : undefined);

function GameDetail({ ctx, g, changed, current, onBack, onIgnore, toggle }: { ctx: Ctx; g: GameRow; changed: Changed | undefined; current: string | null; onBack: () => void; onIgnore: (c: Changed) => void; toggle: (g: GameRow, on: boolean) => void }) {
  const [d, setD] = useState<GameDetailData | null>(null);
  const [failed, setFailed] = useState(false);
  const [rev, setRev] = useState(0); // sube al cambiar la carpeta: se vuelve a medir
  const [pickerFailed, setPickerFailed] = useState(false); // el selector de Decky no pudo abrir la carpeta (fallo conocido)
  useEffect(() => {
    const f = () => setPickerFailed(true);
    pickerListeners.add(f);
    return () => {
      pickerListeners.delete(f);
    };
  }, []);
  useFolders((k) => {
    if (k === "changed") setRev((n) => n + 1);
  });
  useEffect(() => {
    let live = true;
    gameDetail(g.id)
      .then((r) => {
        if (live) (r.ok ? setD(r) : setFailed(true));
      })
      .catch((e) => {
        capture("detalle del juego")(e);
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
  }, [g.id, rev]);
  const busy = ctx.sync.running;
  const block = changeFolderBlock({ playing: ctx.playing === g.name, busy });
  const here = d?.path ?? current;
  const undo = folders.undoOf(g.id);
  const pick = async () => {
    folders.clearError(g.id);
    setPickerFailed(false);
    detailGame = g.id;
    const picked = await browseFolder(here ?? "", () => undefined);
    detailGame = null;
    if (!picked) return;
    let info: NewFolderInfo | undefined;
    try {
      info = newFolderInfoOf(await folderInfo(picked)); // si falla, el modal va solo con la ruta: el error real lo da `change_game_path`
    } catch (e) {
      capture("medir la carpeta nueva")(e);
    }
    askFolder(g, here, picked, false, info);
  };
  const badge = gameBadge(g.state, g.enabled);
  const f = d?.folder;
  const can = canSync(g, busy, ctx.playing, ctx.gate);
  return (
    <>
      <PanelSection title={g.name}>
        <BadgeField badge={badge} description={g.enabled ? gameText(g) : "Desactivado"} />
        <PanelSectionRow>
          <ToggleField label={GAME_ENABLED} description={GAME_ENABLED_HELP} checked={g.enabled} disabled={busy} onChange={(on: boolean) => toggle(g, on)} />
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title={GAME_FOLDER}>
        <PanelSectionRow>
          <PathRow path={d?.path ?? "—"} />
        </PanelSectionRow>
        {!d && !failed && <Note kind="status">{DETAIL_LOADING}</Note>}
        {failed && <Note kind="error">{DETAIL_ERROR}</Note>}
        {d && f && !f.exists && <Note kind="info">{DETAIL_FOLDER_MISSING}</Note>}
        {f?.exists && (
          <PanelSectionRow>
            <Field label={DETAIL_SIZE} focusable>
              {`${formatSize(f.size)} · ${filesText(f.files, f.truncated)}`}
            </Field>
          </PanelSectionRow>
        )}
        {f?.exists && (
          <PanelSectionRow>
            <Field label="Modificada" focusable>
              {formatDate(f.mtime)}
            </Field>
          </PanelSectionRow>
        )}
        {d && (
          <PanelSectionRow>
            <Field label={DETAIL_LAST_COPY} focusable>
              {d.last ? whenText(d.last.at) : DETAIL_NO_COPY}
            </Field>
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <div style={MUTED}>{DETAIL_HISTORY_NOTE}</div>
        </PanelSectionRow>
      </PanelSection>
      {changed && (
        <PanelSection>
          <PanelSectionRow>
            <Callout tone="info" title={CHANGED_TITLE}>
              <PathRow path={changed.path} />
              <div style={MUTED}>{`${formatSize(changed.size)} · ${filesText(changed.files)} · ${formatDate(changed.mtime)}`}</div>
            </Callout>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={block.disabled} description={block.hint ?? undefined} onClick={() => askFolder(g, here, changed.path, true, suggestedInfo(changed))}>
              {CHANGED_USE}
            </ButtonItem>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => onIgnore(changed)}>
              {CHANGED_IGNORE}
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      )}
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!can} onClick={ctx.run(() => syncGame(g.id))}>
            Sincronizar
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={block.disabled} description={block.hint ?? CHANGE_FOLDER_HELP} onClick={pick}>
            {CHANGE_FOLDER}
          </ButtonItem>
        </PanelSectionRow>
        {undo && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={block.disabled} description={block.hint ?? undefined} onClick={() => applyFolder(g, undo.previous, { undo: true })}>
              {CHANGE_UNDO}
            </ButtonItem>
          </PanelSectionRow>
        )}
        {pickerFailed && (
          <Note kind="error">{PICKER_FAIL_DETAIL}</Note>
        )}
        {folders.errorOf(g.id) && (
          <Note kind="error">{folders.errorOf(g.id)}</Note>
        )}
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onBack}>
            {GAME_BACK}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}

// Tarjetas de «Juegos» desplegadas o plegadas por el usuario (solo en memoria: se pierde al recargar el plugin)
const gameOpen = new Map<string, boolean>();

export function GamesTab({ ctx }: { ctx: Ctx }) {
  const { sync, setSync } = ctx;
  const [toggleError, setToggleError] = useState<string | null>(null);
  const [paths, setPaths] = useState<Record<string, string | null>>({});
  const [changes, setChanges] = useState<Record<string, Changed>>({});
  const [detail, setDetail] = useState<string | null>(() => {
    const back = detailGame; // vuelve al detalle si el panel se desmontó con el selector abierto
    detailGame = null;
    return back;
  });
  const [, setTick] = useState(0); // repinta al plegar o desplegar (el estado vive en `gameOpen`)
  const busy = sync.running;
  // El error general que es el de un juego ya sale en la tarjeta de ese juego: no se repite en la fila general
  const onCard = errorOnCard(sync.games, sync.error, sync.error_params, (g) => gameExpanded(g, gameOpen.get(g.id)));

  // Carpetas configuradas (se piden aparte: el estado de la tarea no lleva rutas) y carpetas distintas sugeridas
  const ids = sync.games.map((g) => g.id).join(",");
  const askedChanges = useRef("");
  useEffect(() => {
    if (busy || ids === "") return;
    let live = true;
    getGamePaths()
      .then((r) => {
        if (live && r.ok) setPaths(r.paths);
      })
      .catch(capture("carpetas de los juegos"));
    if (askedChanges.current === ids) return () => { live = false; }; // el escaneo del manifiesto es lo más caro: una vez por lista de juegos
    askedChanges.current = ids;
    suggestChanges()
      .then((r) => {
        if (live && r.ok) setChanges(Object.fromEntries((r.items ?? []).map((c) => [c.game, c])));
      })
      .catch(capture("carpetas distintas sugeridas"));
    return () => {
      live = false;
    };
  }, [ids, busy]);

  // Tras cambiar la carpeta (o deshacerlo): carpetas, estado del juego («unknown») y sugerencias de nuevo
  useFolders((k) => {
    if (k !== "changed") return;
    getGamePaths().then((r) => r.ok && setPaths(r.paths)).catch(capture("carpetas de los juegos"));
    getSyncState().then(setSync).catch(capture("estado de los juegos"));
    suggestChanges()
      .then((r) => r.ok && setChanges(Object.fromEntries((r.items ?? []).map((c) => [c.game, c]))))
      .catch(capture("carpetas distintas sugeridas"));
  });

  const toggle = (g: GameRow, on: boolean) => {
    setToggleError(null);
    const put = (enabled: boolean) => setSync({ ...sync, games: sync.games.map((x) => (x.id === g.id ? { ...x, enabled } : x)) });
    put(on); // se refleja ya en pantalla; si el hub no lo acepta se deshace y se explica
    setGameEnabled(g.id, on)
      .then((r) => {
        if (!r.ok) {
          setToggleError(`${g.name}: ${gameError(r)}`);
          put(!on);
        }
      })
      .catch((e) => {
        capture("activar o desactivar un juego")(e);
        setToggleError(`${g.name}: ${gameError({ error: "unexpected" })}`);
        put(!on);
      });
  };

  const ignore = (c: Changed) => {
    setChanges((m) => {
      const { [c.game]: _, ...rest } = m;
      return rest;
    });
    ignoreSuggestion(c.game, c.path).catch(capture("ignorar la sugerencia"));
  };

  // Conflicto de datos: pide confirmar (el cambio sobrescribe un lado) y entonces resuelve y sincroniza al momento
  const askResolve = (g: GameRow, winner: "hub" | "device") => {
    const c = resolveConfirm(winner, g.name);
    confirm(c, () => {
      ctx.run(() => resolveConflict(g.id, winner))();
    });
  };

  const open = detail ? sync.games.find((g) => g.id === detail) : undefined;
  if (open) return <GameDetail ctx={ctx} g={open} changed={changes[open.id]} current={paths[open.id] ?? null} onBack={() => setDetail(null)} onIgnore={ignore} toggle={toggle} />;

  // Con un juego abierto solo ese no se sincroniza a mano (se sincroniza solo al cerrarlo); el resto sí
  return (
    <>
      <PanelSection title="Juegos en el hub">
        <Note kind="info">{GAMES_INTRO}</Note>
      </PanelSection>
      {busy ? <RunCard ctx={ctx} /> : <SyncBlock ctx={ctx} />}
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy || !ctx.online} onClick={ctx.run(refreshLibrary)} description={SEARCH_HELP}>
            {SEARCH_LABEL}
          </ButtonItem>
        </PanelSectionRow>
        {sync.summary && sync.kind === "refresh" && (
          <Note kind="info">
            Encontrados {sync.summary.found} juegos en la Deck. Asociados ahora: {sync.summary.associated}. Ya estaban asociados: {sync.summary.unchanged}. Pendientes de aceptar en el hub:{" "}
            {sync.summary.suggested}. Sin coincidencia en el hub: {sync.summary.ignored}.
          </Note>
        )}
        {!busy && sync.error && !onCard && <Note kind="error">{syncError(sync.error, sync.error_params)}</Note>}
        {!busy && sync.error && sync.error_detail && <Note kind="error">Detalle: {sync.error_detail}</Note>}
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy || !ctx.online} onClick={ctx.run(listGames)} description={CHECK_HELP}>
            {CHECK_LABEL}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      <PanelSection>
        {sync.games.length === 0 && !busy && !sync.error && (
          <Note kind="info">Ningún juego de esta Deck en el hub. Busca juegos de Steam: podrás configurar aquí los que falten.</Note>
        )}
        {sync.games.length > 0 && <Note kind="info">{TOGGLE_HELP}</Note>}
        {toggleError && <Note kind="error">{toggleError}</Note>}
      </PanelSection>
      {sync.games.map((g) => {
        const badge = gameBadge(g.state, g.enabled);
        const path = paths[g.id];
        const ch = changes[g.id];
        const openNow = ctx.playing === g.name;
        const expanded = gameExpanded(g, gameOpen.get(g.id));
        const block = changeFolderBlock({ playing: openNow, busy });
        const last = lastText(g, g.last_at ? whenText(g.last_at) : undefined);
        return (
          <PanelSection key={g.id}>
            {/* Cabecera: solo nombre + estado (+ «Abierto ahora»). Es un botón (foco de mando, A / toque) que pliega o despliega la tarjeta. */}
            <div style={{ borderBottom: `1px solid ${LINE}`, paddingBottom: SPACE.md, marginBottom: SPACE.md }}>
              <DialogButton
                aria-expanded={expanded}
                onClick={() => {
                  gameOpen.set(g.id, !expanded);
                  setTick((n) => n + 1);
                }}
                style={{ width: "100%", height: "auto", minHeight: 52, padding: `${SPACE.md}px 12px`, display: "flex", alignItems: "center", gap: SPACE.md, textAlign: "left" }}
              >
                <span style={{ ...WRAP, flex: "1 1 120px", minWidth: 0, ...TYPE.subtitle, lineHeight: 1.3 }}>{g.name}</span>
                <span style={{ display: "flex", flex: "0 1 auto", flexWrap: "wrap", justifyContent: "flex-end", alignItems: "center", gap: SPACE.md }}>
                  {openNow && <StatusBadge badge={{ tone: "info", label: OPEN_NOW }} />}
                  <StatusBadge badge={badge} />
                </span>
                <span aria-hidden="true" style={{ flex: "0 0 auto", display: "flex" }}>{expanded ? <FaChevronUp /> : <FaChevronDown />}</span>
              </DialogButton>
            </div>
            {expanded && (
              <>
                <PanelSectionRow>
                  <ToggleField
                    label={GAME_ENABLED}
                    description={`${g.appid ? `N.º de Steam: ${g.appid}. ` : "Sin juego de Steam asociado. "}${g.enabled ? gameText(g) : "Desactivado"}`}
                    checked={g.enabled}
                    disabled={busy}
                    onChange={(on: boolean) => toggle(g, on)}
                  />
                </PanelSectionRow>
                {path && (
                  <PanelSectionRow>
                    <PathRow label={GAME_FOLDER} path={path} />
                  </PanelSectionRow>
                )}
                {last && <Note kind="info">{last}</Note>}
                {g.enabled && g.state === "conflict" && (
                  <>
                    <Note kind="info">{RESOLVE_HELP}</Note>
                    {(["hub", "device"] as const).map((w) => (
                      <PanelSectionRow key={w}>
                        <ButtonItem layout="below" disabled={busy} onClick={() => askResolve(g, w)}>
                          {w === "hub" ? RESOLVE_HUB_LABEL : RESOLVE_DEVICE_LABEL}
                        </ButtonItem>
                      </PanelSectionRow>
                    ))}
                  </>
                )}
                {ch && (
                  <>
                    <PanelSectionRow>
                      <Callout tone="info" title={CHANGED_TITLE}>
                        <PathRow path={ch.path} />
                      </Callout>
                    </PanelSectionRow>
                    <PanelSectionRow>
                      <ButtonItem layout="below" disabled={block.disabled} description={block.hint ?? undefined} onClick={() => askFolder(g, path ?? null, ch.path, true, suggestedInfo(ch))}>
                        {CHANGED_USE}
                      </ButtonItem>
                    </PanelSectionRow>
                    <PanelSectionRow>
                      <ButtonItem layout="below" onClick={() => ignore(ch)}>
                        {CHANGED_IGNORE}
                      </ButtonItem>
                    </PanelSectionRow>
                    {folders.errorOf(g.id) && (
                      <Note kind="error">{folders.errorOf(g.id)}</Note>
                    )}
                  </>
                )}
                <PanelSectionRow>
                  <ButtonItem layout="below" disabled={!canSync(g, busy, ctx.playing, ctx.gate) || g.state === "conflict"} onClick={ctx.run(() => syncGame(g.id))}>
                    Sincronizar
                  </ButtonItem>
                </PanelSectionRow>
                {openNow && <Note kind="info">{GAME_OPEN_HINT}</Note>}
                <PanelSectionRow>
                  <ButtonItem layout="below" onClick={() => setDetail(g.id)}>
                    {GAME_DETAIL}
                  </ButtonItem>
                </PanelSectionRow>
              </>
            )}
          </PanelSection>
        );
      })}
      {sync.games.length > 1 && (
        <PanelSection>
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={busy || !!syncBlockReason(ctx.gate) || ctx.preparing} onClick={ctx.syncAllClick}>
              {SYNC_ALL}
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      )}
    </>
  );
}
