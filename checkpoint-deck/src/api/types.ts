import { GameFailure } from "../texts";
import { SaveGame } from "../utils/suggestions";

// ---- contrato con main.py (los nombres coinciden con los métodos de `Plugin`) ----
// La clave del dispositivo y el secreto de la solicitud NUNCA llegan aquí: solo el estado.
type Status = "unlinked" | "waiting" | "linked" | "rejected" | "expired" | "error";
export type PairError =
  | "connection"
  | "rate_limited"
  | "busy"
  | "hub_error"
  | "bad_response"
  | "settings"
  | "name_invalid";
export type NameError = "empty" | "spaces" | "too_long" | "slash" | "control" | "dots";
export type UrlError = "empty" | "scheme" | "credentials" | "path" | "invalid";

export interface State {
  hub_url: string;
  device_name: string;
  name_changed?: boolean;
  status: Status;
  code?: string;
  seconds_left?: number;
  retrying?: boolean;
  device?: string;
  error?: PairError;
  wait_s?: number;
}
export type Action = Partial<State> & { ok: boolean; url_error?: UrlError; name_error?: NameError };
export interface Ping {
  result: "ok" | "not_linked" | "unauthorized" | "rate_limited" | "connection" | "hub_error";
  device?: string | null;
  wait_s?: number;
  compat?: "ok" | "plugin_outdated" | "hub_old" | "plugin_unknown";
  min_plugin_protocol?: number | null;
  plugin_protocol?: number | null;
}

// ---- juegos y sincronización (tareas de fondo de main.py; la interfaz consulta `get_sync_state`) ----
export type GameStatus =
  | "unknown"
  | "up_to_date"
  | "upload"
  | "download"
  | "conflict"
  | "no_path"
  | "missing_dir"
  | "disabled"
  | "error";
export interface GameRow {
  id: string;
  name: string;
  appid: number | null;
  enabled: boolean;
  state: GameStatus;
  last_at?: number; // época de la última sincronización correcta (la recuerda el plugin)
  code?: string;
  params?: Record<string, unknown>;
  last?: { state: string; files?: number; code?: string };
}
export interface SyncState {
  running: boolean;
  busy?: boolean;
  kind: "refresh" | "check" | "check_one" | "sync_game" | "resolve" | "sync_all" | null;
  game: string | null;
  phase: "scan" | "upload" | "download" | null;
  done: number;
  total: number;
  index: number;
  count: number;
  error: string | null;
  error_params: { wait_s?: number; code?: string };
  error_detail: string | null; // tipo, mensaje y endpoint saneados del fallo (sin claves ni steamid)
  summary: {
    found: number;
    associated: number;
    suggested: number;
    unchanged: number;
    ignored: number;
  } | null;
  plan?: string[]; // sync_all: ids de los juegos que se recorren, en orden
  results?: Record<string, { state: string; code?: string; files?: number }>; // sync_all: lo hecho por juego
  games: GameRow[];
  unconfigured: { appid: number; name: string; source?: string }[]; // instalados en la Deck sin juego en el hub (tras buscar)
}
export interface Suggestion extends GameFailure {
  appid?: number;
  name?: string;
  path?: string;
  home?: string; // home de la Deck: donde abre el selector si no hay ruta
  candidates?: string[];
  browse_start?: string; // atajo de Lutris: dónde abre «Examinar…» (<prefijo>/drive_c/users, o el prefijo)
  source?: "proton" | "cloud" | "lutris" | "manifest" | "";
}
// Sugerencias del manifiesto propio (`suggest_saves`): una entrada por juego instalado que casa
export interface SaveResult extends GameFailure {
  manifest?: string;
  games?: SaveGame[];
  network_lookups?: number;
  lookups_pending?: number;
}
export interface SaveTarget extends GameFailure {
  appid?: number;
  name?: string;
}
export interface SaveApplied extends GameFailure {
  appid?: number;
  name?: string;
  path?: string;
}
export interface Configured extends GameFailure {
  game?: { id: string; name: string; appid: number; joined?: boolean };
}
export interface Toggled extends GameFailure {
  game?: string;
  enabled?: boolean;
}

// Carpeta distinta sugerida para un juego ya añadido (`suggest_changes`) y detalle de un juego (`game_detail`)
export interface ChangedItem {
  game: string;
  name: string;
  path: string;
  size?: number | null;
  files?: number | null;
  mtime?: number | null;
}
export interface ChangedPath extends GameFailure {
  path?: string;
  previous?: string | null;
}
export interface GameDetailData {
  ok: boolean;
  path?: string | null;
  folder?: { exists: boolean; size?: number | null; files?: number | null; mtime?: number | null; truncated?: boolean };
  last?: { at: number; state: string; files?: number } | null;
}

export const EMPTY_SYNC: SyncState = {
  running: false, kind: null, game: null, phase: null, done: 0, total: 0, index: 0, count: 0, error: null, error_params: {}, error_detail: null,
  summary: null, plan: [], results: {}, games: [], unconfigured: [],
};
