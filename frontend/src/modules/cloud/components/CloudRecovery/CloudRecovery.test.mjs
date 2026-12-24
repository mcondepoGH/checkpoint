// Tarjeta y ventana «Recuperar de la nube»: render a HTML sin DOM, manejadores y cliente de la API.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from '../../../../../test/helpers/bundle.mjs';
import { findAll } from '../../../../../test/helpers/tree.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import CloudRecovery, { RecoveryCard, RecoveryWindow } from '#src/modules/cloud/components/CloudRecovery/CloudRecovery.jsx';
  import { getRecovery, postRecovery } from '#src/modules/cloud/api/cloud.js';
  export { React, renderToStaticMarkup, i18n, CloudRecovery, RecoveryCard, RecoveryWindow, getRecovery, postRecovery };`,
  { navigator: true, tag: 'ckpt-cloud-recovery' },
);
const render = (type, props, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(type, props));
};
// Llama al componente como función dentro de un render, para alcanzar sus manejadores.
const treeOf = (type, props) => {
  let tree;
  const Probe = () => {
    tree = type(props);
    return null;
  };
  render(Probe, {});
  return tree;
};
const IDLE = { state: 'idle', done: 0, total: 0, damaged: 0, error: null };
const card = (recovery = {}, props = {}, lang = 'es') =>
  render(m.RecoveryCard, { recovery: { ...IDLE, ...recovery }, blocked: false, onStart() {}, ...props }, lang);
const HUBS = [
  { id: 'a', current: true, last_upload: null },
  { id: 'b', current: false, last_upload: '2026-01-02T10:00:00Z' },
];
const PLAN = { hub: 'a', hubs: [HUBS[0]], count: 38, size: 840 * 1024 * 1024, unmatched: [] };
const ROWS = [
  { id: 'hades', name: 'Hades', proposal: 'h', count: 14, size: 10, targets: {} },
  { id: 'celeste', name: '<b>Celeste</b>', proposal: null, count: 1, size: 10, targets: {} },
];
const GAMES = [{ value: 'h', label: 'Hades' }];
const flow = (over) => ({ plan: PLAN, games: GAMES, choice: {}, pending: null, error: null, ...over });
const win = (over = {}, props = {}, lang = 'es') =>
  render(m.RecoveryWindow, { ...flow(over), blocked: false, onHub() {}, onPick() {}, onClose() {}, onRecover() {}, ...props }, lang);
const button = (h, text) => new RegExp(`<button[^>]*>${text}</button>`).exec(h)?.[0];
const off = (tag) => tag.includes('aria-disabled="true"') && !/ disabled=/.test(tag);

test('tarjeta en reposo: textos en es y en, y botón activo', { skip }, () => {
  const h = card();
  assert.ok(h.includes('Recuperar de la nube'));
  assert.ok(h.includes('Descarga las copias que no están en este hub. No borra ni sustituye ninguna.'));
  assert.ok(!off(button(h, 'Recuperar de la nube')));
  const e = card({}, {}, 'en');
  assert.ok(e.includes('Downloads the copies missing from this hub. Nothing is deleted or replaced.'));
  assert.ok(button(e, 'Recover from the cloud'));
});

test('ocupada o recuperando: botón bloqueado sin perder el foco, y progreso', { skip }, () => {
  assert.ok(off(button(card({}, { blocked: true }), 'Recuperar de la nube')));
  const h = card({ state: 'running', done: 3, total: 8 });
  assert.ok(off(button(h, 'Recuperar de la nube')));
  assert.ok(h.includes('Recuperando 3 de 8 copias…'));
  assert.ok(card({ state: 'running', done: 0, total: 1 }).includes('Recuperando 0 de 1 copia…'));
  assert.ok(h.includes('role="status"'));
});

test('resultado: recuperadas, ninguna, sin espacio y solo dañadas', { skip }, () => {
  assert.ok(card({ state: 'done', done: 5, total: 5 }).includes('5 copias recuperadas. Las tienes en «Versiones».'));
  assert.ok(card({ state: 'done', done: 1, total: 1 }).includes('1 copia recuperada. La tienes en «Versiones».'));
  assert.ok(card({ state: 'done' }).includes('No falta ninguna copia en este hub.'));
  const full = card({ state: 'error', done: 2, total: 5, error: { code: 'err.cloud.recover_no_space', params: {} } });
  assert.ok(full.includes('No hay espacio en el hub para recuperar las copias.') && full.includes('2 copias recuperadas.'));
  const damaged = card({ state: 'error', damaged: 1, total: 1, error: { code: 'err.cloud.recover_damaged', params: {} } });
  assert.equal(damaged.split('Una copia de la nube está dañada y no se ha recuperado.').length, 2, 'una sola vez');
  assert.ok(!damaged.includes('recuperadas') && !damaged.includes('No falta'));
  const both = card({ state: 'error', damaged: 1, total: 3, error: { code: 'err.cloud.recover_no_space', params: {} } });
  assert.ok(both.includes('No hay espacio') && both.includes('está dañada'));
});

test('avisos de la tarjeta: nada que falte, error al pedir el plan o al lanzar', { skip }, () => {
  assert.ok(card({}, { nothing: true }).includes('No falta ninguna copia en este hub.'));
  const h = card({}, { error: { code: 'err.cloud.recover_busy' } });
  assert.ok(h.includes('role="alert"') && h.includes('Ya se están recuperando copias.'));
});

test('ventana con un solo hub: resumen, sin selector ni filas', { skip }, () => {
  const h = win();
  assert.ok(h.includes('role="dialog"') && h.includes('Recuperar de la nube'));
  assert.ok(h.includes('Se descargarán 38 copias que no están en este hub (840 MB).'));
  assert.ok(!h.includes('<select') && !h.includes('sin asociar'));
  assert.ok(button(h, 'Cancelar') && !off(button(h, 'Recuperar')));
  assert.ok(win({ plan: { ...PLAN, count: 1 } }).includes('Se descargará 1 copia que no está'));
});

test('ventana con varios hubs: selector con este hub y la fecha del otro', { skip }, () => {
  const h = win({ plan: { ...PLAN, hubs: HUBS } });
  assert.ok(h.includes('Copias del hub') && h.includes('>Este hub</option>'));
  assert.match(h, /<option value="b">b · [^<]+2026, \d{1,2}:\d{2}<\/option>/);
  assert.match(h, /<option value="a" selected="">/);
});

test('pidiendo otro hub: el selector muestra el pedido y sigue activo; «Recuperar», bloqueado', { skip }, () => {
  const h = win({ plan: { ...PLAN, hubs: HUBS }, pending: 'b' });
  assert.match(h, /<option value="b" selected="">/);
  assert.ok(off(button(h, 'Recuperar')));
  const select = /<select[^>]*>/.exec(h)[0];
  assert.ok(!select.includes('aria-disabled') && select.includes('aria-busy="true"'));
  assert.ok(off(/<select[^>]*>/.exec(win({ plan: { ...PLAN, hubs: HUBS }, pending: 'b' }, { blocked: true }))[0]));
  const picked = [];
  const props = { ...flow({ plan: { ...PLAN, hubs: HUBS }, pending: 'b' }), blocked: false, onHub: (id) => picked.push(id) };
  findAll(treeOf(m.RecoveryWindow, props), (n) => n.props?.options)[0].props.onChange({ target: { value: 'a' } });
  assert.deepEqual(picked, ['a']);
});

test('filas sin asociar: nombres como texto, juegos del hub, propuesta elegida y total', { skip }, () => {
  const h = win({ plan: { ...PLAN, count: 0, size: 0, unmatched: ROWS }, choice: { hades: 'h', celeste: '' } });
  assert.ok(h.includes('Hay 2 juegos de la nube sin asociar'));
  assert.ok(h.includes('Hades (14 copias)') && h.includes('&lt;b&gt;Celeste&lt;/b&gt; (1 copia)'));
  assert.equal(h.split('>No recuperar</option>').length, 3);
  assert.match(h, /<option value="h" selected="">/);
  assert.ok(h.includes('Se descargarán 14 copias'));
  const none = win({ plan: { ...PLAN, count: 0, size: 0, unmatched: ROWS } });
  assert.ok(off(button(none, 'Recuperar')), 'total 0');
});

test('ventana: error al pedir otro hub, y hub sin nada que falte', { skip }, () => {
  assert.ok(win({ error: { code: 'err.cloud.body_invalid' } }).includes('Los datos enviados no son válidos.'));
  const h = win({ plan: { ...PLAN, hubs: HUBS, count: 0, size: 0 } });
  assert.ok(h.includes('No falta ninguna copia en este hub.') && h.includes('<select'));
  assert.ok(off(button(h, 'Recuperar')));
});

// Contenedor: flujo y store falsos.
const run = (snap, props = {}) => {
  const calls = [];
  const fake = {
    subscribe: () => () => {},
    get: () => ({ open: false, plan: null, games: [], choice: {}, pending: null, error: null, nothing: false, ...snap }),
    start: () => calls.push('start'),
    close: () => calls.push('close'),
    dismiss: () => calls.push('dismiss'),
    pick: () => {},
    pickHub: () => {},
  };
  const store = { recover: (body) => calls.push(['recover', body]) };
  const effects = [];
  const real = m.React.useEffect;
  m.React.useEffect = (fn) => effects.push(fn);
  let tree;
  try {
    tree = treeOf(m.CloudRecovery, { state: {}, busy: '', active: true, store, flow: fake, ...props });
  } finally {
    m.React.useEffect = real;
  }
  return { calls, tree, effects };
};
const propsOf = (tree, type) => findAll(tree, (n) => n.type === type)[0]?.props;

test('al pulsar pide el plan; al recuperar cierra la ventana y lanza lo elegido', { skip }, () => {
  const { calls, tree } = run({ open: true, plan: { ...PLAN, unmatched: ROWS }, choice: { hades: 'h', celeste: '' } });
  propsOf(tree, m.RecoveryCard).onStart();
  propsOf(tree, m.RecoveryWindow).onRecover();
  assert.deepEqual(calls, ['start', 'close', ['recover', { hub: 'a', games: { hades: 'h' } }]]);
  assert.equal(propsOf(run({}).tree, m.RecoveryWindow), undefined);
});

test('pedir el plan, la pestaña ocupada bloquean el botón', { skip }, () => {
  const blocked = (snap, props) => propsOf(run(snap, props).tree, m.RecoveryCard).blocked;
  assert.equal(blocked({}), false);
  assert.equal(blocked({ pending: '' }), true);
  assert.equal(blocked({}, { busy: 'toggle' }), true);
});

test('el error de lanzar se ve en la tarjeta; el del plan con la ventana abierta, solo en ella', { skip }, () => {
  const e = { code: 'x' };
  assert.equal(propsOf(run({}, { error: e }).tree, m.RecoveryCard).error, e);
  assert.equal(propsOf(run({ error: e }).tree, m.RecoveryCard).error, e);
  assert.equal(propsOf(run({ error: e, open: true, plan: PLAN }).tree, m.RecoveryCard).error, undefined);
});

test('pestaña inactiva: cierra la ventana y descarta la petición', { skip }, () => {
  for (const [active, expected] of [
    [true, []],
    [false, ['close']],
  ]) {
    const { calls, effects } = run({}, { active });
    effects.forEach((f) => f());
    assert.deepEqual(calls, expected);
  }
});

test('cliente: GET del plan (con y sin hub) y POST', { skip }, async () => {
  const calls = [];
  globalThis.fetch = async (url, opts) => (calls.push([url, opts?.method ?? 'GET', opts?.body]), { ok: true, json: async () => ({}) });
  await m.getRecovery();
  await m.getRecovery('a b');
  await m.postRecovery({ hub: 'a', games: {} });
  assert.deepEqual(
    calls.map(([url, method, body]) => [url, method, body ?? undefined]),
    [
      ['/api/cloud/recovery', 'GET', undefined],
      ['/api/cloud/recovery?hub=a%20b', 'GET', undefined],
      ['/api/cloud/recovery', 'POST', JSON.stringify({ hub: 'a', games: {} })],
    ],
  );
});

test('lanzando: sin el resultado anterior y «Preparando» en la región ya montada', { skip }, () => {
  const old = { state: 'error', done: 2, total: 5, damaged: 1, error: { code: 'err.cloud.recover_no_space', params: {} } };
  const h = card(old, { preparing: true });
  assert.match(h, /<div role="status" aria-live="polite"><p>Preparando la recuperación…<\/p><\/div>/);
  for (const s of ['recuperadas', 'No hay espacio', 'dañada']) assert.ok(!h.includes(s), s);
  assert.ok(card(old, { preparing: true }, 'en').includes('Preparing the recovery…'));
  assert.ok(render(m.RecoveryCard, { blocked: false, onStart() {} }).includes('<div role="status" aria-live="polite"></div>'));
  const preparing = (busy) => propsOf(run({}, { busy }).tree, m.RecoveryCard).preparing;
  assert.deepEqual([preparing('recover'), preparing('toggle'), preparing('')], [true, false, false]);
});

test('al empezar otra acción de la pestaña descarta los avisos del flujo', { skip }, () => {
  for (const busy of ['', 'test', 'save', 'toggle', 'policy', 'retry']) {
    const { calls, effects } = run({}, { busy });
    effects.forEach((f) => f());
    assert.deepEqual(calls, busy ? ['dismiss'] : [], busy);
  }
});

test('terminada sin nada y plan sin nada: el aviso sale una sola vez', { skip }, () => {
  const h = card({ state: 'done' }, { nothing: true });
  assert.equal(h.split('No falta ninguna copia en este hub.').length, 2);
});

test('la ventana se bloquea con la pestaña ocupada y con una recuperación en marcha', { skip }, () => {
  const blocked = (props) => propsOf(run({ open: true, plan: PLAN }, props).tree, m.RecoveryWindow).blocked;
  assert.equal(blocked({}), false);
  assert.equal(blocked({ busy: 'toggle' }), true);
  assert.equal(blocked({ state: { recovery: { ...IDLE, state: 'running' } } }), true);
  assert.ok(off(button(win({}, { blocked: true }), 'Recuperar')));
});

test('tarjeta: una sola región de estado, vacía sin avisos y sin ocupar hueco', { skip }, () => {
  for (const h of [card(), card({ state: 'done', done: 2, total: 2 }, { nothing: true })]) {
    assert.equal(h.split('role="status"').length, 2);
  }
  assert.ok(card().includes('<div role="status" aria-live="polite"></div>'));
  const scss = readSrc('modules', 'cloud', 'components', 'CloudRecovery', '_cloud-recovery.scss');
  assert.match(scss, /> \[role='status'\]:empty \{\s*position: absolute;/);
});

test('buscando el primer plan: aviso en la tarjeta, sin el resultado anterior', { skip }, () => {
  const old = { state: 'error', done: 2, total: 5, damaged: 1, error: { code: 'err.cloud.recover_no_space', params: {} } };
  const h = card(old, { searching: true, blocked: true });
  assert.match(h, /<div role="status" aria-live="polite"><p>Buscando copias…<\/p><\/div>/);
  for (const s of ['recuperadas', 'No hay espacio', 'dañada']) assert.ok(!h.includes(s), s);
  assert.ok(card(old, { searching: true }, 'en').includes('Looking for copies…'));
  const searching = (snap) => propsOf(run(snap).tree, m.RecoveryCard).searching;
  assert.deepEqual([searching({}), searching({ pending: '' }), searching({ pending: 'b', open: true, plan: PLAN })], [false, true, false]);
});

test('cambiando de hub: «Buscando copias…» en lugar del resumen y las filas, con el desplegable', { skip }, () => {
  const h = win({ plan: { ...PLAN, hubs: HUBS, unmatched: ROWS }, pending: 'b', choice: { hades: 'h' } });
  assert.match(h, /<div role="status" aria-live="polite"><p>Buscando copias…<\/p><\/div>/);
  for (const s of ['Se descargarán', 'sin asociar', 'Hades (14', 'No recuperar']) assert.ok(!h.includes(s), s);
  assert.equal(h.split('<select').length, 2, 'solo el de hub');
});

test('desplegable de hub: 8 primeros caracteres en la etiqueta, id entero como valor', { skip }, () => {
  const id = '0123456789abcdef';
  const h = win({ plan: { ...PLAN, hubs: [HUBS[0], { ...HUBS[1], id }] } });
  assert.match(h, /<option value="0123456789abcdef">01234567 · [^<]+2026/);
  assert.match(win({ plan: { ...PLAN, hubs: [HUBS[0], { ...HUBS[1], id }] } }, {}, 'en'), />01234567 · [^<]+2026/);
});

test('tarjeta y ventana: entre títulos y párrafos solo manda el `gap`', { skip }, () => {
  const scss = readSrc('modules', 'cloud', 'components', 'CloudRecovery', '_cloud-recovery.scss');
  assert.match(scss, /\.cloud-recovery \{[^}]*h3,\s*p \{\s*margin: 0;/);
  assert.match(scss, /\.cloud-recovery-window \{[^}]*?\n {2}p \{\s*margin: 0;/);
});

test('aviso del límite de versiones: tras el resumen, según «Al borrar», solo con algo que descargar', { skip }, () => {
  const cloud = 'Si un juego supera el límite de versiones, después se retirarán las que sobren, también de la nube.';
  const local = 'Si un juego supera el límite de versiones, después se retirarán las que sobren.';
  const line = (s) => `</p></div><p class="muted">${s}</p>`; // fuera de la región de estado
  assert.ok(win({}, { onDelete: 'delete' }).includes(line(cloud)));
  assert.ok(win({}, { onDelete: 'keep' }).includes(line(local)));
  assert.ok(
    win({}, { onDelete: 'delete' }, 'en').includes(
      line('If a game exceeds the version limit, the extra ones will be removed later, from the cloud too.'),
    ),
  );
  assert.ok(
    win({}, { onDelete: 'keep' }, 'en').includes(line('If a game exceeds the version limit, the extra ones will be removed later.')),
  );
  for (const over of [{ pending: 'b' }, { plan: { ...PLAN, count: 0, size: 0 } }]) {
    assert.ok(!win(over, { onDelete: 'delete' }).includes('límite de versiones'));
  }
  const { tree } = run({ open: true, plan: PLAN }, { state: { on_delete: 'keep' } });
  assert.equal(propsOf(tree, m.RecoveryWindow).onDelete, 'keep');
});

test('desplegable de hub: fecha sin segundos y con el ancho que deja su rótulo', { skip }, () => {
  for (const lang of ['es', 'en']) {
    const h = win({ plan: { ...PLAN, hubs: HUBS } }, {}, lang);
    assert.doesNotMatch(/<option value="b">[^<]*/.exec(h)[0], /\d:\d\d:\d\d/);
  }
  assert.match(win({ plan: { ...PLAN, hubs: HUBS } }), /<label class="cloud-recovery-hub">Copias del hub/);
  const scss = readSrc('modules', 'cloud', 'components', 'CloudRecovery', '_cloud-recovery.scss');
  assert.match(scss, /label\.cloud-recovery-hub \{\s*grid-template-columns: auto minmax\(0, 1fr\);/);
  assert.match(scss, /label,\s*label\.cloud-recovery-hub \{\s*grid-template-columns: minmax\(0, 1fr\);/);
});
