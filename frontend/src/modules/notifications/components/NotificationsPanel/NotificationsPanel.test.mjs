// Tarjeta de avisos: formulario (render a HTML con esbuild + react-dom/server, sin DOM) y cliente de la API.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import NotificationsPanel, { NotificationsForm } from '#src/modules/notifications/components/NotificationsPanel/NotificationsPanel.jsx';
  import { formFromSaved } from '#src/modules/notifications/lib/notifications.js';
  import { getNotifications, putNotifications, testNotification } from '#src/shared/api/notifications.js';
  export { React, renderToStaticMarkup, i18n, NotificationsPanel, NotificationsForm, formFromSaved, getNotifications, putNotifications, testNotification };`,
  { navigator: true, tag: 'ckpt-notifications' },
);
const has = (h, s) => h.includes(s);
const SAVED = {
  enabled: true,
  format: 'generic',
  events: ['error', 'recovery'],
  url_set: true,
  url_masked: 'https://ntfy.sh/…',
  last_result: { ok: true, at: '2026-01-02T10:00:00Z' },
};
const R = (over = {}, lang = 'es', formOver = {}) => {
  m.i18n.setLocale(lang);
  const saved = { ...SAVED, ...(over.saved || {}) };
  return m.renderToStaticMarkup(
    m.React.createElement(m.NotificationsForm, {
      saved,
      form: { ...m.formFromSaved(saved), ...formOver },
      onForm() {},
      busy: false,
      msg: null,
      testMsg: null,
      serverErr: '',
      onSave() {},
      onTest() {},
      onClear() {},
      ...over,
      ...(over.saved ? { saved } : {}),
    }),
  );
};

test('formulario: etiquetas aprobadas (es y en), URL vacía type=url sin autocompletar y ayuda con la URL enmascarada', { skip }, () => {
  const h = R();
  for (const s of ['Enviar avisos de fallos', 'URL del webhook', 'Formato', 'Avisar de', 'Enviar prueba', 'Guardar', 'Borrar URL guardada'])
    assert.ok(has(h, s), s);
  for (const s of ['Error', 'Conflicto', 'Cancelada', 'Parcial', 'Recuperación', 'JSON genérico (Gotify, Apprise, Discord)', '>ntfy<'])
    assert.ok(has(h, s), s);
  assert.match(h, /<input[^>]*type="url"[^>]*autoComplete="off"|<input[^>]*autocomplete="off"[^>]*type="url"/i);
  assert.ok(!/type="url"[^>]*value="[^"]/.test(h), 'la URL empieza vacía');
  assert.ok(has(h, 'Guardada: https://ntfy.sh/… (vacío = conservar)'));
  assert.equal((h.match(/type="checkbox"(?![^>]*role="switch")/g) || []).length, 5);
  assert.equal((h.match(/<input[^>]*type="checkbox"[^>]*checked/g) || []).length, 3, 'switch + dos eventos marcados');
  const e = R({}, 'en');
  for (const s of [
    'Send failure alerts',
    'Webhook URL',
    'Alert on',
    'Aborted',
    'Recovery',
    'Send test',
    'Saved: https://ntfy.sh/… (empty = keep)',
  ])
    assert.ok(has(e, s), s);
});

test('sin URL guardada: sin ayuda, sin «Borrar URL» y «Enviar prueba» desactivado', { skip }, () => {
  const h = R({ saved: { url_set: false, url_masked: '', last_result: null } });
  assert.ok(!has(h, 'Guardada:') && !has(h, 'Borrar URL guardada'));
  assert.match(h, /<button[^>]*disabled[^>]*>Enviar prueba/);
  assert.ok(has(h, 'Sin envíos todavía'));
  assert.ok(has(R({ saved: { url_set: false, url_masked: '', last_result: null } }, 'en'), 'No sends yet'));
});

test('Guardar desactivado sin cambios; con cambios, activo y la prueba se desactiva con aviso', { skip }, () => {
  const clean = R();
  assert.match(clean, /<button[^>]*disabled[^>]*>Guardar/);
  assert.ok(!/<button[^>]*disabled[^>]*>Enviar prueba/.test(clean));
  const dirty = R({}, 'es', { format: 'ntfy' });
  assert.ok(!/<button[^>]*disabled[^>]*>Guardar/.test(dirty));
  assert.match(dirty, /<button[^>]*disabled[^>]*>Enviar prueba/);
  assert.ok(has(dirty, 'Guarda los cambios antes de enviar la prueba.'));
});

test('último envío: correcto, falló (estado HTTP o tipo) y fecha formateada', { skip }, () => {
  assert.match(R(), /Último envío: correcto · [^<]*2026|Último envío: correcto · [^<]*26/);
  const st = R({
    saved: { last_result: { ok: false, at: '2026-01-02T10:00:00Z', code: 'err.notify.send_failed', params: { status: 500 } } },
  });
  assert.ok(has(st, 'Último envío: falló (no se pudo enviar el aviso (HTTP 500)) · '));
  const ty = R(
    { saved: { last_result: { ok: false, at: '2026-01-02T10:00:00Z', code: 'err.notify.send_failed', params: { type: 'URLError' } } } },
    'en',
  );
  assert.ok(has(ty, 'Last send: failed (could not send the alert (URLError)) · '));
  assert.ok(has(R({}, 'en'), 'Last send: ok · '));
});

test('resultados: región role=status aria-live con el mensaje de guardado y el de la prueba traducidos por su código', { skip }, () => {
  const h = R({
    msg: { kind: 'ok', body: { code: 'notifications.saved', params: {} } },
    testMsg: { kind: 'error', body: { code: 'err.notify.url_missing', params: {} } },
  });
  assert.match(h, /<div role="status" aria-live="polite">.*Avisos guardados.*no hay una URL de aviso guardada.*<\/div>/);
  assert.ok(has(h, 'class="alert error inline"') && has(h, 'class="alert ok inline"'));
  const ok = R({ testMsg: { kind: 'ok', body: { code: 'notifications.testOk', params: {} } } });
  assert.ok(has(ok, 'Prueba enviada'));
});

test('error de URL del servidor asociado al campo (aria-invalid) y botón de borrar enviando danger', { skip }, () => {
  const h = R({ serverErr: { code: 'err.notify.url_invalid', params: {} } });
  assert.ok(has(h, 'aria-invalid="true"') && has(h, 'la URL debe empezar por http:// o https://'));
  assert.ok(has(h, 'class="btn danger"'));
});

test('el panel sin datos todavía no pinta nada (la carga ocurre al montar)', { skip }, () => {
  m.i18n.setLocale('es');
  assert.equal(m.renderToStaticMarkup(m.React.createElement(m.NotificationsPanel)), '');
});

test('cliente: GET, PUT (url null borra) y POST de prueba', { skip }, async () => {
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push([url, opts.method, opts.body]);
    return { ok: true, json: async () => ({ ok: true }) };
  };
  await m.getNotifications();
  await m.putNotifications({ enabled: false, format: 'generic', events: [], url: null });
  await m.testNotification();
  assert.deepEqual(calls, [
    ['/api/notifications', 'GET', undefined],
    ['/api/notifications', 'PUT', JSON.stringify({ enabled: false, format: 'generic', events: [], url: null })],
    ['/api/notifications/test', 'POST', undefined],
  ]);
});
