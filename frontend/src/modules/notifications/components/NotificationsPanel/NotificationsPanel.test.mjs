// Tarjeta de avisos push: formulario (render a HTML con esbuild + react-dom/server, sin DOM) y cliente de la API.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import { NotificationsForm } from '#src/modules/notifications/components/NotificationsPanel/NotificationsPanel.jsx';
  import { getNotifications, putEvents, addSubscription, removeDevice, testNotification } from '#src/shared/api/notifications.js';
  export { React, renderToStaticMarkup, i18n, NotificationsForm, getNotifications, putEvents, addSubscription, removeDevice, testNotification };`,
  { navigator: true, tag: 'ckpt-notifications' },
);
const has = (h, s) => h.includes(s);
const DEVS = [
  { id: 'aaa', label: 'Android · Chrome', created: '2026-01-02T10:00:00Z' },
  { id: 'bbb', label: 'Windows · Firefox', created: '2026-01-03T10:00:00Z' },
];
const SAVED = {
  events: ['error', 'recovery'],
  vapid_public_key: 'AQID',
  devices: DEVS,
  last_result: { ok: true, at: '2026-01-02T10:00:00Z', sent: 2, failed: 0, removed: 0 },
};
const R = (over = {}, lang = 'es') => {
  m.i18n.setLocale(lang);
  const saved = { ...SAVED, ...(over.saved || {}) };
  return m.renderToStaticMarkup(
    m.React.createElement(m.NotificationsForm, {
      events: saved.events,
      onEvents() {},
      status: 'ok',
      hasSub: true,
      thisId: 'aaa',
      busy: false,
      msg: null,
      onSave() {},
      onToggle() {},
      onRemove() {},
      onTest() {},
      ...over,
      saved,
    }),
  );
};

test('textos aprobados (es y en): título, intro, eventos, dispositivos y botones', { skip }, () => {
  const h = R();
  for (const s of [
    'Notificaciones',
    'Recibe una notificación en este dispositivo cuando una sincronización falla o se recupera.',
    'Desactivar en este dispositivo',
    'Dispositivos con notificaciones',
    'Este dispositivo',
    'Quitar',
    'Enviar prueba',
    'Guardar',
    'Recuperación',
  ])
    assert.ok(has(h, s), s);
  const e = R({}, 'en');
  for (const s of ['Notifications', 'Disable on this device', 'Devices with notifications', 'This device', 'Remove', 'Send test'])
    assert.ok(has(e, s), s);
  assert.equal((h.match(/type="checkbox"/g) || []).length, 5);
  assert.equal((h.match(/<input[^>]*type="checkbox"[^>]*checked/g) || []).length, 2);
});

test('lista de dispositivos: etiqueta, fecha, «Este dispositivo» solo en el propio y «Quitar» en todos', { skip }, () => {
  const h = R();
  assert.ok(has(h, 'Android · Chrome') && has(h, 'Windows · Firefox'));
  assert.equal((h.match(/Este dispositivo/g) || []).length, 1);
  assert.equal((h.match(/>Quitar</g) || []).length, 2);
  assert.ok(has(h, 'aria-label="Quitar Windows · Firefox"'));
  assert.match(h, /Añadido: [^<]*2026/);
  const noSub = R({ hasSub: false });
  assert.ok(!has(noSub, 'class="badge ok"'), 'sin suscripción del navegador no es este dispositivo');
  assert.ok(has(noSub, 'Activar en este dispositivo'));
});

test('sin dispositivos: texto vacío, «Enviar prueba» desactivado y «Sin envíos todavía»', { skip }, () => {
  const h = R({ saved: { devices: [], last_result: null }, hasSub: false, thisId: '' });
  assert.ok(has(h, 'Ningún dispositivo recibe notificaciones.') && has(h, 'Sin envíos todavía'));
  assert.match(h, /<button[^>]*disabled[^>]*>Enviar prueba/);
  assert.ok(has(h, 'Activar en este dispositivo'));
  assert.ok(has(R({ saved: { devices: [], last_result: null } }, 'en'), 'No device receives notifications.'));
});

test('estados de soporte: mensaje en lugar del botón de activar', { skip }, () => {
  const texts = {
    needHttps: 'Las notificaciones solo funcionan si abres Checkpoint por https.',
    iosInstall: 'En iPhone, añade Checkpoint a la pantalla de inicio (Compartir → Añadir a pantalla de inicio) y ábrelo desde ahí.',
    denied: 'Has bloqueado las notificaciones de Checkpoint. Permítelas en los ajustes del navegador.',
    unsupported: 'Este navegador no admite notificaciones.',
  };
  for (const [status, text] of Object.entries(texts)) {
    const h = R({ status });
    assert.ok(has(h, text), status);
    assert.ok(!has(h, 'Activar en este dispositivo') && !has(h, 'Desactivar en este dispositivo'), status);
  }
});

test('Guardar desactivado sin cambios; con cambios en los eventos, activo', { skip }, () => {
  assert.match(R(), /<button[^>]*disabled[^>]*>Guardar/);
  assert.ok(!/<button[^>]*disabled[^>]*>Guardar/.test(R({ events: ['error'] })));
  assert.ok(/<button[^>]*disabled[^>]*>Quitar/.test(R({ busy: true })));
});

test('último envío: correcto, falló (estado HTTP o tipo) y fecha formateada', { skip }, () => {
  assert.match(R(), /Último envío: correcto · [^<]*2026|Último envío: correcto · [^<]*26/);
  const st = R({
    saved: { last_result: { ok: false, at: '2026-01-02T10:00:00Z', sent: 0, failed: 1, removed: 0, error: { status: 500 } } },
  });
  assert.ok(has(st, 'Último envío: falló (HTTP 500) · '));
  const ty = R({ saved: { last_result: { ok: false, at: '2026-01-02T10:00:00Z', error: { type: 'ConnectionError' } } } }, 'en');
  assert.ok(has(ty, 'Last send: failed (ConnectionError) · '));
});

test('resultados: región role=status aria-live con el mensaje (plural de la prueba y error por código)', { skip }, () => {
  const one = R({ msg: { kind: 'ok', body: { code: 'notifications.testOk', params: { count: 1 } } } });
  assert.match(one, /<div role="status" aria-live="polite">.*Prueba enviada a 1 dispositivo<.*<\/div>/);
  assert.ok(has(one, 'class="alert ok inline"'));
  const many = R({ msg: { kind: 'ok', body: { code: 'notifications.testOk', params: { count: 3 } } } });
  assert.ok(has(many, 'Prueba enviada a 3 dispositivos'));
  const err = R({ msg: { kind: 'error', body: { code: 'err.notify.no_devices', params: {} } } });
  assert.ok(has(err, 'ningún dispositivo recibe notificaciones') && has(err, 'class="alert error inline"'));
});

test('cliente: GET, PUT de eventos, alta, baja (id codificado) y POST de prueba', { skip }, async () => {
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push([url, opts.method, opts.body]);
    return { ok: true, json: async () => ({ ok: true }) };
  };
  await m.getNotifications();
  await m.putEvents(['error']);
  await m.addSubscription({ subscription: { endpoint: 'e' }, label: 'L' });
  await m.removeDevice('a/b');
  await m.testNotification();
  assert.deepEqual(calls, [
    ['/api/notifications', 'GET', undefined],
    ['/api/notifications', 'PUT', JSON.stringify({ events: ['error'] })],
    ['/api/notifications/subscriptions', 'POST', JSON.stringify({ subscription: { endpoint: 'e' }, label: 'L' })],
    ['/api/notifications/subscriptions/a%2Fb', 'DELETE', undefined],
    ['/api/notifications/test', 'POST', undefined],
  ]);
});

test('permiso denegado: el texto aparece una sola vez (párrafo de estado, sin repetirlo en la región de estado)', { skip }, () => {
  const h = R({ status: 'denied', msg: null });
  assert.equal((h.match(/Has bloqueado las notificaciones de Checkpoint/g) || []).length, 1);
});
