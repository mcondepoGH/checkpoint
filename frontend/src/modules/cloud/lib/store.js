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
  let snap = { state: peekCached('cloud'), loadError: null, actionError: null, busy: '', settingUp: false };
  let reading = null;
  // Sin configurar al llegar: la tarjeta de conexión sigue a la vista tras guardar, hasta que se use el interruptor.
  const settle = (s) => (s.state && !s.state.configured ? { ...s, settingUp: true } : s);
  snap = settle(snap);
  const set = (patch) => {
    snap = settle({ ...snap, ...patch });
    subs.forEach((f) => f());
  };

  // `fresh`: tras un cambio fallido no sirve la lectura que ya estuviera en vuelo.
  const load = (fresh = false) => {
    if (reading && !fresh) return reading;
    const mine = cachedRequest('cloud', api.getCloud).then(
      (state) => set({ state, loadError: null }),
      (e) => set({ loadError: e }),
    );
    reading = mine;
    return mine.finally(() => {
      if (reading === mine) reading = null;
    });
  };

  const act = async (kind, request, after) => {
    if (snap.busy) return;
    set({ busy: kind, actionError: null });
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
    toggle: (enabled) => act('toggle', () => api.putEnabled(enabled), { settingUp: false }),
    retry: () => act('retry', api.retryCloud),
    setBusy: (busy) => set({ busy }),
    saved: (state) => set({ state }),
  };
}
