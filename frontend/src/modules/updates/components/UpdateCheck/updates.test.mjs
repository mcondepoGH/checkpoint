// Insignia de actualización y ajuste: lógica pura + render a HTML (esbuild, ya incluido con Vite; si no está, se salta).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { es, en } from '../../../../../test/helpers/locales.mjs';
import {
  updatesApplicable,
  showBadge,
  httpsUrl,
  updateSummary,
  channelOf,
  isPrerelease,
  installedVersion,
  CHANNEL_OPTIONS,
  RESTART_TIMEOUT_MS,
  restartTimedOut,
  restartWaitMs,
  shouldReloadOnError,
} from '#src/shared/lib/updates.js';

import { createI18n } from '#src/shared/lib/i18n.js';
import { bundle } from '../../../../../test/helpers/bundle.mjs';
const t = createI18n({ catalogs: { es }, storage: null, languages: ['es'] }).t;
const tEn = createI18n({ catalogs: { en }, storage: null, languages: ['en'] }).t;

const NEW = {
  actual: '0.4.2',
  ultima: '0.5.0',
  hay_actualizacion: true,
  habilitado: true,
  notas: 'Novedades <b>x</b>',
  url: 'https://github.com/o/r/releases/tag/v0.5.0',
  comprobado_en: '2026-01-01T10:00:00+00:00',
  error: null,
  canal: 'stable',
  prerelease: false,
};
const PRE = { ...NEW, canal: 'beta', ultima: '0.6.0-rc.1', prerelease: true };

test('showBadge: solo con actualización y comprobación activa', () => {
  assert.equal(showBadge(NEW), true);
  assert.equal(showBadge({ ...NEW, hay_actualizacion: false }), false);
  assert.equal(showBadge({ ...NEW, habilitado: false }), false);
  assert.equal(showBadge({ ...NEW, error: 'no se pudo comprobar' }), true); // un fallo posterior no oculta lo ya conocido
  assert.equal(showBadge(null), false);
  assert.equal(showBadge(undefined), false);
  assert.equal(showBadge({}), false);
});

test('aplicable false (Docker): sin insignia ni tarjeta; null = aún sin respuesta', () => {
  const NA = { ...NEW, aplicable: false };
  assert.equal(showBadge(NA), false);
  assert.equal(showBadge({ ...NEW, aplicable: true }), true);
  assert.equal(updatesApplicable(NA), false);
  assert.equal(updatesApplicable(null), false); // sin respuesta: oculto, sin parpadeo
  assert.equal(updatesApplicable(NEW), true); // backend sin el campo: se trata como aplicable
  assert.equal(updatesApplicable({ ...NEW, aplicable: true }), true);
});

test('httpsUrl: solo https', () => {
  assert.equal(httpsUrl('https://github.com/x'), 'https://github.com/x');
  for (const bad of ['javascript:alert(1)', 'http://x', '', null, undefined, 'data:text/html,x']) assert.equal(httpsUrl(bad), null);
});

test('updateSummary: texto del ajuste', () => {
  assert.match(updateSummary({ ...NEW, hay_actualizacion: false }, t), /al día/i);
  assert.match(updateSummary(NEW, t), /0\.5\.0/);
  assert.match(updateSummary({ ...NEW, habilitado: false }, t), /desactivada/i);
  assert.equal(updateSummary(null, t), '');
});

test('canal y marca preliminar: lógica pura', () => {
  assert.equal(channelOf(NEW), 'stable');
  assert.equal(channelOf(PRE), 'beta');
  for (const x of [null, {}, { canal: 'raro' }]) assert.equal(channelOf(x), 'stable');
  assert.equal(isPrerelease(PRE), true);
  assert.equal(isPrerelease(NEW), false);
  assert.equal(isPrerelease(null), false);
  assert.equal(isPrerelease({ prerelease: 'true' }), false);
  assert.equal(installedVersion(NEW), NEW.actual);
  assert.equal(installedVersion({ actual: 'desconocida' }), '');
  assert.equal(installedVersion(null), '');
  assert.equal(installedVersion({}), '');
  assert.deepEqual(
    CHANNEL_OPTIONS.map((o) => o.value),
    ['stable', 'beta'],
  );
  assert.match(updateSummary(PRE, t), /preliminar/);
  assert.ok(!/preliminar/.test(updateSummary(NEW, t)));
});

