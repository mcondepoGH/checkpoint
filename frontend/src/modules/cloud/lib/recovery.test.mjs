// «Recuperar de la nube» sin React: total elegido, petición del plan y respuestas que llegan tarde.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRecoveryFlow, proposed, requestOf, totalOf } from './recovery.js';

const row = (id, over = {}) => ({ id, name: id, proposal: null, count: 0, size: 0, targets: {}, ...over });
const PLAN = {
  hub: 'a',
  hubs: [{ id: 'a', current: true, last_upload: null }],
  count: 10,
  size: 100,
  unmatched: [
    row('hades', { proposal: 'hades2', count: 14, size: 140, targets: { celeste: { count: 3, size: 30 }, hollow: { count: 0, size: 0 } } }),
    row('celeste-old', { proposal: 'quitado', count: 9, size: 90 }),
  ],
};
const CONFIG = { config: { games: { hades2: { name: 'Hades' }, celeste: { name: 'Celeste' }, hollow: { name: 'Hollow' } } } };
const GAMES = Object.entries(CONFIG.config.games).map(([value, g]) => ({ value, label: g.name }));
const deferred = () => {
  let resolve, reject;
  const promise = new Promise((a, b) => ([resolve, reject] = [a, b]));
  return { promise, resolve, reject };
};
const flowOf = (getRecovery, getConfig = async () => CONFIG) => createRecoveryFlow({ getRecovery, getConfig });

test('total: los directos más cada fila elegida; targets manda si está, aunque sea 0', () => {
  assert.deepEqual(totalOf(PLAN, {}), { count: 10, size: 100 });
  assert.deepEqual(totalOf(PLAN, { hades: 'hades2', 'celeste-old': '' }), { count: 24, size: 240 });
  assert.deepEqual(totalOf(PLAN, { hades: 'celeste', 'celeste-old': 'hollow' }), { count: 22, size: 220 });
  assert.deepEqual(totalOf(PLAN, { hades: 'hollow' }), { count: 10, size: 100 });
});

test('propuesta elegida solo si ese juego está en este hub; la petición omite lo no asociado', () => {
  const choice = proposed(PLAN, GAMES);
  assert.deepEqual(choice, { hades: 'hades2', 'celeste-old': '' });
  assert.deepEqual(requestOf(PLAN, choice), { hub: 'a', games: { hades: 'hades2' } });
  assert.deepEqual(requestOf(PLAN, {}), { hub: 'a', games: {} });
});

test('pedir el plan: ocupado mientras llega, abre la ventana con los juegos y la propuesta', async () => {
  const d = deferred();
  let calls = 0;
  const flow = flowOf(() => ((calls += 1), d.promise));
  const done = flow.start();
  flow.start();
  assert.equal(calls, 1, 'con una petición en vuelo no se repite');
  assert.notEqual(flow.get().pending, null);
  d.resolve(PLAN);
  await done;
  const s = flow.get();
  assert.equal(s.open, true);
  assert.equal(s.pending, null);
  assert.deepEqual(s.games, GAMES);
  assert.equal(s.choice.hades, 'hades2');
});

test('sin copias (contenedor vacío o nada que falte): aviso y sin ventana', async () => {
  for (const plan of [
    { hub: null, hubs: [], count: 0, size: 0, unmatched: [] },
    { ...PLAN, count: 0, size: 0, unmatched: [] },
  ]) {
    const flow = flowOf(async () => plan);
    await flow.start();
    assert.equal(flow.get().nothing, true);
    assert.equal(flow.get().open, false);
  }
});

test('todo sin asociar: se abre la ventana aunque no haya nada directo', async () => {
  const flow = flowOf(async () => ({ ...PLAN, count: 0, size: 0 }));
  await flow.start();
  assert.equal(flow.get().open, true);
  assert.equal(flow.get().nothing, false);
});

test('error al pedir el plan: se guarda, sin ventana; el siguiente intento lo limpia', async () => {
  let fail = true;
  const flow = flowOf(async () => {
    if (fail) throw { code: 'err.cloud.unreachable' };
    return PLAN;
  });
  await flow.start();
  assert.equal(flow.get().error.code, 'err.cloud.unreachable');
  assert.equal(flow.get().open, false);
  assert.equal(flow.get().pending, null);
  fail = false;
  await flow.start();
  assert.equal(flow.get().error, null);
});

