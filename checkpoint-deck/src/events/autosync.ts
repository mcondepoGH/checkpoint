// Avisos automáticos de abrir y cerrar juegos (Tramo 5). Dos piezas sin dependencias de Decky, para probarlas con Node:
// - `startGameWatch` (con `onRaw` opcional para diagnosticar los eventos que el filtro descarta): escucha a Steam (`SteamClient.GameSessions.RegisterForAppLifetimeNotifications`, API INTERNA sin
//   contrato estable: una actualización de Steam puede romperla; los toasts confirman que funciona en una Deck real) y avisa al backend con (appid, abierto).
// - `startNoticePump` + `noticeText`: recoge los avisos que deja el backend (`take_notices`) y los convierte en toasts.
import { LastNotice, TOAST_MAX, syncError } from "../texts";

export { TOAST_MAX };

interface Registration {
  unregister?: () => void;
}
interface SteamLike {
  GameSessions?: {
    RegisterForAppLifetimeNotifications?: (cb: (n: unknown) => void) => Registration | undefined;
  };
}

/** Registra el escuchador. Devuelve la función que lo quita (idempotente). `onProblem` recibe lo que falle. */
export function startGameWatch(
  steam: SteamLike | undefined,
  send: (appid: number, running: boolean) => void,
  onProblem: (e: Error) => void,
  onRaw?: (unAppID: string, tipo: string, bRunning: string) => void,
): () => void {
  const register = steam?.GameSessions?.RegisterForAppLifetimeNotifications;
  if (typeof register !== "function") {
    onProblem(new Error("SteamClient.GameSessions no está disponible: no se detectará abrir ni cerrar juegos"));
    return () => undefined;
  }
  let last = "";
  let reg: Registration | undefined;
  try {
    reg = register.call(steam!.GameSessions, (raw: unknown) => {
      const n = raw as { unAppID?: unknown; bRunning?: unknown } | null | undefined;
      // Diagnóstico: el evento crudo (solo estos tres campos, como texto) antes del filtro; nunca debe lanzar
      try {
        onRaw?.(String(n?.unAppID), typeof n?.unAppID, String(n?.bRunning));
      } catch {
        /* el diagnóstico no puede romper la detección */
      }
      const appid = n?.unAppID;
      // appid 0 = juego que no es de Steam (sin soportar en el MVP); lo demás mal formado se ignora
      if (typeof appid !== "number" || !Number.isInteger(appid) || appid <= 0 || typeof n?.bRunning !== "boolean") return;
      const key = `${appid}:${n.bRunning}`;
      if (key === last) return; // Steam repite el aviso (una vez por instancia)
      last = key;
      try {
        send(appid, n.bRunning);
      } catch (e) {
        onProblem(e instanceof Error ? e : new Error(String(e)));
      }
    });
  } catch (e) {
    onProblem(e instanceof Error ? e : new Error(String(e)));
    return () => undefined;
  }
  let stopped = false;
  return () => {
    if (stopped) return;
    stopped = true;
    try {
      reg?.unregister?.();
    } catch {
      /* al descargar el plugin no hay nada más que hacer */
    }
  };
}

// ---- avisos del backend ----
export interface Notice {
  id: number;
  code: string;
  game: string | null;
  level: "info" | "warning" | "error";
  params: { files?: number; reason?: string };
}
export interface Toast {
  title: string;
  body: string;
  level: Notice["level"];
  kind: ToastKind; // icono del toast (éxito separado de info)
  code: string;
}

/** Textos de un aviso del backend. `toast`: cuerpo del toast de Decky, SIN nombre de juego, entero y como mucho `TOAST_MAX`
 *  caracteres. `rest`: texto del aviso (panel), que lleva delante el nombre del juego si el aviso es de uno (`game`). */
const NOTICE_TEXTS: Record<string, { toast: string; rest: string; game: boolean }> = {
  downloaded: { toast: "Partida actualizada desde el hub", rest: "partida actualizada desde el hub", game: true },
  uploaded: { toast: "Partida enviada al hub correctamente", rest: "partida enviada al hub correctamente", game: true },
  up_to_date: { toast: "Partida al día, sin cambios pendientes", rest: "partida al día, sin cambios pendientes", game: true },
  no_path: { toast: "Falta la carpeta de guardado del juego", rest: "falta la carpeta de guardado del juego", game: true },
  missing_dir: { toast: "No se encuentra la carpeta de guardado", rest: "no se encuentra la carpeta de guardado", game: true },
  conflict: { toast: "Conflicto: elige qué partida conservar", rest: "conflicto: elige qué partida conservar", game: true },
  joined: { toast: "Juego unido a esta Deck correctamente", rest: "juego unido a esta Deck correctamente", game: true },
  queued: { toast: "Sin conexión: sincronizará al reconectar", rest: "Sin conexión: sincronizará al reconectar", game: false },
  offline_open: { toast: "Sin conexión: no se pudo sincronizar", rest: "Sin conexión: no se pudo sincronizar", game: false },
  unauthorized: { toast: "Clave no válida: vuelve a vincular", rest: "Clave no válida: vuelve a vincular", game: false },
  sync_failed: { toast: "No se pudo sincronizar: revisa los avisos", rest: "no se pudo sincronizar: revisa los avisos", game: true },
};
const DEFAULT_TEXTS = { toast: "Nuevo aviso de Checkpoint", rest: "nuevo aviso de Checkpoint", game: true };
const upFirst = (t: string): string => (t ? t.charAt(0).toUpperCase() + t.slice(1) : t);

