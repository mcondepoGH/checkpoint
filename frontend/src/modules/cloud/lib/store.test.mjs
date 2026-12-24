// Estado de la pestaña sin React: carga, activación, respuestas tardías y petición en curso.
import test from 'node:test';
import assert from 'node:assert/strict';
import { clearViewCache } from '#src/shared/lib/viewCache.js';
import { createCloudStore, pollMs, uploadFailed, watchCloud } from './store.js';

const EMPTY = { enabled: false, endpoint: '', region: '', bucket: '', has_keys: false, configured: false };
const SAVED = { ...EMPTY, endpoint: 'https://s3.example.com', bucket: 'copias', has_keys: true, configured: true };
const ON = { ...SAVED, enabled: true };

const deferred = () => {
  let resolve, reject;
  const promise = new Promise((a, b) => ([resolve, reject] = [a, b]));
  return { promise, resolve, reject };
};
const make = (api) => {
  clearViewCache();
  return createCloudStore({ getCloud: async () => SAVED, ...api });
};

test('error de la primera carga: se guarda y el reintento lo limpia', async () => {
  let fail = true;
  const store = make({
    getCloud: async () => {
      if (fail) throw new Error('sin hub');
      return SAVED;
    },
  });
  await store.load();
  assert.equal(store.get().state, null);
  assert.equal(store.get().loadError.message, 'sin hub');
  fail = false;
  await store.load();
  assert.equal(store.get().loadError, null);
  assert.deepEqual(store.get().state, SAVED);
});

test('una carga en curso no se repite', async () => {
  const d = deferred();
  let calls = 0;
  const store = make({ getCloud: () => ((calls += 1), d.promise) });
  const both = [store.load(), store.load()];
  d.resolve(SAVED);
  await Promise.all(both);
  assert.equal(calls, 1);
});

test('fallo al activar: vuelve a leer el estado sin perder el error', async () => {
  let reads = 0;
  const store = make({
    getCloud: async () => ((reads += 1), reads === 1 ? SAVED : ON),
    putEnabled: async () => {
      throw { code: 'err.cloud.not_configured' };
    },
  });
  await store.load();
  await store.toggle(true);
  assert.equal(reads, 2);
  assert.deepEqual(store.get().state, ON);
  assert.equal(store.get().actionError.code, 'err.cloud.not_configured');
  assert.equal(store.get().busy, '');
});

test('activar: marca la petición en curso y una lectura anterior no pisa el cambio', async () => {
  const read = deferred();
  const write = deferred();
  let reads = 0;
  const store = make({
    getCloud: () => ((reads += 1), reads === 1 ? Promise.resolve(SAVED) : read.promise),
    putEnabled: () => write.promise,
  });
  await store.load();
  const late = store.load();
  const toggling = store.toggle(true);
  assert.equal(store.get().busy, 'toggle');
  write.resolve(ON);
  await toggling;
  read.resolve(SAVED);
  await late;
  assert.deepEqual(store.get().state, ON);
  assert.equal(store.get().busy, '');
});

test('onBusy y settingUp: sin configurar sigue a la vista tras guardar, hasta usar el interruptor', async () => {
  const store = make({ getCloud: async () => EMPTY, putEnabled: async () => ON });
  let seen = 0;
  store.subscribe(() => (seen += 1));
  await store.load();
  assert.equal(store.get().settingUp, true);
  store.setBusy('save');
  assert.equal(store.get().busy, 'save');
  store.saved(SAVED);
  store.setBusy('');
  assert.equal(store.get().settingUp, true);
  await store.toggle(true);
  assert.equal(store.get().settingUp, false);
  assert.ok(seen > 0);
});

const status = (state) => ({ state, count: 0, size: 0, last_upload: null, done: 0, total: 0, pending: 0, error: null });

test('reintentar: sin doble envío y su respuesta actualiza el estado', async () => {
  const d = deferred();
  let calls = 0;
  const store = make({ retryCloud: () => ((calls += 1), d.promise) });
  const first = store.retry();
  store.retry();
  assert.equal(store.get().busy, 'retry');
  d.resolve({ ...ON, status: status('uploading') });
  await first;
  assert.equal(calls, 1);
  assert.equal(store.get().state.status.state, 'uploading');
  assert.equal(store.get().busy, '');
});

