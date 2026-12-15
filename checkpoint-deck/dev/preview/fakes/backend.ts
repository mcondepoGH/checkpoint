// Backend falso del banco de pruebas: una respuesta por cada `callable` de src/api/callables.ts. Datos inventados.
// Los tipos de src/api/types.ts solo comprueban los datos que se construyen aquí; que cada nombre de callable tenga
// respuesta lo comprueba tests/preview.test.mjs (`handlers` es un Record<string, ...>, tsc no lo vigila).
// shortcut: las acciones no tocan el disco ni la red; solo cambian lo justo para que se vea reaccionar el panel.
import type { Configured, GameRow, GameStatus, SaveResult, State, SyncState } from "../../../src/api/types";

export const ESTADOS = ["sin-vincular", "vinculado", "sincronizando", "error", "conflicto"] as const;
export type Estado = (typeof ESTADOS)[number];

const NOW = () => Math.floor(Date.now() / 1000);
const HUB = "http://192.168.1.10:8088";
const GAMES: [string, string, number, GameStatus][] = [
  ["elden-ring", "Elden Ring", 1245620, "up_to_date"],
  ["hollow-knight", "Hollow Knight", 367520, "upload"],
  ["stardew-valley", "Stardew Valley", 413150, "download"],
  ["celeste", "Celeste", 504230, "up_to_date"],
  ["hades", "Hades", 1145360, "up_to_date"],
];
const TOTAL_FILES = 12;

