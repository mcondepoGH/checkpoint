// Tras guardar, mueve a la papelera los datos de lo que se quitó de la config (ya son huérfanos). Sin React.
import { listOrphans, trashOrphans } from '#src/shared/api/orphans.js';

// Checkpoints de un dispositivo: versiones con ese origen, sumadas en los listados de versiones de los juegos que lo usan.
export const deviceCheckpoints = (versionLists, id) =>
  versionLists.reduce((n, vs) => n + vs.filter((v) => (v.sources ?? []).some((s) => s.source === id)).length, 0);

// Lista «a la papelera» (ids de juego y de dispositivo). `kind`: 'games' | 'devices'.
export const markTrash = (trash, kind, id) => (trash[kind].includes(id) ? trash : { ...trash, [kind]: [...trash[kind], id] });

// Lo apuntado que ya no está en la config que se guarda: si se volvió a añadir (mismo id), sus datos siguen vivos y no se mueven.
export const pendingTrash = (trash, config) => ({
  games: (trash?.games ?? []).filter((id) => !(id in (config?.games ?? {}))),
  devices: (trash?.devices ?? []).filter((id) => !(id in (config?.devices ?? {}))),
});

// `games`: ids de juego; `devices`: ids de dispositivo. Un error no lanza: vuelve en `error` para que quien llama avise.
export async function trashRemoved({ games = [], devices = [] }) {
  if (!games.length && !devices.length) return { moved: [], skipped: [] };
  try {
    const { items = [] } = await listOrphans();
    const pick = items.filter((i) => (i.kind === 'game' && games.includes(i.game)) || (i.kind === 'origin' && devices.includes(i.source)));
    if (!pick.length) return { moved: [], skipped: [] };
    const r = await trashOrphans(pick.map((i) => ({ id: i.id, token: i.token })));
    return { moved: r?.moved ?? [], skipped: r?.skipped ?? [] };
  } catch (error) {
    return { moved: [], skipped: [], error };
  }
}
