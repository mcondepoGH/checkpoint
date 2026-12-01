import { useEffect, useState } from "react";
import { ButtonItem, ConfirmModal, DialogButton, Field, PanelSection, PanelSectionRow, TextField, ToggleField, showModal } from "@decky/ui";
import { toaster } from "@decky/api";
import { FaCog } from "react-icons/fa";
import { applySaveSuggestion, configureGame, getPrefs, getSyncState, resolveSaveTarget, setPref, suggestGame, suggestSaves } from "../api/callables";
import { SaveApplied, SaveResult, SaveTarget, Suggestion, SyncState } from "../api/types";
import { capture, pickerListeners } from "../events/capture";
import { BROWSE_HELP, BROWSE_LABEL, JOINED_TOAST, PEND_HIDDEN_HELP, PEND_NONE, PEND_SEE_SUGGESTION, PEND_SHOW_LIST, PEND_TITLE, PICKER_FAIL, SAVES_ADD, SAVES_ADDED, SAVES_AGAIN, SAVES_BADGES, SAVES_BUTTON, SAVES_DOUBTFUL_GAME, SAVES_EMPTY, SAVES_INTRO, SAVES_LOADING, SAVES_LOOKUP_HELP, SAVES_LOOKUP_LABEL, SAVES_MANUAL, SAVES_MANUAL_ALL, SAVES_MANUAL_ALL_HELP, SAVES_MANUAL_ALL_HIDE, SAVES_MANUAL_EMPTY, SAVES_NOT_FOUND_GAME, SAVES_REVIEW, SAVES_SETTINGS, SAVES_TITLE, SHORTCUT_HELP, UNCONFIGURED_HELP, gameError, lookupsPendingText, pathHelp, saveConfirm, saveError, savePathDetail, savesOthers, savesSummary, unconfiguredDescription, unconfiguredView } from "../texts";
import { browseFolder } from "../utils/browse";
import { drafts } from "../utils/drafts";
import { CardKind, SaveGame, bestPath, cardKind, gameKey, otherPaths, unconfiguredOnly } from "../utils/suggestions";
import { Ctx } from "./ctx";

