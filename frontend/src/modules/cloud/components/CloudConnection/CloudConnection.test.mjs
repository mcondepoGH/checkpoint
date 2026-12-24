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
  import { getCloud, testCloud, putConnection, putEnabled } from '#src/shared/api/cloud.js';
  export { React, renderToStaticMarkup, i18n, ConnectionForm, CloudStatus, formOf, getCloud, testCloud, putConnection, putEnabled };`,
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

test('estado: insignia, interruptor y aviso al desactivarla', { skip }, () => {
  const unset = status(EMPTY);
  assert.ok(has(unset, 'Sin configurar') && has(unset, 'Guarda además cada copia y la partida actual'));
  assert.ok(has(unset, 'Al desactivarla se dejan de subir copias. Las que ya están en la nube no se borran.'));
  assert.match(unset, /<input(?=[^>]*role="switch")(?=[^>]*disabled="")[^>]*>/);
  const off = status(SAVED);
  assert.ok(has(off, 'Desactivada') && !has(off, 'Sin configurar') && !/<input[^>]*disabled/.test(off));
  const on = status({ ...SAVED, enabled: true });
  assert.ok(has(on, 'Activada') && has(on, 'class="badge ok"') && /<input[^>]*checked=""/.test(on));
  assert.match(status(SAVED, { busy: true }), /<input[^>]*disabled=""/);
  assert.ok(has(status(SAVED, { error: { code: 'err.cloud.not_configured' } }), 'class="alert error"'));
  assert.ok(has(status(SAVED, {}, 'en'), 'Cloud backups'));
  for (const s of ['Al día', 'Subiendo', 'Reintentar']) assert.ok(!has(on, s), s);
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
  assert.deepEqual(calls, [
    ['/api/cloud', 'GET', undefined],
    ['/api/cloud/test', 'POST', JSON.stringify(body)],
    ['/api/cloud/connection', 'PUT', JSON.stringify(body)],
    ['/api/cloud/enabled', 'PUT', JSON.stringify({ enabled: true })],
  ]);
});
