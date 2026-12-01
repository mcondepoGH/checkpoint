import { useEffect, useRef, useState } from "react";
import { ButtonItem, ConfirmModal, DialogButton, Field, PanelSection, PanelSectionRow, ToggleField, showModal } from "@decky/ui";
import { FaChevronDown, FaChevronUp } from "react-icons/fa";
import { changeGamePath, folderInfo, gameDetail, getGamePaths, getSyncState, ignoreSuggestion, listGames, refreshLibrary, resolveConflict, setGameEnabled, suggestChanges, syncGame } from "../api/callables";
import { ChangedItem, GameDetailData, GameRow } from "../api/types";
import { MONO, MUTED, StatusBadge, TONE_COLOR, WRAP, showToast } from "../components/ui";
import { capture, pickerListeners } from "../events/capture";
import { CHANGED_IGNORE, CHANGED_TITLE, CHANGED_USE, CHANGE_FOLDER, CHANGE_FOLDER_HELP, CHANGE_UNDO, CHECK_HELP, CHECK_LABEL, DETAIL_ERROR, DETAIL_FOLDER_MISSING, DETAIL_HISTORY_NOTE, DETAIL_LAST_COPY, DETAIL_LOADING, DETAIL_NO_COPY, DETAIL_SIZE, FOLDER_CHANGED_TOAST, FOLDER_RESTORED_TOAST, GAMES_INTRO, GAME_BACK, GAME_DETAIL, GAME_ENABLED, GAME_ENABLED_HELP, GAME_FOLDER, GAME_LAST_SYNC, GAME_OPEN_HINT, NewFolderInfo, OPEN_NOW, PICKER_FAIL_DETAIL, RESOLVE_DEVICE_LABEL, RESOLVE_HELP, RESOLVE_HUB_LABEL, SEARCH_HELP, SEARCH_LABEL, SYNC_ALL, TOGGLE_HELP, changeConfirm, changeError, filesText, formatDate, formatSize, gameError, newFolderInfoOf, resolveConfirm, syncError } from "../texts";
import { browseFolder } from "../utils/browse";
import { gameText, lastText } from "../utils/describe";
import { FolderChanges, changeFolderBlock, gameBadge, gameExpanded, syncBlockReason, whenText } from "../utils/panel";
import { RunCard, SyncBlock } from "./HomeTab";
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
  showModal(
    <ConfirmModal
      strTitle={c.title}
      strDescription={c.description}
      strOKButtonText={c.ok}
      strCancelButtonText="Cancelar"
      onOK={() => {
        applyFolder(g, next, { fromSuggestion }).catch(capture("cambiar la carpeta del juego"));
      }}
    />,
  );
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
  const can = !busy && g.enabled && ctx.playing !== g.name && !syncBlockReason({ ...ctx.gate, playing: null }) && ["unknown", "up_to_date", "upload", "download", "error"].includes(g.state);
  return (
    <>
      <PanelSection title={g.name}>
        <PanelSectionRow>
          <Field label={badge.label} description={g.enabled ? gameText(g) : "Desactivado"} focusable>
            <StatusBadge badge={badge} />
          </Field>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label={GAME_ENABLED} description={GAME_ENABLED_HELP} checked={g.enabled} disabled={busy} onChange={(on: boolean) => toggle(g, on)} />
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title={GAME_FOLDER}>
        <PanelSectionRow>
          <div style={MONO}>{d?.path ?? "—"}</div>
        </PanelSectionRow>
        {!d && !failed && <PanelSectionRow>{DETAIL_LOADING}</PanelSectionRow>}
        {failed && <PanelSectionRow>{DETAIL_ERROR}</PanelSectionRow>}
        {d && f && !f.exists && <PanelSectionRow>{DETAIL_FOLDER_MISSING}</PanelSectionRow>}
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
            <div style={{ ...WRAP, borderLeft: `4px solid ${TONE_COLOR.info}`, paddingLeft: 8 }}>
              <b>{CHANGED_TITLE}</b>
              <div style={MONO}>{changed.path}</div>
              <div style={MUTED}>{`${formatSize(changed.size)} · ${filesText(changed.files)} · ${formatDate(changed.mtime)}`}</div>
            </div>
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
          <PanelSectionRow>
            <div role="alert" style={WRAP}>{PICKER_FAIL_DETAIL}</div>
          </PanelSectionRow>
        )}
        {folders.errorOf(g.id) && (
          <PanelSectionRow>
            <div role="alert" style={WRAP}>{folders.errorOf(g.id)}</div>
          </PanelSectionRow>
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
    showModal(
      <ConfirmModal
        strTitle={c.title}
        strDescription={c.description}
        strOKButtonText={c.ok}
        strCancelButtonText="Cancelar"
        onOK={() => {
          ctx.run(() => resolveConflict(g.id, winner))();
        }}
      />,
    );
  };

  const open = detail ? sync.games.find((g) => g.id === detail) : undefined;
  if (open) return <GameDetail ctx={ctx} g={open} changed={changes[open.id]} current={paths[open.id] ?? null} onBack={() => setDetail(null)} onIgnore={ignore} toggle={toggle} />;

  // Con un juego abierto solo ese no se sincroniza a mano (se sincroniza solo al cerrarlo); el resto sí
  const canSync = (g: GameRow) => !busy && g.enabled && ctx.playing !== g.name && !syncBlockReason({ ...ctx.gate, playing: null }) && ["unknown", "up_to_date", "upload", "download", "error"].includes(g.state);
  return (
    <>
      <PanelSection title="Juegos en el hub">
        <PanelSectionRow>{GAMES_INTRO}</PanelSectionRow>
      </PanelSection>
      {busy ? <RunCard ctx={ctx} /> : <SyncBlock ctx={ctx} />}
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy || !ctx.online} onClick={ctx.run(refreshLibrary)} description={SEARCH_HELP}>
            {SEARCH_LABEL}
          </ButtonItem>
        </PanelSectionRow>
        {sync.summary && sync.kind === "refresh" && (
          <PanelSectionRow>
            Encontrados {sync.summary.found} juegos en la Deck. Asociados ahora: {sync.summary.associated}. Ya estaban asociados: {sync.summary.unchanged}. Pendientes de aceptar en el hub:{" "}
            {sync.summary.suggested}. Sin coincidencia en el hub: {sync.summary.ignored}.
          </PanelSectionRow>
        )}
        {!busy && sync.error && <PanelSectionRow>{syncError(sync.error, sync.error_params)}</PanelSectionRow>}
        {!busy && sync.error && sync.error_detail && <PanelSectionRow>Detalle: {sync.error_detail}</PanelSectionRow>}
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy || !ctx.online} onClick={ctx.run(listGames)} description={CHECK_HELP}>
            {CHECK_LABEL}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      <PanelSection>
        {sync.games.length === 0 && !busy && !sync.error && (
          <PanelSectionRow>Ningún juego de esta Deck en el hub. Busca juegos de Steam: podrás configurar aquí los que falten.</PanelSectionRow>
        )}
        {sync.games.length > 0 && <PanelSectionRow>{TOGGLE_HELP}</PanelSectionRow>}
        {toggleError && <PanelSectionRow>{toggleError}</PanelSectionRow>}
      </PanelSection>
      {sync.games.map((g) => {
        const badge = gameBadge(g.state, g.enabled);
        const path = paths[g.id];
        const ch = changes[g.id];
        const openNow = ctx.playing === g.name;
        const expanded = gameExpanded(g, gameOpen.get(g.id));
        const block = changeFolderBlock({ playing: openNow, busy });
        return (
          <PanelSection key={g.id}>
            {/* Cabecera: solo nombre + estado (+ «Abierto ahora»). Es un botón (foco de mando, A / toque) que pliega o despliega la tarjeta. */}
            <div style={{ borderBottom: "1px solid #ffffff22", paddingBottom: 6, marginBottom: 6 }}>
              <DialogButton
                aria-expanded={expanded}
                onClick={() => {
                  gameOpen.set(g.id, !expanded);
                  setTick((n) => n + 1);
                }}
                style={{ width: "100%", height: "auto", minHeight: 52, padding: "8px 12px", display: "flex", alignItems: "center", gap: 8, textAlign: "left" }}
              >
                <span style={{ ...WRAP, flex: "1 1 120px", minWidth: 0, fontWeight: 600, lineHeight: 1.3 }}>{g.name}</span>
                <span style={{ display: "flex", flex: "0 1 auto", flexWrap: "wrap", justifyContent: "flex-end", alignItems: "center", gap: 6, rowGap: 6 }}>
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
                    <div style={{ width: "100%" }}>
                      <div style={MUTED}>{GAME_FOLDER}</div>
                      <div style={MONO}>{path}</div>
                    </div>
                  </PanelSectionRow>
                )}
                {lastText(g) && <PanelSectionRow>{lastText(g)}</PanelSectionRow>}
                {g.last_at && (
                  <PanelSectionRow>
                    <div style={MUTED}>{GAME_LAST_SYNC(whenText(g.last_at))}</div>
                  </PanelSectionRow>
                )}
                {g.enabled && g.state === "conflict" && (
                  <>
                    <PanelSectionRow>{RESOLVE_HELP}</PanelSectionRow>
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
                      <div style={{ ...WRAP, borderLeft: `4px solid ${TONE_COLOR.info}`, paddingLeft: 8 }}>
                        <b>{CHANGED_TITLE}</b>
                        <div style={MONO}>{ch.path}</div>
                      </div>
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
                      <PanelSectionRow>
                        <div role="alert" style={WRAP}>{folders.errorOf(g.id)}</div>
                      </PanelSectionRow>
                    )}
                  </>
                )}
                <PanelSectionRow>
                  <ButtonItem layout="below" disabled={!canSync(g) || g.state === "conflict"} onClick={ctx.run(() => syncGame(g.id))}>
                    Sincronizar
                  </ButtonItem>
                </PanelSectionRow>
                {openNow && <PanelSectionRow>{GAME_OPEN_HINT}</PanelSectionRow>}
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
