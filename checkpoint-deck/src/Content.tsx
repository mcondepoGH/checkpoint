import { useCallback, useEffect, useRef, useState } from "react";
import { ConfirmModal, Focusable, GamepadButton, PanelSection, PanelSectionRow, showModal } from "@decky/ui";
import { cancelPairing, getCompat, getPrefs, getState, getVersion, listGames, setDeviceName, setHubUrl, setPref, startPairing, syncGame, testConnection, unlink } from "./api/callables";
import { EMPTY_SYNC, State, SyncState } from "./api/types";
import { CrashNotices } from "./components/CrashNotices";
import { BannerList, TabBar, showToast } from "./components/ui";
import { capture } from "./events/capture";
import { trackPairing } from "./state/pairing";
import { runningApps, setShared, shared, useShared } from "./state/shared";
import { cancelAll, startAll, useSync, waitIdle } from "./state/sync";
import { GamesTab } from "./tabs/GamesTab";
import { HomeTab } from "./tabs/HomeTab";
import { PendTab, SaveSuggestions } from "./tabs/PendTab";
import { PairingForm, SettingsTab } from "./tabs/SettingsTab";
import { VersionTab } from "./tabs/VersionTab";
import { Ctx } from "./tabs/ctx";
import { TabId, UNLINK_CONFIRM, UNLINK_TOAST, VER_CHECKING, describeCompat, firstConfirm } from "./texts";
import { NAME_ERRORS, URL_ERRORS, describePing, gameText } from "./utils/describe";
import { drafts } from "./utils/drafts";
import { Banner, SyncGate, TabInput, banners, conflictGames, errorGames, firstPlan, hasUpdate, playingGame, stepTab, tabDisabled, tabDot } from "./utils/panel";