test('sondeo: más seguido subiendo que en reposo; punto de aviso solo activada y con error', () => {
  const at = (s, on = ON) => ({ ...on, status: status(s) });
  assert.ok(pollMs(at('uploading')) < pollMs(at('idle')));
  for (const s of [null, at('error'), at('off', SAVED)]) assert.equal(pollMs(s), pollMs(at('idle')));
  assert.equal(uploadFailed(at('error')), true);
  for (const s of [null, at('idle'), at('uploading'), at('off', SAVED)]) assert.equal(uploadFailed(s), false);
});

test('sondeo: solo con la pestaña abierta y a la vista, y se para al soltarlo', () => {
  let reads = 0;
  const store = { load: () => (reads += 1) };
  const doc = { hidden: false, addEventListener() {}, removeEventListener() {} };
  const run = [];
  const timers = { setInterval: (fn, ms) => run.push({ fn, ms }), clearInterval: () => run.pop() };
  assert.equal(watchCloud(store, false, 1000, doc, timers), undefined);
  assert.equal(reads, 0);
  const stop = watchCloud(store, true, 1000, doc, timers);
  assert.equal(reads, 1);
  assert.equal(run[0].ms, 1000);
  doc.hidden = true;
  run[0].fn();
  assert.equal(reads, 1);
  stop();
  assert.equal(run.length, 0);
});

const failing = (states) => {
  let reads = 0;
  return make({
    getCloud: async () => states[Math.min(reads++, states.length - 1)],
    retryCloud: async () => {
      throw { code: 'err.cloud.unreachable' };
    },
  });
};

const at = (s, on = ON) => ({ ...on, status: status(s) });

test('reintento fallido: ni la relectura ni un sondeo sin prueba de arreglo borran el error', async () => {
  // La relectura ya llega «al día»: aun así no borra lo que acaba de fallar.
  const store = failing([at('error'), at('idle'), at('uploading'), at('error'), at('idle')]);
  await store.load();
  await store.retry();
  assert.equal(store.get().actionError.code, 'err.cloud.unreachable');
  for (let i = 0; i < 2; i += 1) {
    await store.load();
    assert.ok(store.get().actionError);
  }
  await store.load();
  assert.equal(store.get().actionError, null);
});

test('activación fallida: el error se va cuando el estado ya es el que se pidió', async () => {
  let reads = 0;
  const states = [at('idle'), at('idle'), at('uploading'), at('off', SAVED)];
  const store = make({
    getCloud: async () => states[reads++],
    putEnabled: async () => {
      throw { code: 'err.cloud.unreachable' };
    },
  });
  await store.load();
  await store.toggle(false);
  await store.load();
  assert.ok(store.get().actionError);
  await store.load();
  assert.equal(store.get().actionError, null);
});

test('la siguiente acción limpia los errores anteriores', async () => {
  const store = failing([at('error')]);
  await store.load();
  await store.retry();
  store.setPolicyError({ code: 'err.cloud.body_invalid' });
  store.setBusy('');
  assert.ok(store.get().actionError && store.get().policyError, 'terminar no borra nada');
  store.setBusy('test');
  assert.equal(store.get().actionError, null);
  assert.equal(store.get().policyError, null);
});

test('el error de «Al borrar» se limpia al guardar la conexión y al activar o desactivar', async () => {
  const store = make({ putEnabled: async () => ON });
  await store.load();
  store.setPolicyError({ code: 'err.cloud.body_invalid' });
  store.saved(SAVED);
  assert.equal(store.get().policyError, null);
  store.setPolicyError({ code: 'err.cloud.body_invalid' });
  await store.toggle(true);
  assert.equal(store.get().policyError, null);
});

test('el error de una acción se limpia al guardar otra conexión', async () => {
  const store = failing([{ ...ON, status: status('error') }]);
  await store.load();
  await store.retry();
  assert.ok(store.get().actionError);
  store.saved(SAVED);
  assert.equal(store.get().actionError, null);
});

