// Pestaña Lanzadores de Ajustes: «Conexión SSH» va la primera, antes de la tarjeta de lanzadores.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from '../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import Launchers from '#src/app/settings/LaunchersTab.jsx';
  export { React, renderToStaticMarkup, i18n, Launchers };`,
  { navigator: true, tag: 'ckpt-launchers-tab' },
);
const R = (C, props = {}, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(m[C], props));
};

test('Lanzadores: «Conexión SSH» va el primero, antes del card de lanzadores; Biblioteca ya no lo usa', { skip }, () => {
  const h = R('Launchers', { games: [] });
  const ssh = h.indexOf('Conexión SSH');
  assert.ok(ssh >= 0 && ssh < h.indexOf('launchers-panel'), 'orden');
  assert.ok(!readSrc('app', 'settings', 'LibraryTab.jsx').includes('keyhelp'));
});
