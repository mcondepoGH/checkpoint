// Lógica pura de los avisos push (sin React): eventos, dispositivo propio y texto del último envío.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEVICE_KEY,
  actionError,
  EVENTS,
  eventsDirty,
  isThisDevice,
  resultErrorText,
  toggleEvent,
} from '#src/modules/notifications/lib/notifications.js';

const t = (k, p) => `${k}|${JSON.stringify(p ?? {})}`;

test('constantes: los cinco eventos del backend y la clave de localStorage', () => {
  assert.deepEqual(EVENTS, ['error', 'conflict', 'aborted', 'partial', 'recovery']);
  assert.equal(DEVICE_KEY, 'checkpoint.pushDeviceId');
});

test('toggleEvent: añade en el orden del catálogo y quita', () => {
  assert.deepEqual(toggleEvent(['recovery'], 'error', true), ['error', 'recovery']);
  assert.deepEqual(toggleEvent(['error', 'recovery'], 'error', false), ['recovery']);
  assert.deepEqual(toggleEvent(['error'], 'error', true), ['error']);
});

test('eventsDirty: compara con lo guardado sin importar el orden', () => {
  const saved = { events: ['error', 'recovery'] };
  assert.equal(eventsDirty(['error', 'recovery'], saved), false);
  assert.equal(eventsDirty(['recovery', 'error'], saved), false);
  assert.equal(eventsDirty(['error'], saved), true);
  assert.equal(eventsDirty(['error'], null), false);
});

test('isThisDevice: mismo id guardado Y suscripción del navegador', () => {
  assert.equal(isThisDevice({ id: 'a' }, 'a', true), true);
  assert.equal(isThisDevice({ id: 'a' }, 'a', false), false);
  assert.equal(isThisDevice({ id: 'a' }, 'b', true), false);
  assert.equal(isThisDevice({ id: 'a' }, '', true), false);
});

test('resultErrorText: estado HTTP, tipo, sin dispositivos y caducados', () => {
  assert.equal(resultErrorText({ error: { status: 503 } }, t), 'HTTP 503');
  assert.equal(resultErrorText({ error: { type: 'ConnectionError' } }, t), 'ConnectionError');
  assert.equal(resultErrorText({ error: { type: 'no_devices' } }, t), 'err.notify.no_devices|{}');
  assert.equal(resultErrorText({ error: { type: 'gone' } }, t), 'err.notify.device_missing|{}');
  assert.equal(resultErrorText({}, t), '?');
});

test('actionError: el permiso denegado no genera mensaje (no se duplica el texto de «denied»); el resto, sí', () => {
  assert.equal(actionError(new Error('permission_denied')), null);
  const e = Object.assign(new Error('x'), { code: 'err.notify.too_many' });
  assert.deepEqual(actionError(e), { kind: 'error', body: e });
});
