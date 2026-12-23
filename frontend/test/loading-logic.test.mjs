// Decisiones de carga, error y sesión como funciones puras (sin DOM).
import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { api, onSessionLost } from '#src/shared/lib/api.js';
import { after } from '#src/shared/lib/delay.js';
import { cachedRequest, clearViewCache, dropCached, peekCached } from '#src/shared/lib/viewCache.js';
import { createSession } from '#src/app/lib/session.js';
import { statusView } from '#src/modules/sync/lib/statusView.js';
import { forGame, versionsView } from '#src/modules/versions/lib/versionsView.js';
import { applyPoll } from '#src/modules/autosync/lib/poll.js';

const deferred = () => {
  let resolve;
  let reject;
  const promise = new Promise((ok, ko) => {
    resolve = ok;
    reject = ko;
  });
  return { promise, resolve, reject };
};

test('Sync: sin dato se espera o se enseña el fallo; con dato, un refresco fallido no molesta', () => {
  const e = new Error('x');
  assert.deepEqual(statusView(null, null), { loading: true, error: null });
  assert.deepEqual(statusView(null, e), { loading: false, error: e });
  assert.deepEqual(statusView({}, e), { loading: false, error: null });
});

test('Versiones: vacío solo con las dos respuestas buenas', () => {
  const limit = { count: 0 };
  assert.deepEqual(versionsView({ list: null, limit: null }), { empty: false, pending: true });
  assert.deepEqual(versionsView({ list: [], limit: null }), { empty: false, pending: true });
  assert.deepEqual(versionsView({ list: [], limit: null, error: true }), { empty: false, pending: false });
  assert.deepEqual(versionsView({ list: [], limit }), { empty: true, pending: false });
  assert.deepEqual(versionsView({ list: [], limit: { current: {} } }), { empty: false, pending: false });
});

test('Versiones: la respuesta de otro juego no se aplica', () => {
  const s = { game: 'b', list: null };
  assert.equal(forGame(s, 'a', { list: [1] }), s);
  assert.deepEqual(forGame(s, 'b', { list: [1] }), { game: 'b', list: [1] });
});

test('AutoSync: el primer dato rellena los campos; los siguientes solo refrescan', () => {
  const calls = [];
  const fill = (d) => calls.push(['fill', d]);
  const refresh = (d) => calls.push(['refresh', d]);
  applyPoll(false, 1, fill, refresh);
  applyPoll(true, 2, fill, refresh);
  assert.deepEqual(calls, [
    ['fill', 1],
    ['refresh', 2],
  ]);
});

test('Loading: el texto aparece pasado el retardo y se cancela al desmontar', () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  let n = 0;
  after(250, () => n++);
  const cancel = after(250, () => n++);
  cancel();
  mock.timers.tick(249);
  assert.equal(n, 0);
  mock.timers.tick(1);
  assert.equal(n, 1);
  mock.timers.reset();
});

test('401: solo el de sesión caducada avisa, y se puede dar de baja', async () => {
  const real = globalThis.fetch;
  let code;
  globalThis.fetch = async () => ({ ok: false, status: 401, json: async () => ({ detail: { code } }) });
  let n = 0;
  const off = onSessionLost(() => n++);
  try {
    for (code of ['err.main.bad_credentials', 'err.apikey.invalid']) await assert.rejects(api('/x'));
    assert.equal(n, 0);
    code = 'err.main.session_required';
    await assert.rejects(api('/x'), { status: 401 });
    assert.equal(n, 1);
    off();
    await assert.rejects(api('/x'));
    assert.equal(n, 1);
  } finally {
    globalThis.fetch = real;
  }
});

test('sesión: lo pedido antes de salir deja de valer', () => {
  const session = createSession();
  const before = session.live();
  assert.equal(before(), true);
  session.end();
  assert.equal(before(), false);
  assert.equal(session.live()(), true);
});

test('superada con otra en vuelo: recibe la de la posterior', async () => {
  clearViewCache();
  const a = deferred();
  const b = deferred();
  const old = cachedRequest('k', () => a.promise);
  dropCached('k');
  const next = cachedRequest('k', () => b.promise);
  a.resolve('viejo');
  b.resolve('nuevo');
  assert.equal(await old, 'nuevo');
  assert.equal(await next, 'nuevo');
});

test('superada y la posterior falla: se ve el fallo, también si la superada fallaba antes', async () => {
  for (const settle of ['resolve', 'reject']) {
    clearViewCache();
    const a = deferred();
    const b = deferred();
    const old = cachedRequest('k', () => a.promise);
    const next = cachedRequest('k', () => b.promise);
    a[settle](new Error('antiguo'));
    b.reject(new Error('posterior'));
    await assert.rejects(next, /posterior/);
    await assert.rejects(old, /posterior/);
  }
});

test('superada sin posterior: vuelve a pedir en vez de dar lo viejo', async () => {
  clearViewCache();
  const a = deferred();
  let n = 0;
  const old = cachedRequest('k', () => (++n === 1 ? a.promise : Promise.resolve('fresco')));
  dropCached('k');
  a.resolve('viejo');
  assert.equal(await old, 'fresco');
  assert.equal(peekCached('k'), 'fresco');
});

test('superada una acción: no se repite, se relee; y su fallo no se traga', async () => {
  clearViewCache();
  const a = deferred();
  let puts = 0;
  const put = cachedRequest(
    'k',
    () => {
      puts++;
      return a.promise;
    },
    async () => 'leído',
  );
  dropCached('k');
  a.resolve('respuesta vieja');
  assert.equal(await put, 'leído');
  assert.equal(puts, 1);

  const b = deferred();
  const failing = cachedRequest(
    'k',
    () => b.promise,
    async () => 'leído',
  );
  cachedRequest('k', async () => 'otro');
  b.reject(new Error('no guardado'));
  await assert.rejects(failing, /no guardado/);
});

test('cerrada la sesión, una superada no vuelve a pedir', async () => {
  clearViewCache();
  const a = deferred();
  let n = 0;
  const old = cachedRequest('k', () => (n++, a.promise));
  clearViewCache();
  a.resolve('de antes');
  await old;
  assert.equal(n, 1);
  assert.equal(peekCached('k'), null);
});