test('sondeo fallido con el estado ya cargado: se conserva el estado y se avisa', async () => {
  let fail = false;
  const store = make({
    getCloud: async () => {
      if (fail) throw new Error('sin hub');
      return SAVED;
    },
  });
  await store.load();
  fail = true;
  await store.load();
  assert.deepEqual(store.get().state, SAVED);
  assert.equal(store.get().loadError.message, 'sin hub');
});

test('sondeo: también seguido mientras se recupera', () => {
  const at = (state) => ({ ...ON, status: status('idle'), recovery: { state } });
  assert.equal(pollMs(at('running')), pollMs({ ...ON, status: status('uploading') }));
  for (const s of ['idle', 'done', 'error']) assert.equal(pollMs(at(s)), pollMs({ ...ON, status: status('idle') }));
});

test('recuperar: ocupado mientras responde y guarda el estado', async () => {
  const d = deferred();
  const sent = [];
  const store = make({ postRecovery: (body) => (sent.push(body), d.promise) });
  await store.load();
  const done = store.recover({ hub: 'a', games: {} });
  assert.equal(store.get().busy, 'recover');
  store.recover({ hub: 'b', games: {} });
  d.resolve({ ...SAVED, recovery: { state: 'running' } });
  await done;
  assert.deepEqual(sent, [{ hub: 'a', games: {} }]);
  assert.equal(store.get().busy, '');
  assert.equal(store.get().state.recovery.state, 'running');
});

test('recuperar falla: error propio de la tarjeta, que limpia la siguiente acción o un sondeo en marcha', async () => {
  let state = SAVED;
  const store = make({
    getCloud: async () => state,
    postRecovery: async () => {
      throw { code: 'err.cloud.recover_busy' };
    },
  });
  await store.load();
  await store.recover({ hub: 'a', games: {} });
  assert.equal(store.get().recoverError.code, 'err.cloud.recover_busy');
  assert.equal(store.get().actionError, null);
  assert.equal(store.get().busy, '');
  await store.load();
  assert.ok(store.get().recoverError, 'un sondeo sin recuperación en marcha no lo borra');
  state = { ...SAVED, recovery: { state: 'running' } };
  await store.load();
  assert.equal(store.get().recoverError, null);
  await store.recover({ hub: 'a', games: {} });
  store.saved(SAVED);
  assert.equal(store.get().recoverError, null);
});

test('«Reintentando…» desde que se pulsa hasta la primera lectura posterior al reintento, sondeando a 3 s', async () => {
  const post = deferred();
  const stale = deferred();
  let calls = 0;
  let next = () => at('error');
  const store = make({ getCloud: async () => next(), retryCloud: () => ((calls += 1), post.promise) });
  await store.load();
  const first = store.retry();
  assert.equal(store.get().retrying, true);
  assert.equal(pollMs(store.get().state, store.get().retrying), pollMs(at('uploading')));
  next = () => stale.promise;
  const early = store.load(); // empezada antes de que responda el reintento: no cuenta
  stale.resolve(at('error'));
  await early;
  assert.equal(store.get().retrying, true);
  post.resolve(at('error'));
  await first;
  assert.deepEqual([store.get().busy, store.get().retrying], ['', true]);
  await store.retry(); // bloqueado mientras tanto
  assert.equal(calls, 1);
  next = () => at('error');
  await store.load();
  assert.equal(store.get().retrying, false);
  assert.equal(pollMs(store.get().state, store.get().retrying), pollMs(at('idle')));
});

test('«Reintentando…» también se quita si fallan el reintento o la lectura', async () => {
  const failed = failing([at('error')]);
  await failed.load();
  await failed.retry();
  assert.equal(failed.get().retrying, false);
  let fail = false;
  const store = make({
    getCloud: async () => {
      if (fail) throw new Error('sin hub');
      return at('error');
    },
    retryCloud: async () => at('error'),
  });
  await store.load();
  await store.retry();
  fail = true;
  await store.load();
  assert.equal(store.get().retrying, false);
});
