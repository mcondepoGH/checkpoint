// Estado de la pestaña «Copias en la nube», sin React: lo lee la pestaña (useSyncExternalStore).
import { cachedAction, cachedRequest, peekCached } from '#src/shared/lib/viewCache.js';
import { startPolling } from '#src/shared/lib/poll.js';
import { getCloud, putEnabled, retryCloud } from '../api/cloud.js';

const BUSY_POLL_MS = 3000;
const IDLE_POLL_MS = 30000;
export const pollMs = (state) => (state?.status?.state === 'uploading' ? BUSY_POLL_MS : IDLE_POLL_MS);
export const uploadFailed = (state) => !!state?.enabled && state.status?.state === 'error';

// Refresco solo con la subpestaña abierta (`active`) y el navegador a la vista; devuelve cómo pararlo.
export function watchCloud(store, active, ms, doc, timers) {
  if (!active) return undefined;
  return startPolling(() => store.load(), ms, doc, timers);
}

export function createCloudStore(over = {}) {
  const api = { getCloud, putEnabled, retryCloud, ...over };
  const subs = new Set();
  let snap = { state: peekCached('cloud'), loadError: null, actionError: null, policyError: null, busy: '', settingUp: false };
  let reading = null;
  // Sin configurar al llegar: la tarjeta de conexión sigue a la vista tras guardar, hasta que se use el interruptor.
  const settle = (s) => (s.state && !s.state.configured ? { ...s, settingUp: true } : s);
  snap = settle(snap);
  const set = (patch) => {
    snap = settle({ ...snap, ...patch });
    subs.forEach((f) => f());
  };

  // Un error dura hasta la siguiente acción, guardar la conexión o un sondeo que muestre logrado lo que falló (`solved`).
  const clean = { actionError: null, policyError: null };
  let solved = null;

  // `fresh`: tras un cambio fallido no sirve la lectura que ya estuviera en vuelo.
  const load = (fresh = false) => {
    if (reading && !fresh) return reading;
    const mine = cachedRequest('cloud', api.getCloud).then(
      (state) => set({ state, loadError: null, ...(!fresh && solved?.(state) && { actionError: null }) }),
      (e) => set({ loadError: e }),
    );
    reading = mine;
    return mine.finally(() => {
      if (reading === mine) reading = null;
    });
  };

  const act = async (kind, request, done, after) => {
    if (snap.busy) return;
    solved = done;
    set({ busy: kind, ...clean });
    try {
      set({ state: await cachedAction('cloud', request), ...after });
    } catch (e) {
      set({ actionError: e });
      await load(true);
    } finally {
      set({ busy: '' });
    }
  };

  return {
    get: () => snap,
    subscribe(f) {
      subs.add(f);
      return () => subs.delete(f);
    },
    load,
    toggle: (enabled) =>
      act(
        'toggle',
        () => api.putEnabled(enabled),
        (s) => s.enabled === enabled,
        { settingUp: false },
      ),
    retry: () => act('retry', api.retryCloud, (s) => ['idle', 'off'].includes(s.status?.state)),
    setBusy: (busy) => set({ busy, ...(busy && clean) }),
    setPolicyError: (policyError) => set({ policyError }),
    saved: (state) => set({ state, ...clean }),
  };
}