export function Content() {
  const sh = useShared();
  const [state, setState] = useState<State | null>(null);
  const [url, setUrl] = useState("");
  const [urlError, setUrlError] = useState<string | null>(null);
  const [ping, setPing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [nameError, setNameError] = useState<string | null>(null);
  const [preparing, setPreparing] = useState(false);
  const [running, setRunning] = useState<ReadonlySet<number>>(runningApps.snapshot());
  const [showUnconfigured, setShowUnconfigured] = useState(true); // se recuerda en prefs.json (main.py)
  const [lookup, setLookup] = useState(true);
  const [editing, setEditing] = useState<Record<number, number>>({}); // formularios «Configurar» abiertos desde las sugerencias (appid -> remontaje)
  const urlLoaded = useRef(false);
  const linked = state?.status === "linked";
  const [syncState, setSync, mounted] = useSync(linked);
  const sync: SyncState = syncState ?? EMPTY_SYNC;

  useEffect(() => runningApps.subscribe(() => setRunning(runningApps.snapshot())), []);

  const refresh = useCallback(async () => {
    const s = await getState();
    setState(s);
    if (s.status === "waiting") trackPairing(false);
    if (!urlLoaded.current) {
      urlLoaded.current = true;
      setUrl(s.hub_url);
      setName(s.device_name);
    }
  }, []);

  // El panel consulta el estado cada segundo mientras está abierto (la vinculación avanza en main.py)
  useEffect(() => {
    refresh().catch(capture("estado de la vinculación"));
    const t = setInterval(() => refresh().catch(capture("estado de la vinculación")), 1000);
    return () => clearInterval(t);
  }, [refresh]);

  useEffect(() => {
    getCompat().then((r) => r?.compat && setShared({ compat: r.compat })).catch(capture("compatibilidad"));
    getPrefs()
      .then((r) => {
        if (r?.ok && typeof r.show_unconfigured === "boolean") setShowUnconfigured(r.show_unconfigured);
        if (r?.ok && typeof r.lutris_lookup === "boolean") setLookup(r.lutris_lookup);
      })
      .catch(capture("preferencias"));
    getVersion().then((v) => v.version && setShared({ version: v.version })).catch(capture("versión del plugin"));
  }, []);

  // El estado de la tarea también dice si hay conexión y si el plugin es demasiado antiguo
  const lastError = useRef<string | null>(null);
  useEffect(() => {
    if (!syncState) return;
    const err = syncState.running ? null : syncState.error;
    if (err === lastError.current) return; // solo cuando el error cambia: tras «Probar conexión» no vuelve a marcarse sin red por un error viejo
    lastError.current = err;
    if (err === "plugin_outdated") setShared({ compat: "plugin_outdated" });
    else if (err === "connection") setShared({ online: false });
  }, [syncState]);

  const changePref = (key: "show_unconfigured" | "lutris_lookup", set: (b: boolean) => void) => (on: boolean) => {
    set(on);
    setPref(key, on)
      .then((r) => {
        if (!r.ok) set(!on);
      })
      .catch((e) => {
        capture("guardar la preferencia")(e);
        set(!on);
      });
  };

  // «Revisar y añadir» / «Añadir manualmente»: abre el formulario del juego sin configurar con nombre y carpeta (vacía) y lo remonta; no guarda nada.
  const openForm = (appid: number, gname: string, path: string) => {
    drafts.set(appid, { open: true, gname, path, sug: path ? { ok: true, appid, name: gname, path, candidates: [path], source: "manifest" } : null });
    setEditing((r) => ({ ...r, [appid]: (r[appid] ?? 0) + 1 }));
  };
  const closeForm = (appid: number) =>
    setEditing((r) => {
      const { [appid]: _, ...rest } = r;
      return rest;
    });

  // Sin fugas: los borradores de juegos que ya no están en «Sin configurar» se descartan (los que siguen no se tocan)
  const unconfiguredIds = syncState?.unconfigured?.map((u) => u.appid);
  useEffect(() => {
    if (unconfiguredIds) drafts.prune(unconfiguredIds);
  }, [unconfiguredIds?.join(",")]);

  const link = async () => {
    setBusy(true);
    setUrlError(null);
    setNameError(null);
    setPing(null);
    try {
      const n = await setDeviceName(name);
      if (!n.ok) {
        setNameError(NAME_ERRORS[n.name_error ?? "empty"]);
        return;
      }
      setName(n.device_name ?? name);
      const a = await setHubUrl(url);
      if (!a.ok) {
        setUrlError(URL_ERRORS[a.url_error ?? "invalid"]);
        return;
      }
      setUrl(a.hub_url ?? url);
      const wasLinked = state?.status === "linked";
      const b = await startPairing();
      if (!b.ok) setUrlError(URL_ERRORS[b.url_error ?? "invalid"]);
      else trackPairing(wasLinked);
      await refresh();
    } finally {
      setBusy(false);
    }
  };

  const saveName = async () => {
    setBusy(true);
    setNameError(null);
    try {
      const n = await setDeviceName(name);
      if (!n.ok) {
        setNameError(NAME_ERRORS[n.name_error ?? "empty"]);
        return;
      }
      setName(n.device_name ?? name);
      await refresh();
    } finally {
      setBusy(false);
    }
  };

  const check = async () => {
    setBusy(true);
    setPing(VER_CHECKING);
    try {
      const p = await testConnection();
      setPing(describePing(p));
      setShared({ ...(p.result === "connection" ? { online: false } : p.result === "ok" ? { online: true } : {}), ...(p.compat ? { compat: p.compat } : {}) });
    } finally {
      setBusy(false);
    }
  };

  // Desvincular borra la clave: pide confirmar antes
  const askUnlink = () => {
    showModal(
      <ConfirmModal
        strTitle={UNLINK_CONFIRM.title}
        strDescription={UNLINK_CONFIRM.description}
        strOKButtonText={UNLINK_CONFIRM.ok}
        strCancelButtonText="Cancelar"
        onOK={() => {
          setPing(null);
          unlink()
            .then((s) => {
              setState(s);
              setSync(EMPTY_SYNC);
              setShared({ tab: "home", summary: null, firstSync: false });
              showToast("warn", UNLINK_TOAST);
            })
            .catch(capture("desvincular"));
        }}
      />,
    );
  };

  const playingName = playingGame(running, sync.games)?.name ?? null;
  const outdated = sh.compat === "plugin_outdated";
  const gate: SyncGate = { link: state?.status ?? "unlinked", online: sh.online, outdated, playing: playingName, running: sync.running };
  const names = Object.fromEntries(sync.games.map((g) => [g.id, g.name]));
  const setTab = (t: TabId) => setShared({ tab: t });
  const tab: TabId = state && state.status !== "linked" && tabDisabled(sh.tab, false) ? "home" : sh.tab;

  const run = (f: () => Promise<SyncState>) => () => f().then(setSync).catch(capture("acción sobre los juegos"));

  // «Sincronizar todo». Con una Deck recién vinculada, antes se comprueba qué se bajaría y qué se subiría y se pide confirmar.
  const syncAllClick = () => {
    if (!shared.firstSync) {
      startAll().then(setSync).catch(capture("sincronizar todo"));
      return;
    }
    setPreparing(true);
    (async () => {
      try {
        setSync(await listGames());
        const s = await waitIdle(mounted);
        if (!s) return;
        setSync(s);
        if (s.error) return;
        const c = firstConfirm(firstPlan(s.games));
        showModal(
          <ConfirmModal
            strTitle={c.title}
            strDescription={c.description}
            strOKButtonText={c.ok}
            strCancelButtonText="Cancelar"
            onOK={() => {
              startAll().then(setSync).catch(capture("sincronizar todo"));
            }}
          />,
        );
      } finally {
        if (mounted.current) setPreparing(false);
      }
    })().catch(capture("primera sincronización"));
  };

  if (!state) {
    return (
      <>
        <CrashNotices />
        <PanelSection title="Checkpoint">
          <PanelSectionRow>Cargando…</PanelSectionRow>
        </PanelSection>
      </>
    );
  }

  const ctx: Ctx = {
    state,
    sync,
    setSync,
    sh,
    playing: playingName,
    outdated,
    online: sh.online,
    gate,
    preparing,
    setTab,
    syncAllClick,
    syncRestClick: () => startAll().then(setSync).catch(capture("sincronizar los demás juegos")),
    cancel: () => cancelAll().then(setSync).catch(capture("cancelar")),
    run,
    names,
  };

  const conflict = conflictGames(sync.games)[0];
  const bannerItems = banners({
    tab,
    link: state.status,
    online: sh.online,
    outdated,
    outdatedText: describeCompat("plugin_outdated") ?? "",
    running: sync.running,
    summary: sh.summary,
    playing: playingName,
    conflict: conflict?.name ?? null,
    failed: errorGames(sync.games).length > 0 && !sync.running,
    failedText: (() => {
      const g = errorGames(sync.games)[0];
      return g ? `${g.name}: ${gameText(g)}` : "";
    })(),
    firstSync: sh.firstSync,
    update: hasUpdate(sh.update) ? { latest: sh.update?.latest ?? "?", current: sh.update?.current ?? sh.version ?? "?" } : null,
    connectionText: describePing({ result: "connection" }),
  });
  const onBanner = (b: Banner) => {
    switch (b.action?.kind) {
      case "go_home":
        return setTab("home");
      case "go_games":
        return setTab("games");
      case "go_ver":
        return setTab("ver");
      case "sync_all":
        return syncAllClick();
      case "ping":
        return check();
      case "retry":
        // Reintentar tras un corte repite «Sincronizar todo»; tras un error de un juego, comprueba de nuevo
        if (sh.summary?.interrupted) return ctx.syncAllClick();
        {
          const bad = errorGames(sync.games)[0];
          return bad ? run(() => syncGame(bad.id))() : run(listGames)();
        }
    }
  };

  const tabInput: TabInput = {
    link: state.status,
    conflicts: conflictGames(sync.games).length,
    errors: errorGames(sync.games).length,
    pending: sync.unconfigured.length,
    showPending: showUnconfigured,
    updateAvailable: hasUpdate(sh.update) || outdated,
  };

  const form = (
    <PairingForm state={state} url={url} setUrl={setUrl} urlError={urlError} name={name} setName={setName} nameError={nameError} busy={busy} link={link} cancel={() => cancelPairing().then(setState).catch(capture("cancelar la vinculación"))} />
  );
  const settings = (
    <SettingsTab
      ctx={ctx}
      url={url}
      setUrl={setUrl}
      urlError={urlError}
      name={name}
      setName={setName}
      nameError={nameError}
      busy={busy}
      saveName={saveName}
      showUnconfigured={showUnconfigured}
      changeShowUnconfigured={changePref("show_unconfigured", setShowUnconfigured)}
      lookup={lookup}
      changeLookup={changePref("lutris_lookup", setLookup)}
      link={link}
      check={check}
      ping={ping}
      askUnlink={askUnlink}
    />
  );

  return (
    // L1 / R1 cambian de pestaña (best effort: Steam puede reservarlos en el menú rápido; los botones de las pestañas siempre valen)
    <Focusable
      noFocusRing
      onButtonDown={(e) => {
        if (e.detail.button === GamepadButton.BUMPER_LEFT) setTab(stepTab(tab, -1, linked));
        else if (e.detail.button === GamepadButton.BUMPER_RIGHT) setTab(stepTab(tab, 1, linked));
      }}
    >
      <TabBar tab={tab} onTab={setTab} disabled={(t) => tabDisabled(t, linked)} dots={(t) => tabDot(t, tabInput)} />
      <BannerList items={bannerItems} onAction={onBanner} />
      {tab === "home" && (linked ? <HomeTab ctx={ctx} form={null} /> : <>
        <CrashNotices />
        {form}
      </>)}
      {tab === "games" && linked && <GamesTab ctx={ctx} />}
      {tab === "sugg" && linked && <SaveSuggestions sync={sync} setSync={setSync} editing={editing} openForm={openForm} closeForm={closeForm} />}
      {tab === "pend" && linked && <PendTab ctx={ctx} showUnconfigured={showUnconfigured} onShow={() => changePref("show_unconfigured", setShowUnconfigured)(true)} editing={editing} />}
      {tab === "set" && settings}
      {tab === "ver" && <VersionTab ctx={ctx} />}
    </Focusable>
  );
}
