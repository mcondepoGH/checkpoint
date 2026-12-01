import { MutableRefObject, useEffect, useRef, useState } from "react";
import { cancelSync, getSyncState, listGames, syncAll } from "../api/callables";
import { SyncState } from "../api/types";
import { showToast } from "../components/ui";
import { ToastKind } from "../events/autosync";
import { capture } from "../events/capture";
import { BANNER, HOME_STATUS, SYNC_CANCELLED_TOAST, SYNC_CUT_TOAST, summaryToast } from "../texts";
import { Level, summaryLevel, tally } from "../utils/panel";
import { setShared } from "./shared";

// ---- «Sincronizar todo»: resultado al terminar (toast y banner), aunque el panel esté cerrado ----
let runWatch: ReturnType<typeof setInterval> | null = null;
let userCancelled = false;
export function stopRunWatch(): void {
  if (runWatch) clearInterval(runWatch);
  runWatch = null;
}
function finishRun(s: SyncState): void {
  const plan = s.plan ?? [];
  const results = s.results ?? {};
  if (userCancelled) {
    userCancelled = false;
    setShared({ summary: null });
    showToast("info", SYNC_CANCELLED_TOAST);
    return;
  }
  if (s.error === "plugin_outdated") {
    setShared({ compat: "plugin_outdated" });
    showToast("error", HOME_STATUS.outdated);
    return;
  }
  if (plan.length === 0) {
    if (s.error === "connection") setShared({ online: false });
    if (s.error) showToast(s.error === "connection" ? "warn" : "error", s.error === "connection" ? HOME_STATUS.offline : BANNER.failedTitle.replace(/\.$/, ""));
    return;
  }
  const t = tally(plan, results);
  const offline = Object.values(results).some((r) => r.code === "connection");
  setShared({ summary: t, online: !offline, ...(t.interrupted ? {} : { firstSync: false }) });
  if (t.interrupted) showToast("warn", SYNC_CUT_TOAST);
  else showToast(LEVEL_KIND[summaryLevel(t)], summaryToast(t));
}
function watchRun(): void {
  if (runWatch) return;
  runWatch = setInterval(() => {
    getSyncState()
      .then((s) => {
        if (s.running) return;
        stopRunWatch();
        finishRun(s);
      })
      .catch(capture("seguimiento de la sincronización"));
  }, 1000);
}
const LEVEL_KIND: Record<Level, ToastKind> = { ok: "ok", info: "info", warn: "warn", error: "error" };
/** Lanza `sync_all` (también «los demás juegos»: el backend deja el juego abierto como «game_running», que no cuenta como error). */
export function startAll(): Promise<SyncState> {
  userCancelled = false;
  setShared({ summary: null });
  const p = syncAll();
  watchRun();
  return p;
}
export function cancelAll(): Promise<SyncState> {
  userCancelled = true;
  return cancelSync();
}

// ---- estado de la tarea de fondo, compartido por todas las pestañas (una sola consulta por segundo) ----
export function useSync(enabled: boolean): [SyncState | null, (s: SyncState) => void, MutableRefObject<boolean>] {
  const [sync, setSync] = useState<SyncState | null>(null);
  const started = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    if (!enabled) return;
    const poll = async () => {
      const s = await getSyncState();
      if (!mounted.current) return;
      setSync(s);
      // La primera vez que se abre el panel, se comprueba el estado de los juegos
      if (!started.current && !s.running && s.games.length === 0 && !s.error) {
        started.current = true;
        const l = await listGames();
        if (mounted.current) setSync(l);
      }
    };
    poll().catch(capture("estado de los juegos"));
    const t = setInterval(() => poll().catch(capture("estado de los juegos")), 1000);
    return () => clearInterval(t);
  }, [enabled]);
  return [sync, setSync, mounted];
}

export async function waitIdle(mounted: MutableRefObject<boolean>): Promise<SyncState | null> {
  for (let i = 0; i < 600 && mounted.current; i++) {
    const s = await getSyncState();
    if (!s.running) return s;
    await new Promise((r) => setTimeout(r, 500));
  }
  return null;
}
