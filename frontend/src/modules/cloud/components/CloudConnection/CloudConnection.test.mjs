// Tarjetas de «Copias en la nube» (estado y conexión): render a HTML sin DOM, y cliente de la API.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import { ConnectionForm } from '#src/modules/cloud/components/CloudConnection/CloudConnection.jsx';
  import CloudStatus from '#src/modules/cloud/components/CloudStatus/CloudStatus.jsx';
  import { formOf } from '#src/modules/cloud/lib/cloud.js';
  import { getCloud, testCloud, putConnection, putEnabled, retryCloud } from '#src/modules/cloud/api/cloud.js';
  export { React, renderToStaticMarkup, i18n, ConnectionForm, CloudStatus, formOf, getCloud, testCloud, putConnection, putEnabled, retryCloud };`,
  { navigator: true, tag: 'ckpt-cloud' },
);
const has = (h, s) => h.includes(s);
const EMPTY = { enabled: false, endpoint: '', region: '', bucket: '', on_delete: 'delete', has_keys: false, configured: false };
const SAVED = { ...EMPTY, endpoint: 'https://s3.example.com', bucket: 'copias', has_keys: true, configured: true };
const render = (type, props, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(type, props));
};
const form = (saved, over = {}, props = {}, lang = 'es') =>
  render(m.ConnectionForm, { saved, form: { ...m.formOf(saved), ...over }, onForm() {}, onTest() {}, onSave() {}, ...props }, lang);
const status = (state, props = {}, lang = 'es') => render(m.CloudStatus, { state, onToggle() {}, ...props }, lang);
const button = (h, label) => new RegExp(`<button[^>]*>${label}</button>`).exec(h)?.[0];

test('conexión sin configurar: textos aprobados, campos de claves vacíos y botones desactivados', { skip }, () => {
  const h = form(EMPTY);
  for (const s of [
    'Conexión',
    'Dirección del servicio',
    'Región',
    'Contenedor (bucket)',
    'Clave de acceso',
    'Clave secreta',
    'Se guardan cifradas y no se vuelven a mostrar.',
    'Las copias se suben sin cifrado propio: quien tenga acceso al contenedor podrá leerlas.',
  ])
    assert.ok(has(h, s), s);
  assert.match(h, /<input(?=[^>]*type="password")(?=[^>]*autoComplete="new-password")[^>]*>/i);
  assert.ok(!has(h, 'Guardada'));
  assert.match(button(h, 'Probar conexión'), /disabled/);
  assert.match(button(h, 'Guardar'), /disabled/);
  const e = form(EMPTY, {}, {}, 'en');
  for (const s of ['Service address', 'Bucket', 'Access key', 'Secret key', 'Test connection']) assert.ok(has(e, s), s);
});

test('con claves guardadas: «Guardada [Cambiar]»; otra dirección vuelve a pedir ambas', { skip }, () => {
  const h = form(SAVED);
  assert.equal((h.match(/Guardada/g) || []).length, 2);
  assert.equal((h.match(/>Cambiar</g) || []).length, 2);
  assert.ok(!has(h, 'type="password"'));
  assert.ok(!/disabled/.test(button(h, 'Probar conexión')) && /disabled/.test(button(h, 'Guardar')), 'sin cambios');
  const moved = form(SAVED, { endpoint: 'https://otro.example.com' });
  assert.ok(!has(moved, 'Guardada') && has(moved, 'type="password"'));
  const one = form(SAVED, { change_secret_key: true });
  assert.ok(has(one, 'type="password"'));
  assert.equal((one.match(/>Cambiar</g) || []).length, 1);
});

test('«Cambiar» se puede cancelar, salvo si las claves las obliga la dirección', { skip }, () => {
  assert.ok(button(form(SAVED, { change_secret_key: true }), 'Cancelar'));
  assert.ok(!button(form(SAVED, { endpoint: 'https://otro.example.com' }), 'Cancelar'));
});

test('mientras se guarda, los campos quedan desactivados; al probar, no', { skip }, () => {
  const inputs = (h) => h.match(/<input[^>]*>/g);
  assert.ok(inputs(form(EMPTY, {}, { busy: 'save' })).every((i) => i.includes('disabled=""')));
  assert.ok(inputs(form(EMPTY, {}, { busy: 'test' })).every((i) => !i.includes('disabled=""')));
  assert.match(button(form(SAVED, {}, { busy: 'save' }), 'Cambiar'), /disabled/);
});

test('durante la petición: botones desactivados y con texto de espera', { skip }, () => {
  const testing = form(SAVED, { region: 'x' }, { busy: 'test' });
  assert.match(button(testing, 'Probando…'), /disabled/);
  assert.match(button(testing, 'Guardar'), /disabled/);
  const saving = form(SAVED, { region: 'x' }, { busy: 'save' });
  assert.match(button(saving, 'Guardando…'), /disabled/);
  assert.match(button(saving, 'Probar conexión'), /disabled/);
});

test('resultado junto al formulario: éxito y error por código', { skip }, () => {
  const ok = form(SAVED, {}, { msg: { kind: 'ok', body: { code: 'cloud.ok', params: {} } } });
  assert.match(ok, /<div role="status" aria-live="polite">.*La conexión funciona\..*<\/div>/);
  const bad = form(SAVED, {}, { msg: { kind: 'error', body: { code: 'err.cloud.bad_keys', params: {} } } });
  assert.ok(has(bad, 'El servicio rechaza las claves.') && has(bad, 'class="alert error'));
});

const STATUS = {
  state: 'idle',
  count: 142,
  size: 3_328_000_000,
  last_upload: '2026-12-23T15:20:00Z',
  done: 0,
  total: 0,
  pending: 0,
  error: null,
};
const on = (over = {}) => ({ ...SAVED, enabled: true, status: { ...STATUS, ...over } });
const off = (over = {}) => ({ ...SAVED, status: { ...STATUS, state: 'off', ...over } });
const NONE = { ...EMPTY, status: { ...STATUS, state: 'unconfigured', count: 0, size: 0, last_upload: null } };

test('estado: insignia, interruptor y aviso al desactivarla', { skip }, () => {
  const unset = status(NONE);
  assert.ok(has(unset, 'Sin configurar') && has(unset, 'Guarda además cada copia y la partida actual'));
  assert.ok(has(unset, 'Al desactivarla se dejan de subir copias. Las que ya están en la nube no se borran.'));
  assert.match(unset, /<input(?=[^>]*role="switch")(?=[^>]*disabled="")[^>]*>/);
  assert.ok(!has(unset, 'Última subida'));
  const stopped = status(off());
  assert.ok(has(stopped, 'Desactivada') && !has(stopped, 'Sin configurar') && !/<input[^>]*disabled/.test(stopped));
  assert.ok(has(stopped, '142 copias'), 'apagada: los recuentos siguen siendo los de la nube');
  const up = status(on());
  assert.ok(has(up, 'class="badge ok"') && has(up, 'Al día') && /<input[^>]*checked=""/.test(up));
  assert.match(status(off(), { busy: true }), /<input[^>]*disabled=""/);
  assert.ok(has(status(off(), { error: { code: 'err.cloud.not_configured' } }), 'class="alert error"'));
});

test('estado al día: recuento, tamaño y última subida según el idioma', { skip }, () => {
  const when = (l) => new Date(STATUS.last_upload).toLocaleString(l);
  assert.ok(has(status(on()), `142 copias · 3,1 GB · Última subida: ${when('es')}`));
  assert.ok(has(status(on(), {}, 'en'), `142 copies · 3.1 GB · Last upload: ${when('en')}`));
  assert.ok(has(status(on({ count: 1, size: 10 })), '1 copia · 10 B'));
  assert.ok(!has(status(on({ count: 0, size: 0, last_upload: null })), 'Última subida'));
});

test('subiendo: progreso; comparando (total 0) sin «0 de 0»', { skip }, () => {
  const h = status(on({ state: 'uploading', done: 3, total: 8, pending: 5 }));
  assert.ok(has(h, 'Subiendo</span>') && has(h, 'class="badge running"') && has(h, 'Subiendo 3 de 8 copias…'));
  assert.ok(!has(h, 'sin subir') && !has(h, 'Reintentar'));
  const comparing = status(on({ state: 'uploading' }));
  assert.ok(has(comparing, 'Subiendo</span>') && !has(comparing, '0 de 0'));
});

test('con errores: pendientes, motivo traducido y «Reintentar ahora»', { skip }, () => {
  const bad = on({ state: 'error', pending: 2, error: { code: 'err.cloud.unreachable', params: {} } });
  const h = status(bad, { onRetry() {} });
  assert.ok(has(h, 'class="badge error"') && has(h, 'Con errores'));
  assert.ok(has(h, '2 copias sin subir. Siguen guardadas en el hub y se reintentará solo.'));
  assert.ok(has(h, 'Motivo: No se puede conectar con el servicio.'));
  assert.ok(!/disabled/.test(button(h, 'Reintentar ahora')));
  assert.match(button(status(bad, { busy: true, onRetry() {} }), 'Reintentar ahora'), /disabled/);
  assert.ok(!has(status(on({ state: 'error', error: { code: 'err.cloud.unreachable' } })), 'sin subir'));
  for (const [code, es, en] of [
    ['no_local_space', 'No hay espacio libre en el hub para preparar la copia.', 'The hub has no free space to prepare the copy.'],
    ['copy_failed', 'No se ha podido preparar o comprobar una copia: X', 'A copy could not be prepared or checked: X'],
  ]) {
    const s = on({ state: 'error', error: { code: `err.cloud.${code}`, params: { reason: 'X' } } });
    assert.ok(has(status(s), es), es);
    assert.ok(has(status(s, {}, 'en'), en), en);
  }
});

test('cliente: estado, prueba, guardado y activación', { skip }, async () => {
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push([url, opts.method, opts.body]);
    return { ok: true, json: async () => ({ ok: true }) };
  };
  const body = { endpoint: 'https://s3.example.com', region: '', bucket: 'copias' };
  await m.getCloud();
  await m.testCloud(body);
  await m.putConnection(body);
  await m.putEnabled(true);
  await m.retryCloud();
  assert.deepEqual(calls, [
    ['/api/cloud', 'GET', undefined],
    ['/api/cloud/test', 'POST', JSON.stringify(body)],
    ['/api/cloud/connection', 'PUT', JSON.stringify(body)],
    ['/api/cloud/enabled', 'PUT', JSON.stringify({ enabled: true })],
    ['/api/cloud/retry', 'POST', undefined],
  ]);
});
