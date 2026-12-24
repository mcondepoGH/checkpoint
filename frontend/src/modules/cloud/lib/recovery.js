// «Recuperar de la nube» sin React: total de lo elegido y la petición del plan, que puede tardar.
import { getConfig } from '#src/shared/api/config.js';
import { getRecovery } from '../api/cloud.js';

// `count` y `size` del plan son lo que se asocia solo; cada fila elegida suma lo suyo según el juego de destino.
// Es un máximo si dos juegos van al mismo destino con versiones de igual fecha y origen: el hub las descarga una vez.
export const totalOf = (plan, choice) =>
  plan.unmatched.reduce(
    (sum, row) => {
      const target = choice[row.id];
      if (!target) return sum;
      const { count, size } = row.targets[target] ?? row;
      return { count: sum.count + count, size: sum.size + size };
    },
    { count: plan.count, size: plan.size },
  );

export const proposed = (plan, games) =>
  Object.fromEntries(plan.unmatched.map((row) => [row.id, games.some((g) => g.value === row.proposal) ? row.proposal : '']));

export const requestOf = (plan, choice) => ({
  hub: plan.hub,
  games: Object.fromEntries(plan.unmatched.filter((row) => choice[row.id]).map((row) => [row.id, choice[row.id]])),
});

const CLOSED = { open: false, plan: null, games: [], choice: {}, pending: null, error: null, nothing: false };

// `pending`: hub que se está pidiendo ('' si es el que toque), null sin petición. Solo vale la última respuesta.
export function createRecoveryFlow(over = {}) {
  const api = { getRecovery, getConfig, ...over };
  const subs = new Set();
  let snap = CLOSED;
  let turn = 0;
  const set = (patch) => {
    snap = { ...snap, ...patch };
    subs.forEach((f) => f());
  };

  const ask = async (hub) => {
    const mine = ++turn;
    set({ pending: hub ?? '', error: null, nothing: false });
    try {
      // Los juegos, los guardados en el hub: son los que admite la recuperación.
      const [plan, { config }] = await Promise.all([api.getRecovery(hub), api.getConfig()]);
      if (mine !== turn) return;
      const games = Object.entries(config?.games ?? {}).map(([value, g]) => ({ value, label: g.name }));
      const empty = !plan.count && !plan.unmatched.length;
      // Con copias de otros hubs la ventana se abre aunque a este no le falte nada: es donde se cambia de hub.
      const open = snap.open || !empty || plan.hubs.length > 1;
      set({ pending: null, plan, games, choice: proposed(plan, games), open, nothing: !open });
    } catch (e) {
      if (mine === turn) set({ pending: null, error: e });
    }
  };

  return {
    get: () => snap,
    subscribe(f) {
      subs.add(f);
      return () => subs.delete(f);
    },
    start: () => (snap.pending === null && !snap.open ? ask() : undefined),
    pickHub: ask,
    pick: (game, target) => set({ choice: { ...snap.choice, [game]: target } }),
    dismiss: () => set({ error: null, nothing: false }),
    close() {
      turn += 1;
      set(CLOSED);
    },
  };
}
