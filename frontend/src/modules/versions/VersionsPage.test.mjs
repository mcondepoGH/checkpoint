// Pestaña Versiones: el selector de juego no se muestra sin juegos (el estado vacío ya lo explica) y sí con juegos.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import Versions from '#src/modules/versions/VersionsPage.jsx';
  import { deleteVersion } from '#src/modules/versions/api/versions.js';
  export { React, renderToStaticMarkup, i18n, Versions, deleteVersion };`,
  { navigator: true, tag: 'ckpt-versions-select' },
);
const render = (games) => {
  m.i18n.setLocale('es');
  return m.renderToStaticMarkup(m.React.createElement(m.Versions, { config: { games }, onGoSettings() {} }));
};

test('sin juegos no hay <select> y sí el estado vacío', { skip }, () => {
  const h = render({});
  assert.ok(!h.includes('<select'), 'selector vacío visible');
  assert.ok(h.includes('Ir a Configuración') || h.toLowerCase().includes('configuraci'));
});

test('con juegos hay <select> con sus opciones', { skip }, () => {
  const h = render({ a: { name: 'A' }, b: { name: 'B' } });
  assert.ok(h.includes('<select'));
  assert.equal((h.match(/<option/g) || []).length, 2);
});

test('el diálogo de borrar no está abierto al pintar la página', { skip }, () => {
  assert.ok(!render({ a: { name: 'A' } }).includes('role="dialog"'));
});

test('deleteVersion hace DELETE a /api/versions/<juego>/<versión>', { skip }, async () => {
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push([url, opts.method]);
    return { ok: true, json: async () => ({ ok: true, entry: 'e' }) };
  };
  assert.deepEqual(await m.deleteVersion('a b', '2026-01-01_090000'), { ok: true, entry: 'e' });
  assert.deepEqual(calls, [['/api/versions/a%20b/2026-01-01_090000', 'DELETE']]);
});
