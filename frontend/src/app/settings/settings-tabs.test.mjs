// Subpestañas de Configuración (General, Biblioteca, Copias en la nube, Lanzadores, Notificaciones): render a HTML (esbuild + react-dom/server, sin DOM).
// Cubre el contenedor (por defecto, paneles conservados, barra de guardar solo en Biblioteca, punto de aviso) y el contrato de ui/Tabs.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from '../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import Settings from '#src/app/settings/SettingsPage.jsx';
  import Launchers from '#src/app/settings/LaunchersTab.jsx';
  import Notifications from '#src/app/settings/NotificationsTab.jsx';
  import Tabs from '#src/shared/ui/Tabs/Tabs.jsx';
  import { cachedAction, clearViewCache } from '#src/shared/lib/viewCache.js';
  export { React, renderToStaticMarkup, i18n, Settings, Launchers, Notifications, Tabs, cachedAction, clearViewCache };`,
  { navigator: true, tag: 'ckpt-subtabs' },
);

const has = (h, s) => h.includes(s);
const CLEAN = {
  version: 'v1',
  config: {
    max_versions: 5,
    devices: { 'pc-1a2b3c4d': { name: 'Mi PC', host: '10.0.0.1', user: 'u', os: 'linux', port: 22 } },
    games: {},
  },
};
// max_versions fuera de rango: error local, el borrador cuenta como «con cambios» desde el primer render.
const DIRTY = { version: 'v1', config: { ...CLEAN.config, max_versions: 99999 } };
const S = (o = {}, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(
    m.React.createElement(m.Settings, {
      loaded: CLEAN,
      stale: false,
      configError: null,
      runtime: 'host',
      platform: 'linux',
      onApplied() {},
      onReload() {},
      onDirty() {},
      updates: null,
      onUpdates() {},
      ...o,
    }),
  );
};
// Panel (div role=tabpanel) cuya pestaña lleva ese texto: devuelve su etiqueta de apertura.
const panelTag = (h, label) => {
  const tabId = new RegExp(`id="([^"]+)"[^>]*>(?:<span class="uitab-full">)?${label}`).exec(h)?.[1];
  assert.ok(tabId, `pestaña ${label}`);
  return new RegExp(`<div[^>]*aria-labelledby="${tabId}"[^>]*>`).exec(h)?.[0];
};

test('Configuración: cinco subpestañas (las etiquetas largas y cortas, es y en), barra superior intacta', { skip }, () => {
  const h = S();
  assert.equal((h.match(/role="tab"/g) || []).length, 5);
  for (const t of [
    'Ajustes generales',
    'Biblioteca de juegos',
    'Copias en la nube',
    '>Nube<',
    'Lanzadores',
    'Notificaciones',
    '>Avisos<',
    '>General<',
    '>Biblioteca<',
  ])
    assert.ok(has(h, t), t);
  assert.ok(has(h, 'class="uitabs subnav"') && has(h, 'aria-label="Subpestañas de Configuración"'));
  const e = S({}, 'en');
  for (const t of ['General settings', 'Game library', '>Library<', 'Cloud backups', '>Cloud<', 'Launchers', 'Notifications', '>Alerts<'])
    assert.ok(has(e, t), t);
});

test('Por defecto abre General; con firstUse (sin dispositivos) abre Biblioteca', { skip }, () => {
  const h = S();
  assert.match(h, /aria-selected="true"[^>]*tabindex="0"[^>]*>(<span class="uitab-full">)?Ajustes generales/);
  assert.ok(!has(panelTag(h, 'Ajustes generales'), 'hidden') && has(panelTag(h, 'Biblioteca de juegos'), 'hidden=""'));
  const f = S({ firstUse: true });
  assert.match(f, /aria-selected="true"[^>]*tabindex="0"[^>]*>(<span class="uitab-full">)?Biblioteca de juegos/);
  assert.ok(!has(panelTag(f, 'Biblioteca de juegos'), 'hidden') && has(panelTag(f, 'Ajustes generales'), 'hidden=""'));
});

test(
  'Los paneles General y Biblioteca se conservan montados (ocultos, no desmontados); Lanzadores y Notificaciones no se montan hasta abrirlos',
  { skip },
  () => {
    const h = S();
    assert.ok(has(h, 'Sincronización automática') || has(h, 'autosync'), 'General montado');
    assert.ok(has(h, 'Dispositivos') && has(h, 'Mi PC'), 'Biblioteca montada aunque oculta (el borrador sobrevive)');
    assert.ok(!has(h, 'class="launcher"') && !has(h, 'launchers-panel'), 'Lanzadores sin montar (sin peticiones)');
    assert.ok(has(panelTag(h, 'Lanzadores'), 'hidden=""'));
    assert.ok(!has(h, 'cloud-status-title') && has(panelTag(h, 'Copias en la nube'), 'hidden=""'), 'Nube sin montar');
    assert.ok(
      !has(h, 'notifications-title') && has(panelTag(h, 'Notificaciones'), 'hidden=""'),
      'Notificaciones sin montar (sin peticiones)',
    );
  },
);

test('La barra de guardar solo está en Biblioteca (dentro de su panel); General y Lanzadores no la tienen', { skip }, () => {
  const h = S();
  assert.equal((h.match(/class="actionbar"/g) || []).length, 1);
  const open = h.indexOf(panelTag(h, 'Biblioteca de juegos'));
  const next = h.indexOf(panelTag(h, 'Lanzadores'));
  const bar = h.indexOf('class="actionbar"');
  assert.ok(open >= 0 && bar > open && (next < 0 || bar < next), 'la barra va dentro del panel de Biblioteca');
  const src = readSrc('app', 'settings', 'GeneralTab.jsx');
  assert.ok(!/actionbar|useConfigDraft/.test(src));
});

