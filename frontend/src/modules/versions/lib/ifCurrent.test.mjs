// Respuestas tardías de la lista de versiones: solo se pintan si su juego sigue siendo el elegido.
import test from 'node:test';
import assert from 'node:assert/strict';
import { ifCurrent } from './ifCurrent.js';

test('descarta la respuesta de A que llega tras elegir B', async () => {
  let current = 'A';
  let shown = null;
  const resolvers = {};
  const fetchList = (g) => new Promise((r) => (resolvers[g] = r));
  const load = (g) =>
    fetchList(g).then(
      ifCurrent(
        () => current,
        g,
        (v) => (shown = v),
      ),
    );
  const a = load('A');
  current = 'B';
  const b = load('B');
  resolvers.B(['b1']);
  await b;
  resolvers.A(['a1']);
  await a;
  assert.deepEqual(shown, ['b1']);
});

test('aplica la respuesta si el juego sigue siendo el mismo', () => {
  let shown = null;
  ifCurrent(
    () => 'A',
    'A',
    (v) => (shown = v),
  )([1]);
  assert.deepEqual(shown, [1]);
});
