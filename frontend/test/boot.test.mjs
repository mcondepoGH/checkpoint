// Arranque de una sola vez, marca de sesión y adelanto de datos (funciones puras, sin DOM).
import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { cachedRequest, clearViewCache, dropCached, peekCached, prefetch } from '#src/shared/lib/viewCache.js';
import {
  bootData,
  bounded,
  BOOT_TIMEOUT_MS,
  hadSession,
  isStale,
  markSession,
  screenOf,
  BOOT_LOADING_MS,
  STATUS_WAIT_MS,
  PROMPT_WAIT_MS,
} from '#src/app/lib/boot.js';
import { aheadRequests } from '#src/app/lib/ahead.js';
import { initialState, reduce } from '#src/shared/lib/apikey.js';

const deferred = () => {
  let resolve;
  let reject;
  const promise = new Promise((ok, ko) => {
    resolve = ok;
    reject = ko;
  });
  return { promise, resolve, reject };
};
const tick = () => new Promise((ok) => setImmediate(ok));
const track = (promise) => {
  const s = { done: false };
  promise.then(
    (value) => Object.assign(s, { done: true, value }),
    (error) => Object.assign(s, { done: true, error }),
  );
  return s;
};

test('arranque: en blanco hasta saber la sesión y tener datos; desde el login se queda el formulario', () => {
  assert.equal(screenOf({ authed: null }), 'blank');
  assert.equal(screenOf({ authed: false }), 'login');
  assert.equal(screenOf({ authed: true, ready: false }), 'blank');
  assert.equal(screenOf({ authed: true, ready: false, entering: true }), 'login');
  assert.equal(screenOf({ authed: true, ready: true, entering: true }), 'app');
  assert.equal(screenOf({ authed: true, ready: false, error: new Error('x'), entering: true }), 'app');
  assert.equal(BOOT_LOADING_MS, 3000);
});

const boot = () => {
  const config = deferred();
  const status = deferred();
  const calls = [];
  const run = bootData({
    getConfig: () => (calls.push('config'), config.promise),
    getStatus: () => (calls.push('status'), status.promise),
  });
  return { config, status, calls, s: track(run) };
};

test('arranque: config y status a la vez; listo con los dos', async () => {
  const b = boot();
  assert.deepEqual([...b.calls].sort(), ['config', 'status']);
  b.config.resolve('cfg');
  await tick();
  assert.equal(b.s.done, false);
  b.status.resolve({});
  await tick();
  assert.equal(b.s.value, 'cfg');
});

test('arranque: un status lento o fallido no retiene la app; un fallo de config sale enseguida', async () => {
  assert.equal(STATUS_WAIT_MS, 2500);
  mock.timers.enable({ apis: ['setTimeout'] });
  const slow = boot();
  mock.timers.tick(5000); // el plazo cuenta desde que llega la config
  slow.config.resolve('cfg');
  await tick();
  assert.equal(slow.s.done, false);
  mock.timers.tick(STATUS_WAIT_MS - 1);
  await tick();
  assert.equal(slow.s.done, false);
  mock.timers.tick(1);
  await tick();
  assert.equal(slow.s.value, 'cfg');
  mock.timers.reset();

  const noStatus = boot();
  noStatus.status.reject(new Error('s'));
  noStatus.config.resolve('cfg');
  await tick();
  assert.equal(noStatus.s.value, 'cfg');

  const noConfig = boot();
  const error = new Error('c');
  noConfig.config.reject(error);
  await tick();
  assert.equal(noConfig.s.error, error);
});

test('versión anunciada: sin config cargada no hay nada caducado; luego sí, si no coincide', () => {
  assert.equal(isStale(null, { version: 'v1' }), false);
  assert.equal(isStale('v2', null), false);
  assert.equal(isStale('v2', { version: 'v2' }), false);
  assert.equal(isStale('v2', { version: 'v1' }), true);
});

const promptBoot = () => {
  const invite = deferred();
  const seen = [];
  let asked = false;
  const run = bootData({
    getConfig: async () => 'cfg',
    getStatus: async () => ({}),
    getPrompt: () => ((asked = true), invite.promise),
    onPrompt: (v) => seen.push(v),
  });
  return { invite, seen, asked, s: track(run) };
};

test('arranque: la invitación a notificar se pide desde el principio y entra en la primera pintada', async () => {
  const b = promptBoot();
  assert.equal(b.asked, true);
  await tick();
  assert.equal(b.s.done, false);
  b.invite.resolve(true);
  await tick();
  assert.deepEqual([b.seen, b.s.value], [[true], 'cfg']);
});

