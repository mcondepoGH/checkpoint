import { staticClasses } from "@decky/ui";
import { definePlugin } from "@decky/api";
import { FaCloud } from "react-icons/fa";
import { Content } from "./Content";
import { diagGameEvent, diagPowerEvent, gameEvent, takeNotices } from "./api/callables";
import { showToast } from "./components/ui";
import { startGameWatch, startNoticePump } from "./events/autosync";
import { startSuspendWatch } from "./events/suspend";
import { capture, startCapture, stopCapture } from "./events/capture";
import { stopPairWatch } from "./state/pairing";
import { runningApps, setShared } from "./state/shared";
import { stopRunWatch } from "./state/sync";
import { announceVersion, autoCheckUpdate } from "./state/update";

// Avisos de Steam y del backend: viven mientras el plugin esté cargado (no solo con el panel abierto)
let stopAuto: Array<() => void> = [];

function startAuto(): void {
  if (stopAuto.length) return;
  const problem = (context: string) => (e: Error) => capture(context)(e);
  const first = setTimeout(() => autoCheckUpdate().catch(capture("comprobación automática de versión")), 20_000);
  const every = setInterval(() => autoCheckUpdate().catch(capture("comprobación automática de versión")), 6 * 3600 * 1000);
  announceVersion().catch(capture("versión instalada"));
  stopAuto = [
    () => clearTimeout(first),
    () => clearInterval(every),
    stopPairWatch,
    stopRunWatch,
    startGameWatch(
      (globalThis as { SteamClient?: Parameters<typeof startGameWatch>[0] }).SteamClient,
      (appid, running) => {
        runningApps.set(appid, running);
        gameEvent(appid, running).catch(capture("aviso de abrir o cerrar un juego"));
      },
      problem("detección de juegos"),
      (a, t, r) => {
        // diagnóstico: si falla (p. ej. backend antiguo) se ignora, para no inundar «Fallos detectados»
        diagGameEvent(a, t, r).catch(() => undefined);
      },
    ),
    // diagnóstico de suspender y reanudar: solo al log del backend, con los juegos que el plugin cree abiertos
    startSuspendWatch(
      (globalThis as { SteamClient?: Parameters<typeof startSuspendWatch>[0] }).SteamClient,
      (kind) => {
        diagPowerEvent(kind, [...runningApps.snapshot()]).catch(() => undefined);
      },
      () => undefined,
    ),
    startNoticePump(
      takeNotices,
      (t) => {
        if (t.code === "queued" || t.code === "offline_open") setShared({ online: false });
        else if (t.kind === "ok") setShared({ online: true });
        showToast(t.kind, t.body, t.title);
      },
      problem("avisos de sincronización"),
    ),
  ];
}

function stopAutoAll(): void {
  stopAuto.forEach((f) => f());
  stopAuto = [];
}

export default definePlugin(() => {
  startCapture();
  startAuto();
  return {
    name: "Checkpoint",
    titleView: <div className={staticClasses.Title}>Checkpoint</div>,
    content: <Content />,
    icon: <FaCloud />,
    onDismount() {
      // El intervalo del panel se para al desmontar el componente; aquí se quitan los manejadores globales de fallos
      stopAutoAll();
      stopCapture();
    },
  };
});
