// Estado de la pestaña «Copias en la nube», sin React: lo lee la pestaña (useSyncExternalStore).
import { cachedAction, cachedRequest, peekCached } from '#src/shared/lib/viewCache.js';
import { startPolling } from '#src/shared/lib/poll.js';
import { getCloud, postRecovery, putEnabled, retryCloud } from '../api/cloud.js';

const BUSY_POLL_MS = 3000;
const IDLE_POLL_MS = 30000;
const recovering = (state) => state?.recovery?.state === 'running';
export const pollMs = (state, retrying) =>
  retrying || state?.status?.state === 'uploading' || recovering(state) ? BUSY_POLL_MS : IDLE_POLL_MS;
export const uploadFailed = (state) => !!state?.enabled && state.status?.state === 'error';

// Refresco solo con la subpestaña abierta (`active`) y el navegador a la vista; devuelve cómo pararlo.
export function watchCloud(store, active, ms, doc, timers) {
  if (!active) return undefined;
  return startPolling(() => store.load(), ms, doc, timers);
}

export function createCloudStore(over = {}) {
  const api = { getCloud, putEnabled, retryCloud, postRecovery, ...over };
  const subs = new Set();
  let snap = {
    state: peekCached('cloud'),
    loadError: null,
    actionError: null,
    policyError: null,
    recoverError: null,
    busy: '',
    settingUp: false,
    retrying: false, // «Reintentar ahora»: hasta la primera lectura posterior a su respuesta
  };
  let reading = null;
  let retried = false;
  // Sin configurar al llegar: la tarjeta de conexión sigue a la vista tras guardar, hasta que se use el interruptor.
  const settle = (s) => (s.state && !s.state.configured ? { ...s, settingUp: true } : s);
  snap = settle(snap);
  const set = (patch) => {
    snap = settle({ ...snap, ...patch });
    subs.forEach((f) => f());
  };

  // Un error dura hasta la siguiente acción, guardar la conexión o un sondeo que muestre logrado lo que falló (`solved`).
  const clean = { actionError: null, policyError: null, recoverError: null };
  let solved = null;

  // `fresh`: tras un cambio fallido no sirve la lectura que ya estuviera en vuelo.
  const load = (fresh = false) => {
    if (reading && !fresh) return reading;
    const after = retried && { retrying: false };
    const mine = cachedRequest('cloud', api.getCloud).then(
      (state) =>
        set({
          state,
          loadError: null,
          ...(!fresh && solved?.(state) && { actionError: null }),
          // En marcha: lo que se intentó lanzar ya no ha fallado (o lo lanzó otro).
          ...(!fresh && recovering(state) && { recoverError: null }),
          ...after,
        }),
      (e) => set({ loadError: e, ...after }),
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
      return true;
    } catch (e) {
      set({ actionError: e });
      await load(true);
      return false;
    } finally {
      set({ busy: '' });
    }
  };

  const retry = async () => {
    if (snap.busy || snap.retrying) return;
    retried = false;
    set({ retrying: true });
    if (await act('retry', api.retryCloud, (s) => ['idle', 'off'].includes(s.status?.state))) retried = true;
    else set({ retrying: false }); // `act` ya ha releído el estado
  };

  // Su error se muestra en su tarjeta, no en la de estado.
  const recover = async (body) => {
    if (snap.busy) return;
    set({ busy: 'recover', ...clean });
    try {
      set({ state: await cachedAction('cloud', () => api.postRecovery(body)) });
    } catch (e) {
      set({ recoverError: e });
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
    recover,
    toggle: (enabled) =>
      act(
        'toggle',
        () => api.putEnabled(enabled),
        (s) => s.enabled === enabled,
        { settingUp: false },
      ),
    retry,
    setBusy: (busy) => set({ busy, ...(busy && clean) }),
    setPolicyError: (policyError) => set({ policyError }),
    saved: (state) => set({ state, ...clean }),
  };
}