const { mod, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import UpdateBadge from '#src/modules/updates/components/UpdateBadge/UpdateBadge.jsx';
  import UpdateDialog from '#src/modules/updates/components/UpdateDialog/UpdateDialog.jsx';
  import UpdateCheck, { CheckNotice } from '#src/modules/updates/components/UpdateCheck/UpdateCheck.jsx';
  export { React, renderToStaticMarkup, UpdateBadge, UpdateDialog, UpdateCheck, CheckNotice };`,
  { tag: 'ckpt-upd' },
);
const r = (C, props) => mod.renderToStaticMarkup(mod.React.createElement(C, props));

test('UpdateBadge visible con actualización', { skip }, () => {
  const h = r(mod.UpdateBadge, { info: NEW, onOpen() {} });
  assert.match(h, /Nueva versión disponible/);
  // una sola píldora: un único botón con icono y texto dentro, sin etiqueta aparte
  assert.equal((h.match(/<button/g) || []).length, 1);
  assert.match(h, /<button[^>]*class="[^"]*update-badge[^"]*"[^>]*aria-label="Nueva versión disponible: 0\.5\.0"/);
  assert.match(h, /<svg/);
  assert.ok(!/pre-tag|is-pre/.test(h));
});

test('UpdateBadge conserva onOpen en el botón', { skip }, () => {
  const src = readFileSync(new URL('../UpdateBadge/UpdateBadge.jsx', import.meta.url), 'utf8');
  assert.match(src, /onClick=\{onOpen\}/);
});

test('UpdateBadge oculta sin actualización o desactivada', { skip }, () => {
  assert.equal(r(mod.UpdateBadge, { info: { ...NEW, hay_actualizacion: false }, onOpen() {} }), '');
  assert.equal(r(mod.UpdateBadge, { info: { ...NEW, habilitado: false }, onOpen() {} }), '');
  assert.equal(r(mod.UpdateBadge, { info: null, onOpen() {} }), '');
});

test('UpdateDialog: versiones, notas escapadas, enlace https y sin botón de actualizar', { skip }, () => {
  const h = r(mod.UpdateDialog, { info: NEW, onClose() {} });
  assert.match(h, /0\.4\.2/);
  assert.match(h, /0\.5\.0/);
  assert.match(h, /&lt;b&gt;x&lt;\/b&gt;/);
  assert.ok(!h.includes('<b>x</b>'));
  assert.match(h, /href="https:\/\/github\.com\/o\/r\/releases\/tag\/v0\.5\.0"/);
  assert.match(h, /recompila la web/i);
  const bad = r(mod.UpdateDialog, { info: { ...NEW, url: 'javascript:alert(1)' }, onClose() {} });
  assert.ok(!bad.includes('javascript:'));
});

test('CheckNotice: «limitado» es info neutra, un error de la API sigue en rojo', { skip }, () => {
  const lim = r(mod.CheckNotice, { limited: true });
  assert.match(lim, /alert info/);
  assert.match(lim, /Acabas de comprobarlo/);
  assert.ok(!/alert error/.test(lim));
  assert.equal(r(mod.CheckNotice, {}), '');
  assert.match(r(mod.CheckNotice, { msg: new Error('x'), limited: true }), /alert error/);
});

test('UpdateCheck: ajuste activado/desactivado', { skip }, () => {
  const on = r(mod.UpdateCheck, { info: NEW, onInfo() {} });
  assert.match(on, /Comprobar actualizaciones/);
  assert.match(on, /checked=""/);
  const off = r(mod.UpdateCheck, { info: { ...NEW, habilitado: false }, onInfo() {} });
  assert.ok(!off.includes('checked=""'));
  assert.ok(!off.includes('Comprobar ahora') || /disabled/.test(off));
});

test('UpdateCheck: selector de canal con aviso de versiones preliminares', { skip }, () => {
  const h = r(mod.UpdateCheck, { info: NEW, onInfo() {} });
  assert.match(h, /<select[^>]*id="update-channel"/);
  assert.match(h, /<option value="stable" selected="">Estable<\/option>/);
  assert.match(h, /<option value="beta">Pruebas<\/option>/);
  assert.match(h, /versiones preliminares, que pueden fallar/);
  const b = r(mod.UpdateCheck, { info: PRE, onInfo() {} });
  assert.match(b, /<option value="beta" selected="">Pruebas<\/option>/);
  assert.match(r(mod.UpdateCheck, { info: null, onInfo() {} }), /<option value="stable" selected="">/);
  const off = r(mod.UpdateCheck, { info: { ...NEW, habilitado: false }, onInfo() {} });
  assert.match(off, /<select[^>]*disabled/);
});

test('UpdateBadge y UpdateDialog marcan «preliminar» solo cuando aplica', { skip }, () => {
  const bp = r(mod.UpdateBadge, { info: PRE, onOpen() {} });
  assert.match(bp, /preliminar/);
  assert.match(bp, /0\.6\.0-rc\.1/);
  assert.match(bp, /class="[^"]*update-badge is-pre/);
  assert.ok(!/pre-tag/.test(bp)); // la marca va integrada, sin segunda etiqueta
  assert.ok(!/preliminar/.test(r(mod.UpdateBadge, { info: NEW, onOpen() {} })));
  const dp = r(mod.UpdateDialog, { info: PRE, onClose() {} });
  assert.match(dp, /pre-tag/);
  assert.match(dp, /puede fallar/);
  const dn = r(mod.UpdateDialog, { info: NEW, onClose() {} });
  assert.ok(!/preliminar/.test(dn));
});

test('aplicable false: UpdateBadge y UpdateCheck no pintan nada', { skip }, () => {
  const NA = { ...NEW, aplicable: false, habilitado: false };
  assert.equal(r(mod.UpdateBadge, { info: { ...NEW, aplicable: false }, onOpen() {} }), '');
  assert.equal(r(mod.UpdateCheck, { info: NA, onInfo() {} }), '');
  assert.match(r(mod.UpdateCheck, { info: { ...NEW, aplicable: true }, onInfo() {} }), /Comprobar actualizaciones/);
});

// ---- actualización con un clic (instalador de Windows o instalación nativa de Linux) ----
import { canInstall, isInstaller, phaseFromStatus, reachedVersion, INSTALL_BUSY } from '#src/shared/lib/updates.js';

const WIN = { ...NEW, instalador: true, instalable: true };

test('canInstall: solo con versión nueva e `instalable` del backend', () => {
  assert.equal(canInstall(WIN), true);
  assert.equal(canInstall(NEW), false); // Linux, macOS o Windows sin instalador: texto manual
  assert.equal(canInstall({ ...WIN, hay_actualizacion: false }), false);
  assert.equal(canInstall({ ...WIN, habilitado: false }), false);
  assert.equal(canInstall(null), false);
  assert.equal(isInstaller(WIN), true);
  assert.equal(isInstaller({ ...NEW, instalador: false }), false);
});

test('canInstall: lo decide el backend, sin mirar la plataforma (Linux nativo igual que Windows)', () => {
  const linux = { ...NEW, plataforma: 'linux', instalador: true, instalable: true };
  assert.equal(canInstall(linux), true);
  assert.equal(canInstall({ ...linux, instalable: false }), false); // Docker o repo clonado: texto manual
  assert.equal(canInstall({ ...linux, instalable: 'true' }), false); // solo `true` estricto
  assert.equal(canInstall({ ...linux, instalador: false }), true); // `instalable` manda, no `instalador`
});

test('textos de la actualización con un clic: Windows o instalación nativa de Linux, en es y en', () => {
  const get = (o, k) => k.split('.').reduce((a, p) => a?.[p], o);
  assert.equal(
    get(es, 'err.main.updates.install_not_supported'),
    'La actualización con un clic solo está disponible con el instalador de Windows o con la instalación nativa de Linux.',
  );
  assert.equal(
    get(en, 'err.main.updates.install_not_supported'),
    'One-click update is only available with the Windows installer or the native Linux install.',
  );
  assert.equal(
    get(es, 'updates.install.timeout'),
    'No se pudo completar la actualización. Cierra Checkpoint e instala manualmente la versión descargada.',
  );
  assert.equal(
    get(en, 'updates.install.timeout'),
    'The update could not be completed. Close Checkpoint and install the downloaded version manually.',
  );
  assert.ok(get(es, 'updates.dialog.manual') && get(en, 'updates.dialog.manual')); // el texto manual se conserva
});

test('phaseFromStatus: sigue el estado del servidor y un idle no retrocede', () => {
  assert.equal(phaseFromStatus('checking', { state: 'downloading' }), 'downloading');
  assert.equal(phaseFromStatus('downloading', { state: 'installing' }), 'installing');
  assert.equal(phaseFromStatus('installing', { state: 'restarting' }), 'restarting');
  assert.equal(phaseFromStatus('downloading', { state: 'error' }), 'error');
  assert.equal(phaseFromStatus('downloading', { state: 'idle' }), 'downloading');
  assert.equal(phaseFromStatus('checking', null), 'checking');
  assert.ok(INSTALL_BUSY.includes('restarting') && !INSTALL_BUSY.includes('confirm'));
});

test('reachedVersion: tras el reinicio corre la versión instalada', () => {
  assert.equal(reachedVersion({ actual: '0.5.0' }, '0.5.0'), true);
  assert.equal(reachedVersion({ actual: '0.4.2' }, '0.5.0'), false);
  assert.equal(reachedVersion(null, '0.5.0'), false);
});

test('UpdateDialog con instalador: botón «Actualizar ahora» y nota de Windows (sin el texto manual)', { skip }, () => {
  const h = r(mod.UpdateDialog, { info: WIN, onClose() {} });
  assert.match(h, /Actualizar ahora/);
  assert.match(h, /tus datos y ajustes se conservan/);
  assert.ok(!/recompila la web/.test(h));
});

test('UpdateDialog sin instalador: sigue el texto manual y no hay botón', { skip }, () => {
  const h = r(mod.UpdateDialog, { info: NEW, onClose() {} });
  assert.match(h, /recompila la web/);
  assert.ok(!/Actualizar ahora/.test(h));
});

test('UpdateCheck: texto de Windows y botón solo con instalador', { skip }, () => {
  const h = r(mod.UpdateCheck, { info: WIN, onInfo() {} });
  assert.match(h, /Puedes instalarla con un clic/);
  assert.match(h, /Actualizar ahora/);
  const n = r(mod.UpdateCheck, { info: NEW, onInfo() {} });
  assert.match(n, /No instala nada/);
  assert.ok(!/Actualizar ahora/.test(n));
});

test('textos aprobados de la actualización en inglés', () => {
  assert.equal(en.updates.install.button, 'Update now');
  assert.equal(en.updates.install.confirmYes, 'Yes, update');
  assert.match(en.err.main.updates.hash_mismatch, /Nothing was installed/);
});

test('restartTimedOut: por defecto la espera del reinicio acaba a los 120 s', () => {
  assert.equal(RESTART_TIMEOUT_MS, 120000);
  assert.equal(restartTimedOut(1000, 1000 + RESTART_TIMEOUT_MS - 1), false);
  assert.equal(restartTimedOut(1000, 1000 + RESTART_TIMEOUT_MS), true);
});

test('restartTimedOut y restartWaitMs respetan `espera_reinicio` del backend (300 s en Linux)', () => {
  assert.equal(restartWaitMs({ espera_reinicio: 300 }), 300000);
  assert.equal(restartWaitMs({ espera_reinicio: 120 }), 120000);
  assert.equal(restartWaitMs({}), 120000); // backend antiguo: sin campo
  assert.equal(restartWaitMs(null), 120000);
  for (const bad of [0, -5, '300', NaN, null]) assert.equal(restartWaitMs({ espera_reinicio: bad }), 120000);
  const ms = restartWaitMs({ espera_reinicio: 300 });
  assert.equal(restartTimedOut(0, 200000, ms), false);
  assert.equal(restartTimedOut(0, 299999, ms), false);
  assert.equal(restartTimedOut(0, 300000, ms), true);
  assert.equal(restartTimedOut(0, 120000), true);
});

test('updates.install.timeout: texto aprobado en es y en', () => {
  assert.equal(
    es.updates.install.timeout,
    'No se pudo completar la actualización. Cierra Checkpoint e instala manualmente la versión descargada.',
  );
  assert.equal(
    en.updates.install.timeout,
    'The update could not be completed. Close Checkpoint and install the downloaded version manually.',
  );
});

test('updateSummary: un fallo de la última comprobación no dice «al día»', () => {
  const FAIL = { ...NEW, hay_actualizacion: false, error: 'no se pudo comprobar', error_detalle: 'timeout' };
  assert.equal(updateSummary(FAIL, t), 'No se pudo comprobar si hay actualizaciones.');
  assert.equal(updateSummary(FAIL, tEn), 'Could not check for updates.');
  assert.ok(!/timeout/.test(updateSummary(FAIL, t)));
  // sin datos previos de la última versión también es un fallo, no «sin datos»
  assert.equal(updateSummary({ actual: '0.4.2', error: 'no se pudo comprobar' }, t), 'No se pudo comprobar si hay actualizaciones.');
  // con una actualización conocida se sigue ofreciendo
  assert.match(updateSummary({ ...NEW, error: 'no se pudo comprobar' }, t), /0\.5\.0/);
  // sin fallo, igual que antes
  assert.match(updateSummary({ ...NEW, hay_actualizacion: false, error: null }, t), /al día/i);
  // el ajuste desactivado manda sobre el fallo
  assert.match(updateSummary({ ...NEW, habilitado: false, error: 'x' }, t), /desactivada/i);
  assert.equal(es.updates.summary.failed, 'No se pudo comprobar si hay actualizaciones.');
  assert.equal(en.updates.summary.failed, 'Could not check for updates.');
});

test('shouldReloadOnError: recarga con 4xx (sesión perdida) y no con 5xx ni sin respuesta', () => {
  assert.equal(shouldReloadOnError({ status: 401 }), true);
  for (const status of [500, 502, 503]) assert.equal(shouldReloadOnError({ status }), false, String(status));
  for (const e of [new Error('red'), {}, null, undefined, { status: 0 }]) assert.equal(shouldReloadOnError(e), false);
});
