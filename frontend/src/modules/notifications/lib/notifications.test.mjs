// Lógica pura de los avisos por webhook (sin React): carga del formulario, carga útil del PUT, aviso http y texto del último envío.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  EVENTS,
  FORMATS,
  buildPayload,
  formFromSaved,
  isDirty,
  resultErrorKey,
  resultBody,
  resultErrorText,
  toggleEvent,
} from '#src/modules/notifications/lib/notifications.js';

const SAVED = {
  enabled: true,
  format: 'ntfy',
  events: ['error', 'recovery'],
  url_set: true,
  url_masked: 'http://host/…',
  last_result: null,
};

test('constantes: los cinco eventos y los dos formatos del backend', () => {
  assert.deepEqual(EVENTS, ['error', 'conflict', 'aborted', 'partial', 'recovery']);
  assert.deepEqual(FORMATS, ['generic', 'ntfy']);
});

test('formFromSaved: URL siempre vacía y copia de los eventos', () => {
  const f = formFromSaved(SAVED);
  assert.deepEqual(f, { enabled: true, format: 'ntfy', events: ['error', 'recovery'], url: '' });
  assert.notEqual(f.events, SAVED.events);
  assert.deepEqual(formFromSaved({ ...SAVED, enabled: undefined, format: undefined, events: undefined }), {
    enabled: false,
    format: 'generic',
    events: [],
    url: '',
  });
});

test('isDirty: compara con lo guardado, sin importar el orden de los eventos; escribir una URL cuenta', () => {
  assert.equal(isDirty(formFromSaved(SAVED), SAVED), false);
  assert.equal(isDirty({ ...formFromSaved(SAVED), events: ['recovery', 'error'] }, SAVED), false);
  assert.equal(isDirty({ ...formFromSaved(SAVED), enabled: false }, SAVED), true);
  assert.equal(isDirty({ ...formFromSaved(SAVED), format: 'generic' }, SAVED), true);
  assert.equal(isDirty({ ...formFromSaved(SAVED), events: ['error'] }, SAVED), true);
  assert.equal(isDirty({ ...formFromSaved(SAVED), url: 'https://x.y' }, SAVED), true);
  assert.equal(isDirty({ ...formFromSaved(SAVED), url: '   ' }, SAVED), false);
  assert.equal(isDirty(formFromSaved(SAVED), null), false);
});

test('toggleEvent: añade en el orden del catálogo y quita', () => {
  assert.deepEqual(toggleEvent(['recovery'], 'error', true), ['error', 'recovery']);
  assert.deepEqual(toggleEvent(['error', 'recovery'], 'error', false), ['recovery']);
  assert.deepEqual(toggleEvent(['error'], 'error', true), ['error']);
});

test('buildPayload: url vacía no se envía (conserva); escrita se recorta; clearUrl envía null y desactiva', () => {
  const f = { enabled: true, format: 'generic', events: ['partial', 'error'], url: '' };
  assert.deepEqual(buildPayload(f), { enabled: true, format: 'generic', events: ['error', 'partial'] });
  assert.deepEqual(buildPayload({ ...f, url: '  https://h/x  ' }), {
    enabled: true,
    format: 'generic',
    events: ['error', 'partial'],
    url: 'https://h/x',
  });
  assert.deepEqual(buildPayload({ ...f, url: 'https://h/x' }, { clearUrl: true }), {
    enabled: false,
    format: 'generic',
    events: ['error', 'partial'],
    url: null,
  });
});

test('resultErrorKey: send_failed distingue estado HTTP y tipo de fallo', () => {
  assert.equal(resultErrorKey({ code: 'err.notify.send_failed', params: { status: 404 } }), 'notifications.fail.status');
  assert.equal(resultErrorKey({ code: 'err.notify.send_failed', params: { type: 'URLError' } }), 'notifications.fail.type');
  assert.equal(resultErrorKey({ code: 'err.notify.send_failed', params: {} }), null);
  assert.equal(resultErrorKey({ code: 'err.notify.url_missing' }), null);
});

test('resultErrorText: texto con estado/tipo o el del catálogo', () => {
  const t = (k, p) => `${k}|${JSON.stringify(p ?? {})}`;
  assert.equal(resultErrorText({ code: 'err.notify.send_failed', params: { status: 500 } }, t), 'notifications.fail.status|{"status":500}');
  assert.equal(resultErrorText({ code: 'err.notify.send_failed', params: {} }, t), 'err.notify.send_failed|{}');
});

test('resultBody: clave específica de send_failed o el propio código', () => {
  assert.deepEqual(resultBody({ ok: false, code: 'err.notify.send_failed', params: { status: 404 } }), {
    code: 'notifications.fail.status',
    params: { status: 404 },
  });
  assert.deepEqual(resultBody({ ok: false, code: 'err.notify.url_missing' }), { code: 'err.notify.url_missing', params: {} });
});
