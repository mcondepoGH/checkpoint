// Mover a la papelera lo quitado de la config tras guardar (fetch simulado).
import test from 'node:test';
import assert from 'node:assert/strict';
import { deviceCheckpoints, markTrash, pendingTrash, trashRemoved } from '#src/modules/library/lib/trashRemoved.js';

const items = [
  { id: 'game:g1', kind: 'game', game: 'g1', token: 't1' },
  { id: 'game:g2', kind: 'game', game: 'g2', token: 't2' },
  { id: 'origin:g1:pc', kind: 'origin', game: 'g1', source: 'pc', token: 't3' },
  { id: 'origin:g1:deck', kind: 'origin', game: 'g1', source: 'deck', token: 't4' },
];
const mock = (listRes, trashRes = { moved: [], skipped: [] }) => {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push([url, init?.method ?? 'GET', init?.body]);
    const body = url === '/api/orphans' ? listRes : trashRes;
    if (body instanceof Error) throw body;
    return { ok: true, status: 200, json: async () => body };
  };
  return calls;
};

test('lista vacía: no llama a nada', async () => {
  const calls = mock({ items });
  assert.deepEqual(await trashRemoved({ games: [], devices: [] }), { moved: [], skipped: [] });
  assert.deepEqual(calls, []);
});

test('elige solo los juegos y dispositivos marcados y manda id y token', async () => {
  const calls = mock({ items }, { moved: [{}, {}], skipped: [] });
  const r = await trashRemoved({ games: ['g1'], devices: ['pc'] });
  assert.deepEqual(r, { moved: [{}, {}], skipped: [] });
  assert.deepEqual(calls[1], [
    '/api/orphans/trash',
    'POST',
    JSON.stringify({
      items: [
        { id: 'game:g1', token: 't1' },
        { id: 'origin:g1:pc', token: 't3' },
      ],
    }),
  ]);
});

test('nada que coincida: no pide mover', async () => {
  const calls = mock({ items });
  await trashRemoved({ games: ['otro'], devices: [] });
  assert.equal(calls.length, 1);
});

test('un error no lanza: lo devuelve', async () => {
  const boom = new Error('red');
  mock(boom);
  const r = await trashRemoved({ games: ['g1'], devices: [] });
  assert.equal(r.error, boom);
  assert.deepEqual([r.moved, r.skipped], [[], []]);
});

test('deviceCheckpoints cuenta versiones con ese origen, sin repetir juegos', () => {
  const vs = [
    [{ sources: [{ source: 'pc' }, { source: 'hub' }] }, { sources: [{ source: 'deck' }] }, { sources: [{ source: 'pc' }] }],
    [{ sources: [{ source: 'pc' }] }],
  ];
  assert.equal(deviceCheckpoints(vs, 'pc'), 3);
  assert.equal(deviceCheckpoints(vs, 'nada'), 0);
});

test('markTrash usa las claves games y devices, sin repetir', () => {
  const e = { games: [], devices: [] };
  const a = markTrash(e, 'games', 'g1');
  assert.deepEqual(a, { games: ['g1'], devices: [] });
  assert.deepEqual(markTrash(a, 'games', 'g1'), a);
  assert.deepEqual(markTrash(a, 'devices', 'pc'), { games: ['g1'], devices: ['pc'] });
});

test('pendingTrash solo deja lo que ya no está en la config que se guarda', () => {
  const trash = { games: ['g1', 'g2'], devices: ['pc', 'deck'] };
  const config = { games: { g2: {} }, devices: { deck: {} } }; // g2 y deck se volvieron a añadir
  assert.deepEqual(pendingTrash(trash, config), { games: ['g1'], devices: ['pc'] });
  // el reintento tras un 409 recalcula con la misma config: mismo resultado
  assert.deepEqual(pendingTrash(trash, config), { games: ['g1'], devices: ['pc'] });
  assert.deepEqual(pendingTrash({ games: [], devices: [] }, config), { games: [], devices: [] });
  assert.deepEqual(pendingTrash(undefined, config), { games: [], devices: [] });
  assert.deepEqual(pendingTrash({ games: ['x'], devices: [] }, {}), { games: ['x'], devices: [] });
});