test('Punto de aviso accesible en Biblioteca solo con cambios sin guardar', { skip }, () => {
  assert.ok(!has(S(), 'uitab-dot'));
  const d = S({ loaded: DIRTY });
  assert.ok(has(d, 'class="uitab-dot" aria-hidden="true"') && has(d, '<span class="sr-only">Cambios sin guardar en Biblioteca</span>'));
  assert.equal((d.match(/uitab-dot/g) || []).length, 1);
  assert.ok(has(S({ loaded: DIRTY }, 'en'), 'Unsaved changes in Library'));
});

test('Punto de aviso en Copias en la nube: activada y con error', { skip }, async () => {
  const state = (s) => ({ enabled: true, configured: true, status: { state: s } });
  m.clearViewCache();
  await m.cachedAction('cloud', async () => state('idle'));
  assert.ok(!has(S(), 'uitab-dot'));
  await m.cachedAction('cloud', async () => state('error'));
  assert.ok(has(S(), '<span class="sr-only">Hay copias sin subir</span>'));
  assert.ok(has(S({}, 'en'), '<span class="sr-only">Some copies are not uploaded</span>'));
  m.clearViewCache();
});

test('Lanzadores: solo el contenido (sin plegado Mostrar/Ocultar) y el botón de GameCard ya no existe', { skip }, () => {
  m.i18n.setLocale('es');
  const h = m.renderToStaticMarkup(m.React.createElement(m.Launchers, { games: [], selected: '', onSelect() {} }));
  assert.ok(has(h, 'Lanzadores</h3>') && !has(h, 'Mostrar') && !has(h, 'Ocultar'));
  assert.ok(!has(h.slice(h.indexOf('launchers-panel')), 'aria-expanded'), 'el card de lanzadores no se pliega');
  assert.ok(has(h, 'deck-plugin'));
  assert.ok(!/onShowLaunchers|showLaunchers|launchers-section|launchersOpen/.test(readSrc('app', 'settings', 'SettingsPage.jsx')));
});

test('Notificaciones: la subpestaña monta el panel (sin datos aún no pinta nada) y se abre de forma perezosa', { skip }, () => {
  m.i18n.setLocale('es');
  assert.equal(m.renderToStaticMarkup(m.React.createElement(m.Notifications)), '');
  assert.match(readSrc('app', 'settings', 'SettingsPage.jsx'), /notifications: sub === 'notifications' \? <Notifications \/> : null/);
});

test('ui/Tabs keepMounted: todos los paneles, inactivos con hidden; null no se pinta; dot y short', { skip }, () => {
  m.i18n.setLocale('es');
  const tabs = [
    { id: 'a', label: 'Larga A', short: 'A', dot: 'Aviso' },
    { id: 'b', label: 'B' },
  ];
  const h = m.renderToStaticMarkup(
    m.React.createElement(m.Tabs, {
      tabs,
      value: 'b',
      onChange() {},
      label: 'L',
      keepMounted: true,
      variant: 'subnav',
      panels: { a: 'PANEL-A', b: 'PANEL-B' },
    }),
  );
  assert.equal((h.match(/role="tabpanel"/g) || []).length, 2);
  assert.match(h, /<div class="uitabs-panel" role="tabpanel"[^>]*hidden=""[^>]*>PANEL-A</);
  assert.ok(has(h, 'PANEL-B') && !/hidden=""[^>]*>PANEL-B/.test(h));
  assert.ok(has(h, '<span class="uitab-full">Larga A</span><span class="uitab-short">A</span>') && has(h, 'Aviso'));
  const n = m.renderToStaticMarkup(
    m.React.createElement(m.Tabs, { tabs, value: 'b', onChange() {}, label: 'L', keepMounted: true, panels: { a: null, b: 'X' } }),
  );
  assert.ok(!has(n, 'class="uitabs subnav"') && /hidden=""[^>]*><\/div>/.test(n));
});

test('Lanzadores enlaza al registro de General: callback desde Settings, id en el registro y scroll + foco al cambiar', () => {
  const settings = readSrc('app', 'settings', 'SettingsPage.jsx');
  assert.match(settings, /<Launchers[^>]*onShowLog=\{showLog\}/);
  assert.match(settings, /setSub\('general'\)[\s\S]*scrollIntoView[\s\S]*focus\(/);
  assert.match(
    readSrc('modules', 'autosync', 'components', 'AutoSyncLog', 'AutoSyncLog.jsx'),
    /<section id="autosync-log"[^>]*aria-labelledby="autosynclog-title"/,
  );
  assert.ok(
    !/autosync/.test(readSrc('modules', 'launchers', 'components', 'LauncherBlock', 'LauncherBlock.jsx')),
    'launchers no importa autosync',
  );
});

test('Configuración lee la nube al mostrarse (para el punto de aviso); oculta, no', { skip }, () => {
  const real = m.React.useEffect;
  const realFetch = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url) => (calls.push(url), { ok: true, json: async () => ({ enabled: false }) });
  let effects = [];
  m.React.useEffect = (fn, deps) => effects.push({ fn, deps });
  try {
    for (const visible of [false, true]) {
      effects = [];
      m.clearViewCache();
      S({ visible });
      effects.filter((e) => e.deps?.[1]?.load).forEach((e) => e.fn());
      assert.deepEqual(calls, visible ? ['/api/cloud'] : []);
    }
  } finally {
    m.React.useEffect = real;
    globalThis.fetch = realFetch;
  }
});