// Un juego instalado en la Deck que el hub aún no tiene: «Configurar» rellena nombre y ruta (lo detectado) y pide confirmar
function UnconfiguredGame({ appid, name, source, disabled, onDone, onClose }: { appid: number; name: string; source?: string; disabled: boolean; onDone: (s: SyncState) => void; onClose?: () => void }) {
  // El selector de carpetas de Decky cierra la Quick Access y desmonta el panel: el formulario se recupera del borrador
  // (src/drafts.ts, a nivel de módulo) para no perder la carpeta elegida al volver.
  const [saved] = useState(() => drafts.get(appid));
  const [open, setOpen] = useState(saved?.open ?? false);
  const [busy, setBusy] = useState(false);
  const [gname, setGname] = useState(saved?.gname ?? name);
  const [path, setPath] = useState(saved?.path ?? "");
  const [sug, setSug] = useState<Suggestion | null>((saved?.sug as Suggestion | null | undefined) ?? null);
  const [pick, setPick] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [pickerFailed, setPickerFailed] = useState(false); // el selector de Decky no pudo abrir la carpeta (fallo conocido)

  // Mientras el formulario está abierto se guarda el borrador; al cerrarlo (Cancelar) se borra. Al desmontar no se toca.
  useEffect(() => {
    if (open) drafts.set(appid, { open, gname, path, sug });
    else drafts.delete(appid);
  }, [appid, open, gname, path, sug]);

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const s = await suggestGame(appid);
      if (!s.ok) {
        setError(gameError(s));
        return;
      }
      setSug(s);
      setGname(s.name ?? name);
      setPath(s.path ?? "");
      setPick(0);
      setOpen(true);
    } catch (e) {
      capture("preparar la configuración del juego")(e);
      setError(gameError({ error: "unexpected" }));
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await configureGame(appid, gname, path);
      if (!r.ok) {
        setError(gameError(r) + (r.error_detail ? ` (${r.error_detail})` : ""));
        return;
      }
      if (r.game?.joined) toaster.toast({ title: "Checkpoint", body: JOINED_TOAST });
      onDone(await getSyncState()); // el juego pasa a la lista de «Juegos en el hub»
      drafts.delete(appid);
    } catch (e) {
      capture("configurar el juego")(e);
      setError(gameError({ error: "unexpected" }));
    } finally {
      setBusy(false);
    }
  };

  // Selector nativo de Decky (`openFilePicker`). Su frontend revienta con «TypeError: theError.match is not a function» si su
  // backend no puede listar la carpeta: la ruta inicial se valida antes (`picker_start`: existe, es carpeta y se lee; si no, el
  // home o `/`), los argumentos van explícitos (`pickerArgs`) y ese fallo concreto se muestra aquí en vez de «Fallos detectados».
  useEffect(() => {
    const f = () => setPickerFailed(true);
    pickerListeners.add(f);
    return () => {
      pickerListeners.delete(f);
    };
  }, []);
  const browse = async () => {
    setError(null);
    setPickerFailed(false);
    // Atajo de Lutris: «Examinar…» abre en el prefijo (`browse_start`) salvo que la carpeta escrita sea propia (ni candidata ni vacía).
    const typed = path.trim();
    const own = typed !== "" && !(sug?.candidates ?? []).includes(typed);
    const picked = await browseFolder(sug?.browse_start && !own ? sug.browse_start : (sug?.candidates ?? []).includes(path) ? path : typed, setBusy);
    if (picked) {
      // El panel puede estar desmontado cuando el selector resuelve: setPath no llega a nadie, así que la ruta va también
      // al borrador (este closure sigue vivo) y el formulario remontado sale abierto con ella.
      drafts.patch(appid, { path: picked }, { open: true, gname, path: picked, sug });
      setPath(picked);
    }
  };

  const others = sug?.candidates ?? [];
  return (
    <div>
      <PanelSectionRow>
        <Field label={name} description={unconfiguredDescription(appid, source)} focusable>
          {open ? "Sin configurar" : ""}
        </Field>
      </PanelSectionRow>
      {!open && (
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={disabled || busy} onClick={start}>
            Configurar
          </ButtonItem>
        </PanelSectionRow>
      )}
      {open && (
        <>
          <PanelSectionRow>
            <TextField label="Nombre en el hub" value={gname} onChange={(e) => setGname(e.target.value)} />
          </PanelSectionRow>
          <PanelSectionRow>
            <TextField
              label="Carpeta de guardado"
              description={pathHelp(path, sug?.source)}
              value={path}
              onChange={(e) => setPath(e.target.value)}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" description={BROWSE_HELP} disabled={busy} onClick={browse}>
              {BROWSE_LABEL}
            </ButtonItem>
          </PanelSectionRow>
          {pickerFailed && <PanelSectionRow>{PICKER_FAIL}</PanelSectionRow>}
          {others.length > 1 && (
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                disabled={busy}
                onClick={() => {
                  const n = (pick + 1) % others.length;
                  setPick(n);
                  setPath(others[n]);
                }}
              >
                Probar otra ruta detectada ({pick + 1}/{others.length})
              </ButtonItem>
            </PanelSectionRow>
          )}
          <PanelSectionRow>
            <Field label="Juego de Steam / plataforma">{`${appid} · Steam Deck (Linux)`}</Field>
          </PanelSectionRow>
          {error && <PanelSectionRow>{error}</PanelSectionRow>}
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={busy || disabled || !gname.trim() || !path.trim()} onClick={save}>
              Guardar en el hub
            </ButtonItem>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              disabled={busy}
              onClick={() => {
                setOpen(false);
                onClose?.();
              }}
            >
              Cancelar
            </ButtonItem>
          </PanelSectionRow>
        </>
      )}
      {!open && error && <PanelSectionRow>{error}</PanelSectionRow>}
    </div>
  );
}

