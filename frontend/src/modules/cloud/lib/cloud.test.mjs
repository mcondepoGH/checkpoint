// Lógica pura de «Copias en la nube»: estado, qué tarjetas se ven y el formulario de conexión.
import test from 'node:test';
import assert from 'node:assert/strict';
import { afterSave, asksKeys, bodyOf, formOf, isComplete, isDirty, rebase, showsConnection, statusOf } from './cloud.js';

const EMPTY = { enabled: false, endpoint: '', region: '', bucket: '', on_delete: 'delete', has_keys: false, configured: false };
const SAVED = {
  ...EMPTY,
  endpoint: 'https://s3.example.com',
  region: 'eu-1',
  bucket: 'copias',
  has_keys: true,
  configured: true,
};
const ID = 'id-de-prueba';
const HIDDEN = 'valor-de-prueba';

test('statusOf: sin configurar, activada o desactivada', () => {
  assert.equal(statusOf(EMPTY), 'unset');
  assert.equal(statusOf(SAVED), 'off');
  assert.equal(statusOf({ ...SAVED, enabled: true }), 'on');
});

test('showsConnection: sin configurar o activada; apagada con conexión guardada, solo si se está configurando', () => {
  assert.equal(showsConnection(EMPTY), true);
  assert.equal(showsConnection({ ...SAVED, enabled: true }), true);
  assert.equal(showsConnection(SAVED), false);
  assert.equal(showsConnection(SAVED, true), true);
});

test('asksKeys: sin claves guardadas o con otra dirección (barra final, mayúsculas y :443 no la cambian)', () => {
  assert.equal(asksKeys(formOf(EMPTY), EMPTY), true);
  assert.equal(asksKeys(formOf(SAVED), SAVED), false);
  for (const endpoint of [' https://S3.example.com/ ', 'https://s3.example.com:443'])
    assert.equal(asksKeys({ ...formOf(SAVED), endpoint }, SAVED), false, endpoint);
  assert.equal(asksKeys({ ...formOf(SAVED), endpoint: 'https://otro.example.com' }, SAVED), true);
});

test('bodyOf: las claves que no se piden ni se cambian se omiten', () => {
  const form = { ...formOf(SAVED), access_key: ID, secret_key: HIDDEN };
  const base = { endpoint: SAVED.endpoint, region: 'eu-1', bucket: 'copias' };
  assert.deepEqual(bodyOf(form, SAVED), base);
  assert.deepEqual(bodyOf({ ...form, change_secret_key: true }, SAVED), { ...base, secret_key: HIDDEN });
  assert.deepEqual(bodyOf(form, EMPTY), { ...base, access_key: ID, secret_key: HIDDEN });
});

test('isComplete e isDirty', () => {
  assert.equal(isComplete(formOf(SAVED), SAVED), true);
  assert.equal(isDirty(formOf(SAVED), SAVED), false);
  assert.equal(isComplete({ ...formOf(SAVED), bucket: '  ' }, SAVED), false);
  assert.equal(isComplete({ ...formOf(SAVED), change_access_key: true }, SAVED), false);
  assert.equal(isDirty({ ...formOf(SAVED), region: 'us' }, SAVED), true);
  assert.equal(isDirty({ ...formOf(SAVED), change_access_key: true, access_key: ID }, SAVED), true);
  assert.equal(isComplete({ ...formOf(EMPTY), endpoint: 'https://a.example', bucket: 'b', access_key: ID }, EMPTY), false);
});

test('rebase: una respuesta nueva actualiza solo lo que no se ha tocado', () => {
  const form = { ...formOf(SAVED), bucket: 'escrito' };
  const out = rebase(form, SAVED, { ...SAVED, region: 'us', bucket: 'servidor' });
  assert.equal(out.region, 'us');
  assert.equal(out.bucket, 'escrito');
});

test('afterSave: borra las claves enviadas y toma lo guardado; lo escrito después se queda', () => {
  const sent = { ...formOf(EMPTY), endpoint: 'https://S3.example.com/', bucket: 'copias', access_key: ID, secret_key: HIDDEN };
  const done = afterSave(sent, sent, SAVED);
  assert.deepEqual(done, formOf(SAVED));
  const late = afterSave({ ...sent, bucket: 'otro', secret_key: 'nuevo' }, sent, SAVED);
  assert.equal(late.bucket, 'otro');
  assert.equal(late.secret_key, 'nuevo');
  assert.equal(late.access_key, '');
  assert.equal(late.endpoint, SAVED.endpoint);
});