test('arranque: una invitación lenta no retiene la app y ya no se enseña en esa visita; si falla, tampoco', async () => {
  assert.equal(PROMPT_WAIT_MS, 300);
  mock.timers.enable({ apis: ['setTimeout'] });
  const slow = promptBoot();
  await tick();
  mock.timers.tick(PROMPT_WAIT_MS - 1);
  await tick();
  assert.equal(slow.s.done, false);
  mock.timers.tick(1);
  await tick();
  assert.equal(slow.s.value, 'cfg');
  slow.invite.resolve(true);
  await tick();
  assert.deepEqual(slow.seen, [false]);
  mock.timers.reset();

  const failed = promptBoot();
  failed.invite.reject(new Error('p'));
  await tick();
  assert.deepEqual([failed.seen, failed.s.value], [[false], 'cfg']);
});

test('marca de sesión: solo un booleano, se pone y se quita', () => {
  const data = new Map();
  const store = {
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => data.set(k, v),
    removeItem: (k) => data.delete(k),
  };
  assert.equal(hadSession(store), false);
  markSession(store, true);
  assert.deepEqual([...data.values()], ['1']);
  assert.equal(hadSession(store), true);
  markSession(store, false);
  assert.equal(data.size, 0);
  assert.equal(hadSession(null), false);
});

test('adelanto en vuelo: quien abre la vista reutiliza la petición, una sola vez', async () => {
  clearViewCache();
  const first = deferred();
  let n = 0;
  prefetch('k', () => (n++, first.promise));
  const view = cachedRequest('k', () => (n++, Promise.resolve('otra')));
  assert.equal(n, 1);
  first.resolve('dato');
  assert.equal(await view, 'dato');
  assert.equal(peekCached('k'), 'dato');
  assert.equal(await cachedRequest('k', () => Promise.resolve('nuevo')), 'nuevo');
});

test('adelanto terminado, fallido, invalidado o tardío: la vista pide lo suyo', async () => {
  clearViewCache();
  prefetch('k', () => Promise.resolve(1));
  await tick();
  assert.equal(await cachedRequest('k', () => Promise.resolve(2)), 2);

  prefetch('e', () => Promise.reject(new Error('x')));
  await tick();
  assert.equal(await cachedRequest('e', () => Promise.resolve(3)), 3);

  prefetch('d', () => new Promise(() => {}));
  dropCached('d');
  assert.equal(await cachedRequest('d', () => Promise.resolve(4)), 4);

  let n = 0;
  cachedRequest('t', () => Promise.resolve(5));
  prefetch('t', () => (n++, Promise.resolve(6))); // la vista ya la pidió
  assert.equal(n, 0);
});

test('adelanto: versiones y límite solo del juego por defecto', async () => {
  const asked = [];
  const versions = {
    listVersions: async (g) => asked.push(`list:${g}`),
    getVersionsLimit: async (g) => asked.push(`limit:${g}`),
  };
  const deps = {
    loadVersions: async () => versions,
    loadLaunchers: async () => ({ fetchDeckPlugin: async () => asked.push('deck') }),
    getScheduler: async () => asked.push('scheduler'),
    getNotifications: async () => asked.push('notifications'),
  };
  const list = aheadRequests({ a: {}, b: {} }, deps);
  assert.deepEqual(
    list.map(([key]) => key),
    ['versions:a', 'limit:a', 'scheduler', 'notifications', 'deckPlugin'],
  );
  await Promise.all(list.map(([, request]) => request()));
  assert.deepEqual(asked.sort(), ['deck', 'limit:a', 'list:a', 'notifications', 'scheduler']);
  assert.equal(aheadRequests({}, deps).length, 3);
});

test('API key: si falla la carga solo queda el error; si falla una acción se conserva lo cargado', () => {
  const error = new Error('x');
  assert.equal(reduce(initialState, { type: 'failed', error }).loaded, false);
  const loaded = reduce(initialState, { type: 'loaded', exists: false });
  assert.equal(reduce(loaded, { type: 'failed', error }).loaded, true);
});

test('arranque: una lectura colgada se da por perdida a los 20 s', async () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  const hung = track(bounded(new Promise(() => {})));
  mock.timers.tick(BOOT_TIMEOUT_MS - 1);
  await tick();
  assert.equal(hung.done, false);
  mock.timers.tick(1);
  await tick();
  assert.equal(hung.error.code, 'err.transport.timeout');
  assert.equal(BOOT_TIMEOUT_MS, 20000);
  mock.timers.reset();

  const clear = mock.method(globalThis, 'clearTimeout');
  assert.equal(await bounded(Promise.resolve('ok')), 'ok');
  await assert.rejects(bounded(Promise.reject(new Error('propio'))), /propio/);
  assert.equal(clear.mock.callCount(), 2);
  clear.mock.restore();
});