// «Sugerencias de guardado»: una tarjeta por juego sin configurar con su mejor carpeta (manifiesto propio) y UN botón grande:
// «Añadir al hub» (segura: confirma, aplica y guarda), «Revisar y añadir» (dudosa: abre «Configurar» sin guardar) o nada
// (carpeta no encontrada). «Añadir manualmente» abre «Configurar» vacío. Nunca se guarda sin confirmación explícita.
interface SuggestionProps {
  sync: SyncState;
  setSync: (s: SyncState) => void;
  editing: Record<number, number>; // formularios «Configurar» abiertos aquí (appid -> remontaje)
  openForm: (appid: number, name: string, path: string) => void;
  closeForm: (appid: number) => void;
}
export function SaveSuggestions({ sync, setSync, editing, openForm, closeForm }: SuggestionProps) {
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<SaveResult | null>(null); // última respuesta (null = aún no se ha pulsado)
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [cardErr, setCardErr] = useState<Record<string, string>>({});
  const [added, setAdded] = useState<ReadonlySet<string>>(new Set());
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const [appidOf, setAppidOf] = useState<Record<string, number>>({}); // tarjeta -> appid de su formulario abierto
  const [more, setMore] = useState<ReadonlySet<string>>(new Set()); // tarjetas con «otras rutas» desplegadas
  const [settings, setSettings] = useState(false);
  const [manualAll, setManualAll] = useState(false);
  const [lookup, setLookup] = useState(true); // se recuerda en prefs.json (main.py)

  useEffect(() => {
    getPrefs()
      .then((r) => {
        if (r?.ok && typeof r.lutris_lookup === "boolean") setLookup(r.lutris_lookup);
      })
      .catch(capture("preferencias"));
  }, []);

  const changeLookup = (on: boolean) => {
    setLookup(on);
    setPref("lutris_lookup", on)
      .then((r) => {
        if (!r.ok) setLookup(!on);
      })
      .catch((e) => {
        capture("guardar la preferencia")(e);
        setLookup(!on);
      });
  };

  const withKey = <T,>(set: ReadonlySet<T>, k: T): ReadonlySet<T> => new Set([...set, k]);
  const fail = (k: string, code?: string, detail?: string | null) => setCardErr((e) => ({ ...e, [k]: saveError(code) + (detail ? ` (${detail})` : "") }));

  const suggest = async () => {
    setBusy(true);
    setError(null);
    setNote(null);
    setCardErr({});
    setAdded(new Set());
    setHidden(new Set());
    setMore(new Set());
    try {
      const r = await suggestSaves();
      setRes(r);
      if (!r.ok && r.error !== "no_manifest") setError(saveError(r.error));
    } catch (e) {
      capture("sugerir carpetas de guardado")(e);
      setRes(null);
      setError(saveError("unexpected"));
    } finally {
      setBusy(false);
    }
  };

  // El juego ya no está «Sin configurar»: sale de la lista con un aviso (no se queda un error que no se puede arreglar)
  const gone = (g: SaveGame, k: string) => {
    setHidden((h) => withKey(h, k));
    setNote(`«${g.name}» ya no está en «Sin configurar en el hub»: se quita de la lista.`);
  };

  // Segura: tras el modal, aplica (vuelve a verificar la carpeta) y configura el juego con el mismo camino que «Guardar en el hub».
  const addToHub = async (g: SaveGame, k: string, path: string) => {
    setBusy(true);
    setNote(null);
    setCardErr((e) => ({ ...e, [k]: "" }));
    try {
      const r = await applySaveSuggestion(g.source, g.id, path);
      if (!r.ok || typeof r.appid !== "number") {
        if (r.error === "not_unconfigured") gone(g, k);
        else fail(k, r.error);
        return;
      }
      const c = await configureGame(r.appid, r.name ?? g.name, r.path ?? path);
      if (!c.ok) {
        setCardErr((e) => ({ ...e, [k]: gameError(c) + (c.error_detail ? ` (${c.error_detail})` : "") }));
        return;
      }
      if (c.game?.joined) toaster.toast({ title: "Checkpoint", body: JOINED_TOAST });
      drafts.delete(r.appid);
      setAdded((a) => withKey(a, k));
      setSync(await getSyncState());
    } catch (e) {
      capture("añadir la carpeta sugerida al hub")(e);
      fail(k, "unexpected");
    } finally {
      setBusy(false);
    }
  };

  const confirmAdd = (g: SaveGame, k: string, path: string) => {
    const c = saveConfirm(g.name, path);
    showModal(
      <ConfirmModal
        strTitle={c.title}
        strDescription={c.description}
        strOKButtonText={c.ok}
        strCancelButtonText="Cancelar"
        onOK={() => {
          addToHub(g, k, path).catch(capture("añadir la carpeta sugerida al hub"));
        }}
      />,
    );
  };

  // Dudosa («Revisar y añadir», con la carpeta) o manual (sin carpeta): abre «Configurar» en la tarjeta; no guarda nada.
  const review = async (g: SaveGame, k: string, path: string | null) => {
    setBusy(true);
    setNote(null);
    setCardErr((e) => ({ ...e, [k]: "" }));
    try {
      const r: SaveTarget = path === null ? await resolveSaveTarget(g.source, g.id) : await applySaveSuggestion(g.source, g.id, path);
      if (!r.ok || typeof r.appid !== "number") {
        if (r.error === "not_unconfigured") gone(g, k);
        else fail(k, r.error);
        return;
      }
      setAppidOf((m) => ({ ...m, [k]: r.appid as number }));
      openForm(r.appid, r.name ?? g.name, path === null ? "" : ((r as SaveApplied).path ?? path));
    } catch (e) {
      capture("abrir el formulario de la sugerencia")(e);
      fail(k, "unexpected");
    } finally {
      setBusy(false);
    }
  };

  const formFor = (appid: number, onDone?: () => void) => {
    const u = sync.unconfigured.find((x) => x.appid === appid);
    if (!u) return null;
    return (
      <UnconfiguredGame
        key={`${appid}:${editing[appid] ?? 0}`}
        appid={appid}
        name={u.name}
        source={u.source}
        disabled={sync.running}
        onDone={(st) => {
          setSync(st);
          closeForm(appid);
          onDone?.();
        }}
        onClose={() => closeForm(appid)}
      />
    );
  };

  const games = res?.ok ? unconfiguredOnly(res.games ?? [], sync.games.map((x) => x.appid), hidden, added) : [];
  const owned = new Set(Object.values(appidOf));
  const orphan = Object.keys(editing).map(Number).filter((a) => !owned.has(a));
  const pickable = sync.unconfigured.filter((u) => !(u.appid in editing));

  const card = (g: SaveGame) => {
    const k = gameKey(g);
    const best = bestPath(g.paths);
    const kind: CardKind = cardKind(g, best);
    const others = otherPaths(g.paths, best);
    const open = more.has(k);
    const formAppid = appidOf[k];
    const editingHere = formAppid !== undefined && formAppid in editing;
    const done = added.has(k);
    return (
      <div key={k}>
        <PanelSectionRow>
          <Field label={g.name} description={g.source === "lutris" ? "Lutris" : `N.º de Steam: ${g.id}`} focusable>
            {done ? SAVES_ADDED : SAVES_BADGES[kind]}
          </Field>
        </PanelSectionRow>
        {best && (
          <PanelSectionRow>
            <Field label={best.path} description={savePathDetail(best)} focusable />
          </PanelSectionRow>
        )}
        {!done && kind === "doubtful" && <PanelSectionRow>{SAVES_DOUBTFUL_GAME}</PanelSectionRow>}
        {!done && kind === "not_found" && <PanelSectionRow>{SAVES_NOT_FOUND_GAME}</PanelSectionRow>}
        {cardErr[k] && <PanelSectionRow>{cardErr[k]}</PanelSectionRow>}
        {!done && editingHere && formFor(formAppid, () => setAdded((a) => withKey(a, k)))}
        {!done && !editingHere && (
          <>
            {kind === "safe" && best && (
              <PanelSectionRow>
                <ButtonItem layout="below" disabled={busy || sync.running} onClick={() => confirmAdd(g, k, best.path)}>
                  {SAVES_ADD}
                </ButtonItem>
              </PanelSectionRow>
            )}
            {kind === "doubtful" && best && (
              <PanelSectionRow>
                <ButtonItem layout="below" disabled={busy || sync.running} onClick={() => review(g, k, best.path)}>
                  {SAVES_REVIEW}
                </ButtonItem>
              </PanelSectionRow>
            )}
            {others.length > 0 && (
              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  onClick={() =>
                    setMore((m) => {
                      const n = new Set(m);
                      if (n.has(k)) n.delete(k);
                      else n.add(k);
                      return n;
                    })
                  }
                >
                  {savesOthers(others.length, open)}
                </ButtonItem>
              </PanelSectionRow>
            )}
            {open &&
              others.map((p) => (
                <PanelSectionRow key={p.path}>
                  <Field label={p.path} description={savePathDetail(p)} focusable />
                </PanelSectionRow>
              ))}
            <PanelSectionRow>
              <ButtonItem layout="below" disabled={busy || sync.running} onClick={() => review(g, k, null)}>
                {SAVES_MANUAL}
              </ButtonItem>
            </PanelSectionRow>
          </>
        )}
      </div>
    );
  };

  return (
    <PanelSection title={SAVES_TITLE}>
      <PanelSectionRow>{SAVES_INTRO}</PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={busy} onClick={suggest}>
          {res ? SAVES_AGAIN : SAVES_BUTTON}
        </ButtonItem>
      </PanelSectionRow>
      {busy && <PanelSectionRow>{SAVES_LOADING}</PanelSectionRow>}
      {error && <PanelSectionRow>{error}</PanelSectionRow>}
      {note && <PanelSectionRow>{note}</PanelSectionRow>}
      {res && !res.ok && res.error === "no_manifest" && <PanelSectionRow>{saveError("no_manifest")}</PanelSectionRow>}
      {res?.ok && (res.lookups_pending ?? 0) > 0 && <PanelSectionRow>{lookupsPendingText(res.lookups_pending ?? 0)}</PanelSectionRow>}
      {res?.ok && games.length === 0 && <PanelSectionRow>{SAVES_EMPTY}</PanelSectionRow>}
      {res?.ok && games.length > 0 && <PanelSectionRow>{savesSummary(games.length)}</PanelSectionRow>}
      {games.map(card)}
      {orphan.map((a) => formFor(a))}
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={busy} description={manualAll ? SAVES_MANUAL_ALL_HELP : undefined} onClick={() => setManualAll((v) => !v)}>
          {manualAll ? SAVES_MANUAL_ALL_HIDE : SAVES_MANUAL_ALL}
        </ButtonItem>
      </PanelSectionRow>
      {manualAll && pickable.length === 0 && <PanelSectionRow>{SAVES_MANUAL_EMPTY}</PanelSectionRow>}
      {manualAll &&
        pickable.map((u) => (
          <PanelSectionRow key={u.appid}>
            <ButtonItem layout="below" disabled={busy || sync.running} description={unconfiguredDescription(u.appid, u.source)} onClick={() => openForm(u.appid, u.name, "")}>
              {u.name}
            </ButtonItem>
          </PanelSectionRow>
        ))}
      <PanelSectionRow>
        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <DialogButton
            style={{ width: 44, minWidth: 44, padding: "10px 0", display: "flex", justifyContent: "center" }}
            aria-label={SAVES_SETTINGS}
            onClick={() => setSettings((v) => !v)}
          >
            <FaCog />
          </DialogButton>
        </div>
      </PanelSectionRow>
      {settings && (
        <PanelSectionRow>
          <ToggleField label={SAVES_LOOKUP_LABEL} description={SAVES_LOOKUP_HELP} checked={lookup} disabled={busy} onChange={changeLookup} />
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}

// ---- Pendientes (sin configurar en el hub) ----
export function PendTab({ ctx, showUnconfigured, onShow, editing }: { ctx: Ctx; showUnconfigured: boolean; onShow: () => void; editing: Record<number, number> }) {
  const { sync, setSync } = ctx;
  const list = sync.unconfigured.filter((u) => !(u.appid in editing));
  const view = unconfiguredView(showUnconfigured, sync.unconfigured.length);
  return (
    <PanelSection title={PEND_TITLE}>
      {view.hiddenNote && (
        <>
          <PanelSectionRow>{view.hiddenNote}</PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" description={PEND_HIDDEN_HELP} onClick={onShow}>
              {PEND_SHOW_LIST}
            </ButtonItem>
          </PanelSectionRow>
        </>
      )}
      {!view.showList && !view.hiddenNote && <PanelSectionRow>{PEND_NONE}</PanelSectionRow>}
      {view.showList && (
        <>
          <PanelSectionRow>{UNCONFIGURED_HELP}</PanelSectionRow>
          {sync.unconfigured.some((u) => u.source === "shortcut") && <PanelSectionRow>{SHORTCUT_HELP}</PanelSectionRow>}
          {list.map((u) => (
            <div key={u.appid}>
              <UnconfiguredGame appid={u.appid} name={u.name} source={u.source} disabled={sync.running} onDone={setSync} />
              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => ctx.setTab("sugg")}>
                  {PEND_SEE_SUGGESTION}
                </ButtonItem>
              </PanelSectionRow>
            </div>
          ))}
        </>
      )}
    </PanelSection>
  );
}