export function makeBackend(estado: Estado, now: () => number = Date.now) {
  let linked = estado !== "sin-vincular";
  let pairing = 0; // sondeos desde que se pulsó «Vincular» (0 = sin solicitud)
  let syncCalls = 0; // contador de get_sync_state: hace avanzar los ficheros
  let busyLeft = estado === "sincronizando" ? Infinity : 0;
  let hubUrl = HUB;
  let deviceName = "Steam Deck";
  const enabled: Record<string, boolean> = {};

  // Con el reloj, dos juegos pasan de «al día» a «por subir/bajar» y vuelven (cada 4 s): algo visible cambia en Inicio
  const state = (g: GameStatus, i: number): GameStatus => {
    const tick = Math.floor(now() / 4000);
    if (i === 3 && tick % 2) g = "upload";
    if (i === 4 && tick % 3 === 0) g = "download";
    if (estado === "conflicto" && i === 1) return "conflict";
    if (estado === "error" && i === 1) return "error";
    return g;
  };
  const rows = (): GameRow[] =>
    GAMES.map(([id, name, appid, st], i) => {
      const on = enabled[id] ?? true;
      return { id, name, appid, enabled: on, state: on ? state(st, i) : "disabled", last_at: Math.floor(now() / 1000) - 3600 * (i + 1), last: { state: "uploaded", files: 3 + i }, ...(estado === "error" && i === 1 ? { code: "hub_error" } : {}) };
    });

  const getState = (): State => {
    if (pairing) {
      pairing++;
      if (pairing > 8) {
        pairing = 0;
        linked = true;
      } else return { hub_url: hubUrl, device_name: deviceName, status: "waiting", code: "4F7K-29QX", seconds_left: 300 - pairing * 2 };
    }
    return linked ? { hub_url: hubUrl, device_name: deviceName, status: "linked", device: deviceName } : { hub_url: hubUrl, device_name: deviceName, status: "unlinked" };
  };

  const syncState = (): SyncState => {
    const base: SyncState = { running: false, kind: null, game: null, phase: null, done: 0, total: 0, index: 0, count: 0, error: null, error_params: {}, error_detail: null, summary: null, plan: [], results: {}, games: [], unconfigured: [] };
    if (!linked) return base;
    const games = rows();
    const unconfigured = [
      { appid: 1091500, name: "Cyberpunk 2077", source: "steam" },
      { appid: 292030, name: "The Witcher 3", source: "steam" },
    ];
    const out: SyncState = { ...base, games, unconfigured, summary: { found: 7, associated: 5, suggested: 2, unchanged: 5, ignored: 0 } };
    if (estado === "error") out.error = "hub_error";
    if (busyLeft > 0) {
      busyLeft--;
      const n = syncCalls++;
      const count = games.length;
      const idx = Math.floor(n / (TOTAL_FILES + 1)) % count;
      return { ...out, running: true, kind: "sync_all", game: games[idx].id, phase: "upload", done: n % (TOTAL_FILES + 1), total: TOTAL_FILES, index: idx + 1, count, plan: games.map((g) => g.id), error: null };
    }
    return out;
  };

  const kick = () => {
    busyLeft = TOTAL_FILES * 2;
    return syncState();
  };
  const saves: SaveResult = {
    ok: true,
    manifest: "demo",
    games: [
      { source: "steam", id: 1091500, name: "Cyberpunk 2077", confidence: "high", needs_confirmation: true, state: "found", paths: [{ path: "/home/deck/.local/share/Steam/steamapps/compatdata/1091500/pfx/drive_c/users/steamuser/Saved Games/CD Projekt Red/Cyberpunk 2077", exists: true, mtime: NOW() - 86400, size: 48_000_000, files: 22 }] },
      { source: "steam", id: 292030, name: "The Witcher 3", confidence: "high", needs_confirmation: true, state: "not_found_yet", paths: [] },
    ],
  };

  const handlers: Record<string, (a: unknown[]) => unknown> = {
    get_state: getState,
    set_hub_url: (a) => ((hubUrl = String(a[0])), { ok: true, hub_url: hubUrl }),
    set_device_name: (a) => ((deviceName = String(a[0])), { ok: true, device_name: deviceName }),
    start_pairing: () => ((pairing = 1), { ok: true, ...getState() }),
    cancel_pairing: () => ((pairing = 0), getState()),
    unlink: () => ((linked = false), (busyLeft = 0), getState()),
    test_connection: () => (estado === "error" ? { result: "connection" } : { result: linked ? "ok" : "not_linked", device: deviceName, compat: "ok", plugin_protocol: 1, min_plugin_protocol: 1 }),
    get_version: () => ({ version: "1.7.5", protocol: 1 }),
    check_update: () => ({ state: "up_to_date", current: "1.7.5", latest: "1.7.5" }),
    get_sync_state: syncState,
    refresh_library: kick,
    list_games: syncState,
    sync_game: kick,
    resolve_conflict: kick,
    sync_all: kick,
    cancel_sync: () => ((busyLeft = 0), syncState()),
    suggest_game: (a) => ({ ok: true, appid: Number(a[0]), name: "Cyberpunk 2077", path: "/home/deck/.local/share/Steam/steamapps/compatdata/1091500/pfx", home: "/home/deck", candidates: ["/home/deck/Documents"], source: "proton" }),
    picker_start: (a) => ({ ok: true, path: String(a[0] || "/home/deck") }),
    configure_game: (a): Configured => ({ ok: true, game: { id: String(a[1]).toLowerCase().replace(/\W+/g, "-"), name: String(a[1]), appid: Number(a[0]) } }),
    set_game_enabled: (a) => ((enabled[String(a[0])] = Boolean(a[1])), { ok: true, game: String(a[0]), enabled: Boolean(a[1]) }),
    game_event: () => ({ ok: true }),
    diag_game_event: () => ({ ok: true }),
    take_notices: () => [],
    get_prefs: () => ({ ok: true, show_unconfigured: true, lutris_lookup: true }),
    set_pref: (a) => ({ ok: true, [String(a[0])]: Boolean(a[1]) }),
    suggest_saves: () => saves,
    resolve_save_target: (a) => ({ ok: true, appid: Number(a[1]), name: "Cyberpunk 2077" }),
    apply_save_suggestion: (a) => ({ ok: true, appid: Number(a[1]), name: "Cyberpunk 2077", path: String(a[2]) }),
    get_compat: () => ({ compat: "ok" }),
    ack_version: () => ({ ok: true, current: "1.7.5", previous: "1.7.5" }),
    get_game_paths: () => ({ ok: true, paths: Object.fromEntries(GAMES.map(([id, name]) => [id, `/home/deck/Saves/${name}`])) }),
    suggest_changes: () => ({ ok: true, items: [] }),
    ignore_suggestion: () => ({ ok: true }),
    game_detail: () => ({ ok: true, path: "/home/deck/Saves/Demo", folder: { exists: true, size: 2_400_000, files: 9, mtime: NOW() - 7200 }, last: { at: NOW() - 3600, state: "uploaded", files: 4 } }),
    folder_info: () => ({ ok: true, size: 2_400_000, files: 9, mtime: NOW() - 7200 }),
    change_game_path: (a) => ({ ok: true, path: String(a[1]), previous: "/home/deck/Saves/Demo" }),
    report_error: () => ({ ok: true }),
  };

  return {
    has: (name: string) => name in handlers,
    call: async (name: string, args: unknown[]): Promise<unknown> => {
      const h = handlers[name];
      if (!h) throw new Error(`backend falso: sin respuesta para ${name}`);
      return h(args);
    },
  };
}
