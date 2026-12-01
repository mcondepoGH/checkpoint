// «Versiones guardadas» en la pantalla de Ajustes: primer bloque de General, y Biblioteca/borrador sin tocar max_versions.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from '../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import General from '#src/app/settings/GeneralTab.jsx';
  export { React, renderToStaticMarkup, i18n, General };`,
  { navigator: true, tag: 'ckpt-general' },
);

const CFG = {
  max_versions: 5,
  devices: { 'pc-1a2b3c4d': { name: 'Mi PC', host: '10.0.0.1', user: 'u', os: 'linux', port: 22 } },
  games: {},
};
const LOADED = { version: 'v1', config: CFG };
const R = (el, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(el);
};

test('General: «Versiones guardadas» es el primer bloque, antes de la sincronización automática', { skip }, () => {
  const h = R(m.React.createElement(m.General, { loaded: LOADED, onApplied() {}, onReload() {}, updates: null, onUpdates() {} }));
  const v = h.indexOf('Versiones guardadas');
  assert.ok(v >= 0 && v < h.indexOf('Sincronización automática'), 'orden');
});

test('Biblioteca ya no edita las versiones guardadas ni usa maxVersions como campo', () => {
  const s = readSrc('app', 'settings', 'LibraryTab.jsx') + readSrc('modules', 'library', 'components', 'LibraryPanel', 'LibraryPanel.jsx');
  assert.ok(!s.includes('settings.versions') && !s.includes('MAX_VERSIONS_LIMIT') && !s.includes('VERSIONS_HINT'));
});

test('useConfigDraft conserva el borrador al guardar las versiones (keepDraft) y Settings lo activa', () => {
  assert.match(readSrc('shared', 'hooks', 'useConfigDraft.js'), /keepDraft\?\.current[\s\S]*withSavedVersions/);
  assert.match(readSrc('app', 'settings', 'SettingsPage.jsx'), /keepDraft\.current = true/);
});