/** «<nombre>: <resto>» sin recortar nada: el nombre y el resto enteros (para el panel). */
export const fullLine = (name: string, rest: string): string => `${name}: ${rest}`;
/** Texto COMPLETO de un aviso (para «Último aviso»): con el nombre entero del juego si el aviso es de un juego (sin inventar
 *  uno si falta) y, en un fallo de sincronización, el motivo conocido ya saneado. Nunca recortado. */
export function noticeFullText(n: Notice): string {
  const t = NOTICE_TEXTS[n.code] ?? DEFAULT_TEXTS;
  let rest = t.rest;
  if (n.code === "sync_failed" && n.params?.reason) rest += `. ${syncError(String(n.params.reason))}`;
  if (!t.game) return rest;
  return n.game ? fullLine(n.game, rest) : upFirst(rest);
}

/** Toast: título corto y cuerpo SIN nombre de juego (máx. `TOAST_MAX` caracteres, sin punto final; Decky corta los largos).
 *  El aviso con el juego y los detalles van a `noticeFullText`, al panel y al log. */
export function noticeText(n: Notice): Toast {
  const body = (NOTICE_TEXTS[n.code] ?? DEFAULT_TEXTS).toast;
  return { title: "Checkpoint", body, level: n.level, kind: noticeKind(n), code: n.code };
}

type Timers = { setInterval: (f: () => void, ms: number) => unknown; clearInterval: (id: unknown) => void };
const defaultTimers: Timers = {
  setInterval: (f, ms) => globalThis.setInterval(f, ms),
  clearInterval: (id) => globalThis.clearInterval(id as number),
};

// Último aviso entregado, solo en memoria del front (el panel lo lee con `getLastNotice`)
let lastNotice: LastNotice | null = null;
export function getLastNotice(): LastNotice | null {
  return lastNotice;
}
const hhmm = (d: Date) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;

/** Consulta cada `ms` los avisos del backend y los muestra. Nunca se solapa: una consulta a la vez. */
export function startNoticePump(
  take: () => Promise<Notice[]>,
  show: (t: Toast) => void,
  onProblem: (e: Error) => void,
  ms = 2000,
  timers: Timers = defaultTimers,
  now: () => Date = () => new Date(),
): () => void {
  let busy = false;
  const tick = async () => {
    if (busy) return;
    busy = true;
    try {
      const list = await take();
      for (const n of Array.isArray(list) ? list : []) {
        const t = noticeText(n);
        lastNotice = { time: hhmm(now()), text: noticeFullText(n) }; // entregado por el backend, aunque el toast falle
        try {
          show(t);
        } catch (e) {
          onProblem(e instanceof Error ? e : new Error(String(e)));
        }
      }
    } catch (e) {
      onProblem(e instanceof Error ? e : new Error(String(e)));
    } finally {
      busy = false;
    }
  };
  const id = timers.setInterval(tick, ms);
  return () => timers.clearInterval(id);
}

// ---- nivel visual del toast (icono) y juegos abiertos ----
export type ToastKind = "ok" | "info" | "warn" | "error";
const OK_CODES = new Set(["uploaded", "downloaded", "up_to_date", "joined"]);
/** Los toasts de Decky solo admiten título, cuerpo, icono y duración: el nivel se dice con el icono. «Éxito» se separa de «info». */
export function noticeKind(n: Pick<Notice, "code" | "level">): ToastKind {
  if (n.level === "error") return "error";
  if (n.level === "warning") return "warn";
  return OK_CODES.has(n.code) ? "ok" : "info";
}
/** Duración en ms: lo informativo y lo conseguido, poco; los avisos y fallos, más. */
export const toastDuration = (k: ToastKind): number => (k === "ok" || k === "info" ? 6000 : 12000);

/** Juegos de Steam abiertos ahora (según los eventos de `startGameWatch`), con suscripción para refrescar el panel. */
export class RunningApps {
  private apps = new Set<number>();
  private subs = new Set<() => void>();
  set(appid: number, running: boolean): void {
    const had = this.apps.has(appid);
    if (running) this.apps.add(appid);
    else this.apps.delete(appid);
    if (had !== running) this.subs.forEach((f) => f());
  }
  snapshot(): ReadonlySet<number> {
    return new Set(this.apps);
  }
  subscribe(f: () => void): () => void {
    this.subs.add(f);
    return () => this.subs.delete(f);
  }
}
