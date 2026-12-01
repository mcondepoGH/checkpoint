import { useEffect, useState } from "react";
import { RunningApps } from "../events/autosync";
import { TabId, UpdateInfo } from "../texts";
import { Tally } from "../utils/panel";

// ============================================================================================================
// Panel por pestañas (1.3.0). Todo lo que debe seguir vivo con el plugin cargado (no solo con el panel abierto) vive en
// este almacén de módulo; los componentes lo leen con `useShared`.
// ============================================================================================================
export interface Shared {
  tab: TabId;
  online: boolean; // última noticia de conexión con el hub (ping, tarea o aviso del backend)
  compat: string | null; // `plugin_outdated` = este plugin no vale para el hub
  update: UpdateInfo | null; // última comprobación de versión (manual o automática)
  version: string | null;
  firstSync: boolean; // esta Deck se acaba de vincular en esta sesión: falta la primera sincronización
  summary: Tally | null; // resumen de la última «Sincronizar todo» (banner hasta cerrarlo)
}
export const shared: Shared = { tab: "home", online: true, compat: null, update: null, version: null, firstSync: false, summary: null };
const sharedListeners = new Set<() => void>();
export function setShared(p: Partial<Shared>): void {
  Object.assign(shared, p);
  sharedListeners.forEach((f) => f());
}
export function useShared(): Shared {
  const [, tick] = useState(0);
  useEffect(() => {
    const f = () => tick((n) => n + 1);
    sharedListeners.add(f);
    return () => {
      sharedListeners.delete(f);
    };
  }, []);
  return shared;
}

export const runningApps = new RunningApps(); // juegos de Steam abiertos ahora (los eventos de `startGameWatch`)
