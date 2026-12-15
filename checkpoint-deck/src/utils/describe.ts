import { GameRow, GameStatus, NameError, PairError, Ping, State, SyncState, UrlError } from "../api/types";
import { conflictText, describeCompat, filesText, syncError, wait } from "../texts";

// ---- textos (español) ----
export const URL_ERRORS: Record<UrlError, string> = {
  empty: "Escribe la dirección del hub.",
  scheme: "La dirección debe empezar por http:// o https://",
  credentials: "La dirección no puede llevar usuario ni contraseña.",
  path: "Escribe solo el servidor y el puerto, sin ruta (por ejemplo http://192.168.1.10:8088).",
  invalid: "La dirección no es válida.",
};

const PAIR_ERRORS: Record<PairError, string> = {
  connection: "No se pudo conectar con el hub. Revisa la dirección y que la Deck tenga red.",
  rate_limited: "El hub pide esperar antes de otra solicitud.",
  busy: "El hub tiene demasiadas solicitudes pendientes. Inténtalo más tarde.",
  hub_error: "El hub respondió con un error inesperado. Mira sus registros.",
  bad_response: "La respuesta del hub no es la esperada. ¿Es un hub de Checkpoint?",
  settings: "No se pudo guardar la clave en la Deck.",
  name_invalid: "El hub no acepta el nombre de este dispositivo. Cámbialo y vuelve a vincular.",
};

// Mismas reglas que el hub para el nombre de un dispositivo (las valida main.py; aquí solo se explican)
export const NAME_ERRORS: Record<NameError, string> = {
  empty: "Escribe un nombre para este dispositivo.",
  spaces: "El nombre no puede llevar espacios dobles.",
  too_long: "El nombre es demasiado largo (máximo 64 caracteres).",
  slash: "El nombre no puede llevar «/» ni «\\».",
  control: "El nombre lleva caracteres no permitidos.",
  dots: "El nombre no puede ser solo puntos.",
};

export const NAME_HELP =
  "Si tienes varias Decks, usa un nombre distinto en cada una; con el mismo nombre el hub las trataría como el mismo dispositivo y la clave de una dejaría sin acceso a la otra";

export function describe(s: State): string {
  switch (s.status) {
    case "unlinked":
      return "Sin vincular.";
    case "waiting":
      return "Esperando aceptación en el hub.";
    case "linked":
      return `Vinculado a ${s.device ?? "este dispositivo"}.`;
    case "rejected":
      return "El hub rechazó la solicitud.";
    case "expired":
      return "La solicitud caducó. Vuelve a vincular.";
    case "error":
      return (PAIR_ERRORS[s.error ?? "hub_error"] ?? PAIR_ERRORS.hub_error) + wait(s.wait_s);
  }
}

export function describePing(p: Ping): string {
  switch (p.result) {
    case "ok": {
      const base = p.device ? `Conectado como ${p.device}.` : "Conectado (la clave no es de un dispositivo).";
      const warn = describeCompat(p.compat, p);
      return warn ? `${base} ${warn}` : base;
    }
    case "not_linked":
      return "Primero vincula la Deck con el hub.";
    case "unauthorized":
      return "El hub no acepta la clave. Quizá se revocó: desvincula y vuelve a vincular.";
    case "rate_limited":
      return "Demasiados intentos." + wait(p.wait_s);
    case "connection":
      return "No se pudo conectar con el hub. Revisa la dirección y la red.";
    case "hub_error":
      return "El hub respondió con un error inesperado.";
  }
}

// Texto que se parte en varias líneas (direcciones y rutas largas) en vez de cortarse

const GAME_STATES: Record<Exclude<GameStatus, "error">, string> = {
  unknown: "Sin comprobar",
  up_to_date: "Al día",
  upload: "Hay cambios en la Deck: se subirán",
  download: "Hay cambios en el hub: se bajarán",
  conflict: "Conflicto: cambios en los dos lados, no se toca nada",
  no_path: "Sin ruta en el hub",
  missing_dir: "Carpeta no encontrada",
  disabled: "Desactivado",
};

export function gameText(g: GameRow): string {
  if (g.state === "conflict") return conflictText(g);
  return g.state === "error" ? syncError(g.code ?? "hub_error", g.params as { wait_s?: number }) : GAME_STATES[g.state];
}

/** Última sincronización en una línea; `when` es el tiempo ya formateado (sin él no hay coma colgante). */
export function lastText(g: GameRow, when?: string): string | null {
  if (g.last?.state !== "uploaded" && g.last?.state !== "downloaded") return when ? `Última sincronización: ${when}.` : null;
  const n = g.last.files !== undefined ? ` (${filesText(g.last.files)})` : "";
  const t = when ? `, ${when}` : "";
  if (g.last.state === "uploaded") return `Última sincronización: subido${n}${t}.`;
  if (g.last.state === "downloaded")
    return `Última sincronización: bajado${n}${t}. Tu carpeta anterior quedó como copia de seguridad.`;
  return null;
}

export function progressText(s: SyncState, games: GameRow[]): string {
  const name = games.find((g) => g.id === s.game)?.name;
  const prefix = s.kind === "sync_all" && s.count > 0 ? `Juego ${s.index}/${s.count}${name ? ` (${name})` : ""}: ` : "";
  if (s.kind === "refresh") return "Buscando juegos de Steam…";
  if (s.kind === "resolve" && !s.phase) return "Resolviendo el conflicto…";
  if (s.phase === "upload") return `${prefix}Subiendo ${s.done}/${s.total} ficheros…`;
  if (s.phase === "download") return `${prefix}Bajando ${s.done}/${s.total} ficheros…`;
  if (s.phase === "scan") return `${prefix}Leyendo la carpeta…`;
  if (s.kind === "check" || s.kind === "check_one") return `Comprobando${s.count > 0 ? ` ${s.index}/${s.count}` : ""}…`;
  return `${prefix}Trabajando…`;
}

export const mmss = (s: number) =>
  `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
