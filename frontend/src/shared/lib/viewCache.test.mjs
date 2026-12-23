import test from 'node:test';
import assert from 'node:assert/strict';
import { cachedRequest, clearViewCache, dropCached, patchCached, peekCached } from './viewCache.js';

const deferred = () => {
  let resolve;
  const promise = new Promise((r) => (resolve = r));
  return { promise, resolve };
};

test('sin respuesta aún, el valor es null (no vacío)', () => {
  clearViewCache();
  assert.equal(peekCached('status'), null);
});

test('guarda la respuesta y la devuelve al que la pidió', async () => {
  clearViewCache();
  assert.deepEqual(await cachedRequest('status', async () => ({ a: 1 })), { a: 1 });
  assert.deepEqual(peekCached('status'), { a: 1 });
});

test('un fallo no guarda nada y conserva lo anterior', async () => {
  clearViewCache();
  await cachedRequest('k', async () => 'viejo');
  await assert.rejects(cachedRequest('k', async () => Promise.reject(new Error('x'))));
  assert.equal(peekCached('k'), 'viejo');
});

test('cerrar sesión la vacía entera y una respuesta en vuelo no la rellena', async () => {
  clearViewCache();
  await cachedRequest('a', async () => 1);
  const slow = deferred();
  const p = cachedRequest('b', () => slow.promise);
  clearViewCache();
  slow.resolve(2);
  await p;
  assert.equal(peekCached('a'), null);
  assert.equal(peekCached('b'), null);
});

test('una respuesta antigua y lenta no pisa a una posterior', async () => {
  clearViewCache();
  const slow = deferred();
  const old = cachedRequest('k', () => slow.promise);
  await cachedRequest('k', async () => 'nuevo');
  slow.resolve('viejo');
  assert.equal(await old, 'nuevo');
  assert.equal(peekCached('k'), 'nuevo');
});

test('dropCached quita el dato superado, también frente a una petición en vuelo', async () => {
  clearViewCache();
  await cachedRequest('k', async () => 'viejo');
  const slow = deferred();
  let n = 0;
  const p = cachedRequest('k', () => (++n === 1 ? slow.promise : Promise.reject(new Error('sin red'))));
  dropCached('k');
  assert.equal(peekCached('k'), null);
  slow.resolve('viejo');
  await assert.rejects(p);
  assert.equal(peekCached('k'), null);
});

test('patchCached solo cambia lo que ya estaba', async () => {
  clearViewCache();
  patchCached('k', () => 'inventado');
  assert.equal(peekCached('k'), null);
  await cachedRequest('k', async () => ({ a: 1 }));
  patchCached('k', (v) => ({ ...v, b: 2 }));
  assert.deepEqual(peekCached('k'), { a: 1, b: 2 });
});
