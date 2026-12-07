import test from 'node:test';
import assert from 'node:assert/strict';
import { readItem, readKey, storeOf, writeItem, writeKey } from '#src/shared/lib/storage.js';

const mem = () => {
  const m = new Map();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v), removeItem: (k) => m.delete(k) };
};
const boom = () => {
  throw new Error('x');
};

test('readKey/writeKey: guardan, leen y borran con valor vacío', () => {
  const win = { localStorage: mem() };
  assert.equal(readKey(win, 'k'), '');
  writeKey(win, 'k', 'v');
  assert.equal(readKey(win, 'k'), 'v');
  writeKey(win, 'k', '');
  assert.equal(readKey(win, 'k'), '');
});

test('nunca lanzan: acceso a localStorage, getItem o setItem que fallan, o sin almacén', () => {
  const noAccess = {
    get localStorage() {
      return boom();
    },
  };
  assert.equal(storeOf(noAccess), null);
  assert.equal(readKey(noAccess, 'k'), '');
  assert.doesNotThrow(() => writeKey(noAccess, 'k', 'v'));
  const bad = { getItem: boom, setItem: boom, removeItem: boom };
  assert.equal(readItem(bad, 'k'), '');
  assert.doesNotThrow(() => writeItem(bad, 'k', 'v'));
  assert.doesNotThrow(() => writeItem(bad, 'k', ''));
  assert.equal(readItem(null, 'k'), '');
  assert.doesNotThrow(() => writeItem(null, 'k', 'v'));
});