test('cambio de hub: la respuesta anterior que llega tarde no pisa la vigente', async () => {
  const answers = { b: deferred(), c: deferred() };
  const flow = flowOf(async (hub) => (hub ? answers[hub].promise : PLAN));
  await flow.start();
  const b = flow.pickHub('b');
  assert.equal(flow.get().pending, 'b');
  const c = flow.pickHub('c');
  answers.c.resolve({ ...PLAN, hub: 'c' });
  await c;
  answers.b.resolve({ ...PLAN, hub: 'b' });
  await b;
  assert.equal(flow.get().plan.hub, 'c');
  assert.equal(flow.get().pending, null);
});

test('error al pedir otro hub: se ve en la ventana y sigue el plan que había', async () => {
  const flow = flowOf(async (hub) => {
    if (hub) throw { code: 'err.cloud.unreachable' };
    return PLAN;
  });
  await flow.start();
  await flow.pickHub('b');
  assert.equal(flow.get().open, true);
  assert.equal(flow.get().plan.hub, 'a');
  assert.equal(flow.get().error.code, 'err.cloud.unreachable');
});

test('cerrar (o dejar la pestaña) descarta lo que venga después, aciertos y errores', async () => {
  for (const settle of [(d) => d.resolve(PLAN), (d) => d.reject({ code: 'x' })]) {
    const d = deferred();
    const flow = flowOf(() => d.promise);
    const done = flow.start();
    flow.close();
    settle(d);
    await done;
    assert.deepEqual([flow.get().open, flow.get().plan, flow.get().error, flow.get().pending], [false, null, null, null]);
  }
});

test('elegir un juego en una fila', async () => {
  const flow = flowOf(async () => PLAN);
  let seen = 0;
  flow.subscribe(() => (seen += 1));
  await flow.start();
  flow.pick('celeste-old', 'celeste');
  assert.equal(flow.get().choice['celeste-old'], 'celeste');
  assert.ok(seen > 0);
});

test('otra acción de la pestaña quita el error y «no falta nada», sin cerrar la ventana ni perder lo elegido', async () => {
  const flow = flowOf(async (hub) => {
    if (hub) throw { code: 'x' };
    return PLAN;
  });
  await flow.start();
  flow.pick('celeste-old', 'celeste');
  await flow.pickHub('b');
  flow.dismiss();
  const s = flow.get();
  assert.deepEqual([s.error, s.open, s.plan.hub, s.choice['celeste-old']], [null, true, 'a', 'celeste']);
  const empty = flowOf(async () => ({ ...PLAN, count: 0, size: 0, unmatched: [] }));
  await empty.start();
  empty.dismiss();
  assert.equal(empty.get().nothing, false);
});

test('nada que falte en el hub propuesto pero hay copias de otros: se abre la ventana para elegir hub', async () => {
  const hubs = [...PLAN.hubs, { id: 'b', current: false, last_upload: null }];
  const flow = flowOf(async () => ({ ...PLAN, hubs, count: 0, size: 0, unmatched: [] }));
  await flow.start();
  assert.deepEqual([flow.get().open, flow.get().nothing], [true, false]);
});

test('elegir B y luego C antes de que responda B deja C, llegue primero la que llegue; si falla C, vuelve el plan mostrado', async () => {
  const run = async (order, fail) => {
    const waiting = {};
    let first = true;
    const flow = flowOf((hub) => {
      if (first) return ((first = false), Promise.resolve({ ...PLAN, hub: 'a' }));
      return new Promise((resolve, reject) => (waiting[hub] = { resolve, reject }));
    });
    await flow.start();
    const asked = [flow.pickHub('b'), flow.pickHub('c')];
    for (const hub of order) {
      if (hub === 'c' && fail) waiting.c.reject({ code: 'x' });
      else waiting[hub].resolve({ ...PLAN, hub });
    }
    await Promise.all(asked);
    const { plan, pending, error } = flow.get();
    return [plan.hub, pending, error?.code];
  };
  for (const order of [
    ['b', 'c'],
    ['c', 'b'],
  ]) {
    assert.deepEqual(await run(order), ['c', null, undefined]);
    assert.deepEqual(await run(order, true), ['a', null, 'x']);
  }
});
