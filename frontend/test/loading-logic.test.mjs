// Decisiones de carga, error y sesión como funciones puras (sin DOM).
import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { api, onSessionLost } from '#src/shared/lib/api.js';
import { after } from '#src/shared/lib/delay.js';
import { cachedAction, cachedRequest, clearViewCache, dropCached, peekCached, prefetch } from '#src/shared/lib/viewCache.js';
import { createSession } from '#src/app/lib/session.js';
import { statusView } from '#src/modules/sync/lib/statusView.js';
import { forGame, versionsView } from '#src/modules/versions/lib/versionsView.js';
import { applyLoad, applyPoll, isEdited } from '#src/modules/autosync/lib/poll.js';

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

test('acción: su respuesta se guarda y se devuelve aunque una lectura se cruce, y esa lectura no la pisa', async () => {
  for (const readFirst of [true, false]) {
    clearViewCache();
    await cachedRequest('k', async () => 'viejo');
    const read = deferred();
    const write = deferred();
    const before = readFirst ? cachedRequest('k', () => read.promise) : null;
    const put = cachedAction('k', () => write.promise);
    const during = before ?? cachedRequest('k', () => read.promise);
    write.resolve('guardado');
    assert.equal(await put, 'guardado');
    read.resolve('viejo');
    assert.equal(await during, 'guardado');
    assert.equal(peekCached('k'), 'guardado');
  }
});

test('acciones solapadas: la anterior no pisa a la posterior; un fallo se propaga sin tocar la caché', async () => {
  clearViewCache();
  const a = deferred();
  const b = deferred();
  const first = cachedAction('k', () => a.promise);
  const second = cachedAction('k', () => b.promise);
  b.resolve('dos');
  assert.equal(await second, 'dos');
  a.resolve('uno');
  assert.equal(await first, 'dos');
  assert.equal(peekCached('k'), 'dos');

  const read = deferred();
  const reading = cachedRequest('k', () => read.promise);
  await assert.rejects(
    cachedAction('k', () => Promise.reject(new Error('no guardado'))),
    /no guardado/,
  );
  assert.equal(peekCached('k'), 'dos');
  read.resolve('leído');
  assert.equal(await reading, 'leído');
});

test('acción: con la caché vaciada no se guarda; no recoge una petición adelantada', async () => {
  clearViewCache();
  const a = deferred();
  const put = cachedAction('k', () => a.promise);
  clearViewCache();
  a.resolve('de antes');
  assert.equal(await put, 'de antes');
  assert.equal(peekCached('k'), null);

  prefetch('k', () => new Promise(() => {}));
  let puts = 0;
  assert.equal(await cachedAction('k', async () => (puts++, 'guardado')), 'guardado');
  assert.equal(puts, 1);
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

test('AutoSync: la carga que llega tarde no pisa lo editado mientras volaba', async () => {
  const saved = { enabled: true, interval_hours: 12, run_on_start: false };
  const clean = { enabled: true, hours: '12', runOnStart: false, onConflict: 'skip', saved };
  assert.equal(isEdited(clean), false);
  assert.equal(isEdited({ ...clean, saved: null }), false);
  for (const edit of [null, { hours: '6' }, { enabled: false }, { runOnStart: true }, { onConflict: 'newest' }]) {
    let form = clean;
    const calls = [];
    const load = deferred();
    const done = applyLoad(
      load.promise,
      () => form,
      () => calls.push('fill'),
      () => calls.push('refresh'),
    );
    form = { ...form, ...edit };
    load.resolve(saved);
    await done;
    assert.deepEqual(calls, [edit ? 'refresh' : 'fill']);
  }
});
