// Papelera de Ajustes › General: tabla con una fila por elemento (columnas por kind, rango de versiones, cuenta atrás con aviso,
// data-label para la vista de tarjetas en móvil y botón Restaurar). Usa esbuild; si no está disponible el test se salta.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, SRC } from '../../../../../test/helpers/bundle.mjs';

// Button de pega: registra sus props para poder pulsarlo sin DOM.
const stubButton = {
  name: 'stub-button',
  setup(b) {
    b.onResolve({ filter: /Button\/Button\.jsx$/ }, () => ({ path: 'btn', namespace: 'stub' }));
    b.onLoad({ filter: /.*/, namespace: 'stub' }, () => ({
      loader: 'jsx',
      resolveDir: SRC,
      contents: `import React from 'react';
      export default function Button({ children, ...p }) { (globalThis.__btns ??= []).push(p); return <button disabled={p.disabled}>{children}</button>; }`,
    }));
  },
};

const { mod, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import TrashTable, { daysLeft } from '#src/modules/library/components/TrashTable/TrashTable.jsx';
  export { React, renderToStaticMarkup, i18n, TrashTable, daysLeft };`,
  { navigator: true, tag: 'ckpt-trash', plugins: [stubButton] },
);

const NOW = Date.parse('2026-11-30T12:00:00');
const item = (o) => ({ index: 0, kind: 'game', game: 'Juego A', source: '', size: 2048, versions: 1, oldest: '-', newest: '-', ...o });
const entry = (items, o = {}) => ({
  entry: '2026-11-29_100000',
  created: '2026-11-29T10:00:00',
  expires: '2026-12-29T10:00:00',
  items,
  ...o,
});

// Devuelve el HTML y recoge los clics que llegan a onRestore.
function render(trash, { busy = false, lang = 'es' } = {}) {
  mod.i18n.setLocale(lang);
  const calls = [];
  const el = mod.React.createElement(mod.TrashTable, { trash, busy, locale: lang, now: NOW, onRestore: (e, i) => calls.push([e, i]) });
  return { html: mod.renderToStaticMarkup(el), calls, el };
}
const cells = (html) => [...html.matchAll(/<td data-label="([^"]*)"[^>]*>(.*?)<\/td>/g)].map((m) => [m[1], m[2]]);

test('columnas por kind: version, origin y game (y kind desconocido como game)', { skip }, () => {
  const { html } = render([
    entry([
      item({ index: 0, kind: 'version', source: '2026-03-04_153000' }),
      item({ index: 1, kind: 'origin', source: 'Mi PC' }),
      item({ index: 2, kind: 'game' }),
      item({ index: 3, kind: 'raro' }),
    ]),
  ]);
  assert.equal((html.match(/<tr/g) || []).length, 5, 'cabecera + 4 filas');
  assert.ok(html.includes('Versión guardada') && html.includes('Dispositivo desconocido'));
  assert.equal((html.match(/Juego fuera de la configuración/g) || []).length, 2);
  assert.ok(!html.includes('Mi PC') && !html.includes('2026-03-04_153000'), 'sin columna de detalle');
});

test('versiones: solo el número si es 1; con rango si es >1', { skip }, () => {
  const un = cells(render([entry([item({ versions: 1, oldest: '2026-11-02 10:00:00', newest: '2026-11-02 10:00:00' })])]).html);
  assert.equal(un.find(([l]) => l === 'Versiones')[1], '1');
  const tres = cells(render([entry([item({ versions: 3, oldest: '2026-11-02 10:00:00', newest: '2026-11-28 09:00:00' })])]).html);
  assert.equal(tres.find(([l]) => l === 'Versiones')[1], '3 · 02/11–28/11');
  const sinRango = cells(render([entry([item({ versions: 3, oldest: '-', newest: '-' })])]).html);
  assert.equal(sinRango.find(([l]) => l === 'Versiones')[1], '3');
});

test('tamaño y se borra con formato; tamaño alineado a la derecha', { skip }, () => {
  const { html } = render([entry([item({ size: 2048 })])]);
  assert.match(html, /<td data-label="Tamaño" class="TrashTable__size">2 KB<\/td>/);
  assert.ok(!html.includes('29/11/2026 10:00'), 'sin columna Movido');
  assert.ok(html.includes('29/12/2026 10:00'), 'se borra');
});

test('cuenta atrás: días, singular, hoy y aviso con 7 días o menos', { skip }, () => {
  assert.equal(mod.daysLeft('2026-12-29T10:00:00', NOW), 29);
  const f = (iso, lang) => render([entry([item()], { expires: iso })], { lang }).html;
  assert.ok(f('2026-12-29T10:00:00').includes('en 29 días'));
  assert.ok(!f('2026-12-29T10:00:00').includes('TrashTable__left--warn'));
  assert.ok(f('2026-12-04T10:00:00').includes('en 4 días') && f('2026-12-04T10:00:00').includes('TrashTable__left--warn'));
  assert.ok(f('2026-12-07T12:00:00').includes('TrashTable__left--warn'), '7 días justos avisa');
  assert.ok(!f('2026-12-08T12:00:00').includes('TrashTable__left--warn'), '8 días no');
  assert.ok(f('2026-12-01T10:00:00').includes('en 1 día') && !f('2026-12-01T10:00:00').includes('en 1 días'));
  assert.ok(f('2026-11-30T18:00:00').includes('hoy') && f('2026-11-30T18:00:00').includes('--warn'));
  assert.ok(f('2026-11-29T10:00:00').includes('hoy'), 'ya vencida: hoy');
  assert.ok(f('2026-12-04T10:00:00', 'en').includes('in 4 days'));
});

test('data-label en cada td y cabecera accesible con las columnas', { skip }, () => {
  const { html } = render([entry([item()])]);
  assert.deepEqual(
    cells(html).map(([l]) => l),
    ['Juego', 'Tipo', 'Versiones', 'Tamaño', 'Se borra'],
  );
  assert.ok(html.includes('<thead class="TrashTable__head">'));
  for (const c of ['Juego', 'Tipo', 'Versiones', 'Tamaño', 'Se borra']) assert.ok(html.includes(`>${c}</th>`), c);
  assert.ok(html.includes('class="TrashTable__game"') && html.includes('<strong>Juego A</strong>'));
});

test('nombres del disco se escapan', { skip }, () => {
  const { html } = render([entry([item({ game: '<img src=x>', kind: 'origin', source: '<script>' })])]);
  assert.ok(!html.includes('<img') && !html.includes('<script'));
  assert.ok(html.includes('&lt;img src=x&gt;'));
});

test('Restaurar llama a onRestore(entry, index) y respeta busy', { skip }, () => {
  const trash = [entry([item({ index: 0 }), item({ index: 5, game: 'B' })]), entry([item({ index: 1 })], { entry: 'otra' })];
  globalThis.__btns = [];
  const { html, calls } = render(trash);
  assert.equal((html.match(/>Restaurar<\/button>/g) || []).length, 3);
  assert.ok(!html.includes('disabled=""'));
  globalThis.__btns.forEach((b) => b.onClick());
  assert.deepEqual(calls, [
    ['2026-11-29_100000', 0],
    ['2026-11-29_100000', 5],
    ['otra', 1],
  ]);
  assert.ok(render(trash, { busy: true }).html.includes('disabled=""'));
});

test('fecha sin segundos ni coma y celdas sin salto en escritorio', { skip }, () => {
  const { html } = render([entry([item()], { expires: '2026-11-28T21:14:00' })]);
  assert.ok(html.includes('28/11/2026 21:14<') && !html.includes('21:14:00') && !html.includes('2026, '));
  assert.match(html, /data-label="Versiones" class="TrashTable__nowrap"/);
  assert.ok(!html.includes('data-label="Detalle"') && !html.includes('data-label="Movido"'));
  assert.ok(render([entry([item()], { expires: '2026-03-04T15:30:00' })], { lang: 'en' }).html.includes('03/04/2026 03:30 PM'));
});
