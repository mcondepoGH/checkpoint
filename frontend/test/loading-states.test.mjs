// Estados vacíos solo tras responder el servidor, datos conocidos al volver a una vista e indicador de carga diferido.
// Sin DOM: los efectos no se ejecutan, así que el primer pintado es el de «aún sin respuesta» o el de la caché.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from './helpers/bundle.mjs';
import { es } from './helpers/locales.mjs';
import { onApiKeyChange, run } from '#src/shared/lib/apikey.js';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import Sync from '#src/modules/sync/SyncPage.jsx';
  import Versions from '#src/modules/versions/VersionsPage.jsx';
  import DeckPlugin from '#src/modules/launchers/components/DeckPlugin/DeckPlugin.jsx';
  import NotificationsPanel from '#src/modules/notifications/components/NotificationsPanel/NotificationsPanel.jsx';
  import Loading from '#src/shared/ui/Loading/Loading.jsx';
  import AutoSync from '#src/modules/autosync/components/AutoSync/AutoSync.jsx';
  import LauncherBlock from '#src/modules/launchers/components/LauncherBlock/LauncherBlock.jsx';
  import { cachedRequest, clearViewCache } from '#src/shared/lib/viewCache.js';
  import { mergeEvents } from '#src/modules/notifications/lib/notifications.js';
  import { preloadViews } from '#src/app/lib/preload.js';
  export { React, renderToStaticMarkup, i18n, Sync, Versions, DeckPlugin, NotificationsPanel, Loading, AutoSync, LauncherBlock, cachedRequest, clearViewCache, mergeEvents, preloadViews };`,
  { navigator: true, tag: 'ckpt-loading' },
);

const config = { devices: { pc: { name: 'PC' } }, games: { g: { name: 'Juego', devices: ['pc'] } } };
const render = (C, props) => {
  m.i18n.setLocale('es');
  return m.renderToStaticMarkup(m.React.createElement(C, props));
};
const seed = (entries) => Promise.all(Object.entries(entries).map(([k, v]) => m.cachedRequest(k, async () => v)));

test('Sync: sin respuesta de /api/status no dice «sin sincronizaciones»', { skip }, async () => {
  m.clearViewCache();
  assert.ok(!render(m.Sync, { config }).includes(es.sync.none.title));
  await seed({ status: {} });
  assert.ok(render(m.Sync, { config }).includes(es.sync.none.title));
});

test('Versiones: sin respuesta no hay estado vacío; con respuesta vacía sí', { skip }, async () => {
  m.clearViewCache();
  assert.ok(!render(m.Versions, { config }).includes(es.versions.none.title));
  await seed({ 'versions:g': [] });
  assert.ok(!render(m.Versions, { config }).includes(es.versions.none.title), 'falta saber si hay «Actual»');
  await seed({ 'limit:g': { max: 5, count: 0 } });
  assert.ok(render(m.Versions, { config }).includes(es.versions.none.title));
});

test('Versiones: al volver pinta al instante lo último conocido', { skip }, async () => {
  m.clearViewCache();
  await seed({ 'versions:g': [{ version: '2026-01-01_090000', sources: [] }], 'limit:g': { max: 5, count: 1 } });
  assert.ok(render(m.Versions, { config }).includes('2026-01-01_090000'));
});

test('plugin de la Deck y Notificaciones: se pintan desde la caché', { skip }, async () => {
  m.clearViewCache();
  assert.ok(!render(m.DeckPlugin).includes('9.9.9'));
  assert.equal(render(m.NotificationsPanel), '');
  await seed({ deckPlugin: { available: true, version: '9.9.9' }, notifications: { events: [], devices: [] } });
  assert.ok(render(m.DeckPlugin).includes('9.9.9'));
  assert.ok(render(m.NotificationsPanel).includes(es.notifications.devicesEmpty));
});

test('Notificaciones: el refresco no pisa lo que se está editando', { skip }, () => {
  const prev = { events: ['error'] };
  const next = { events: ['conflict'] };
  assert.deepEqual(m.mergeEvents(['error'], prev, next), ['conflict']);
  assert.deepEqual(m.mergeEvents(['error', 'partial'], prev, next), ['error', 'partial']);
  assert.deepEqual(m.mergeEvents([], null, next), ['conflict']);
});

test('Loading: de entrada reserva el hueco sin texto; pasado el retardo dice «Cargando…»', { skip }, () => {
  const before = render(m.Loading);
  assert.match(before, /role="status"/);
  assert.ok(!before.includes(es.common.loading));
  assert.ok(render(m.Loading, { delay: 0 }).includes(es.common.loading));
});

test('preloadViews: un fallo no se propaga y se intentan todas', { skip }, async () => {
  let n = 0;
  await m.preloadViews([() => Promise.reject(new Error('x')), async () => n++]);
  assert.equal(n, 1);
});

test('Sync: sin respuesta, la tarjeta dice que está cargando', { skip }, () => {
  m.clearViewCache();
  assert.match(render(m.Sync, { config }), /class="game-last">.*role="status"/);
});

test('AutoSync: sin respuesta no hay controles ni «desactivado»', { skip }, () => {
  const h = render(m.AutoSync);
  assert.ok(!h.includes('type="number"'), h);
  assert.ok(!h.includes(es.autosync.disabled));
  assert.match(h, /role="status"/);
});

const block = (device, initial = { loaded: false }) =>
  render(m.LauncherBlock, {
    active: true,
    initial,
    defaultHub: 'https://hub.example',
    games: [{ sel: 'g', id: 'g', name: 'Juego', process: 'x', devices: [{ id: 'pc', name: 'PC', ...device }] }],
  });

test('Lanzadores: sin la key ya están selectores y URL; solo espera la orden de la API', { skip }, () => {
  const h = block({ local: true });
  assert.ok(h.includes('launcher-pickers') && h.includes('https://hub.example'));
  assert.match(h, /class="launcher-body"><div class="loading muted" role="status">/);
  assert.ok(!h.includes(es.launcher.noKey));
  assert.ok(block({ local: true }, { loaded: true }).includes(es.launcher.noKey));
});

test('Lanzadores: las órdenes de checkpoint-client no esperan la key', { skip }, () => {
  const h = block({ agent: 'client', http: true, os: 'linux' });
  assert.ok(h.includes('launcher-cmd') && !h.includes('class="loading'), h);
});

const app = readSrc('app/App.jsx').replace(/\s+/g, ' ');

test('App: config sin cargar es null y no se monta ninguna vista con config vacía', () => {
  assert.match(app, /const \[loaded, setLoaded\] = useState\(null\)/);
  assert.match(app, /\{loaded === null \? \( !error && <Loading \/> \) : \(/);
  assert.match(app, /\{config && <WatchSummary /);
});

test('App: al quedarse sin sesión se vacían la caché y la config', () => {
  assert.match(app, /if \(authed !== false\) return; clearViewCache\(\); setLoaded\(null\);/);
});

test('App: precarga Ajustes y Versiones con la config pintada', () => {
  assert.match(app, /const ready = loaded !== null;/);
  assert.match(app, /if \(ready\) preloadViews\(\[/);
});

test('Lanzadores: la API key no se guarda en la caché', () => {
  assert.doesNotMatch(readSrc('modules/launchers/components/LauncherBlock/LauncherBlock.jsx'), /viewCache/);
});

test('API key: generar o quitar avisa al terminar (también si falla), leerla no', async () => {
  let seen = 0;
  const off = onApiKeyChange(() => seen++);
  const ok = async () => ({ exists: true, key: 'k' });
  await run(ok, 'load');
  assert.equal(seen, 0);
  await run(ok, 'create');
  await run(async () => Promise.reject(new Error('x')), 'revoke');
  assert.equal(seen, 2);
  off();
  await run(ok, 'create');
  assert.equal(seen, 2);
});

test('Lanzadores: si la API key cambia suelta la vieja y la relee', () => {
  const block = readSrc('modules/launchers/components/LauncherBlock/LauncherBlock.jsx').replace(/\s+/g, ' ');
  assert.match(block, /onApiKeyChange\(\(\) => \{ setKeyState\(\{ loaded: false, key: null, error: null \}\); setRev\(/);
  assert.match(block, /\}, \[active, rev\]\);/);
});

test('App: una sola pintada al arrancar y el login espera con el formulario puesto', () => {
  assert.match(app, /if \(screen === 'blank'\) return <Loading className="center" delay=\{BOOT_LOADING_MS\} \/>;/);
  assert.match(app, /const early = hadSession\(/);
  assert.match(readSrc('modules/auth/LoginPage.jsx'), /await onDone\(\);/);
  assert.match(readSrc('shared/ui/Loading/Loading.jsx'), /LOADING_DELAY_MS = 1000;/);
});

test('Lanzadores: se conserva montado, refresca al volver y un fallo no borra la key', () => {
  const settings = readSrc('app/settings/SettingsPage.jsx');
  assert.match(settings, /launchers: launchersSeen \?/);
  assert.match(settings, /active=\{visible && sub === 'launchers'\}/);
  assert.match(readSrc('modules/launchers/components/LaunchersPanel/LaunchersPanel.jsx'), /active = true/);
  assert.match(readSrc('modules/launchers/components/LauncherBlock/LauncherBlock.jsx'), /prev\.key \? prev :/);
});

test('AutoSync: al volver pinta al instante lo último conocido', { skip }, async () => {
  m.clearViewCache();
  await m.cachedRequest('scheduler', () => Promise.resolve({ enabled: true, interval_hours: 12, run_on_start: false }));
  const html = render(m.AutoSync, {});
  assert.ok(html.includes('value="12"'));
  assert.ok(!html.includes('class="loading'));
  m.clearViewCache();
});

test('App: tope solo en las lecturas del arranque y la entrada', () => {
  assert.match(app, /bounded\(initDefaultLang\(\)\)/);
  assert.match(app, /bounded\(getSession\(\)\)/);
  assert.match(app, /getConfig: \(\) => bounded\(getConfig\(\)\)/);
  assert.match(app, /loadConfig\(true, start, true\)\.catch\(\(e\) => \{ signOut\(\); throw e; \}\)/);
});

test('App: al quedarse sin sesión no quedan el perfil ni los avisos de actualización', () => {
  const effect = app.match(/if \(authed !== false\) return; .*?\}, \[authed\]\);/)[0];
  assert.match(effect, /setProfile\(NO_PROFILE\);/);
  assert.match(effect, /setUpdates\(null\);/);
  assert.match(effect, /setShowUpdate\(false\);/);
  assert.match(effect, /setInvite\(false\);/);
});

test('App: el 401 de sesión cierra la sesión y lo pedido antes no repone nada', () => {
  assert.match(app, /useEffect\(\(\) => onSessionLost\(signOut\), \[signOut\]\);/);
  assert.match(app, /const r = await read\(\); if \(!live\(\)\) return;/);
  assert.match(app, /\} catch \(e\) \{ if \(!live\(\)\) return;/);
  assert.match(app, /live\(\) && setProfile\(/);
  assert.match(app, /if \(!live\(\)\) return; setUpdates\(r\);/);
});
