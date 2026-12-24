// Acciones de la tarjeta de conexión sin React: borrado de claves, petición en curso, cancelar y errores.
import test from 'node:test';
import assert from 'node:assert/strict';
import { clearViewCache } from '#src/shared/lib/viewCache.js';
import { cancelChange, formOf, isDirty } from './cloud.js';
import { focusPending, saveConnection, testConnection } from './connection.js';

const EMPTY = { enabled: false, endpoint: '', region: '', bucket: '', has_keys: false, configured: false };
const SAVED = { ...EMPTY, endpoint: 'https://s3.example.com', bucket: 'copias', has_keys: true, configured: true };
const FORM = { ...formOf(EMPTY), endpoint: SAVED.endpoint, bucket: 'copias', access_key: 'id-de-prueba', secret_key: 'valor-de-prueba' };

const spy = () => {
  const log = { busy: [], msg: [], form: [], saved: [] };
  return {
    log,
    deps: {
      onBusy: (v) => log.busy.push(v),
      setMsg: (v) => log.msg.push(v),
      setForm: (v) => log.form.push(v),
      onSaved: (v) => log.saved.push(v),
    },
  };
};

test('guardar: las claves escritas no sobreviven y la petición se marca en curso', async () => {
  clearViewCache();
  const { log, deps } = spy();
  await saveConnection({ ...deps, form: FORM, saved: EMPTY, put: async () => SAVED });
  assert.deepEqual(log.busy, ['save', '']);
  assert.deepEqual(log.form, [formOf(SAVED)]);
  assert.deepEqual(log.saved, [SAVED]);
  assert.equal(log.msg.at(-1).kind, 'ok');
});

test('guardar con error: no se toca el formulario y la petición termina', async () => {
  const { log, deps } = spy();
  const error = { code: 'err.cloud.bad_keys' };
  await saveConnection({ ...deps, form: FORM, saved: EMPTY, put: () => Promise.reject(error) });
  assert.deepEqual(log.busy, ['save', '']);
  assert.deepEqual(log.form, []);
  assert.deepEqual(log.msg.at(-1), { kind: 'error', body: error });
});

test('probar: el éxito queda ligado al formulario probado', async () => {
  const { log, deps } = spy();
  await testConnection({ ...deps, form: FORM, saved: EMPTY, probe: async () => ({ ok: true }) });
  assert.deepEqual(log.busy, ['test', '']);
  assert.equal(log.msg.at(-1).sent, FORM);
});

test('cancelar «Cambiar»: vuelve a «Guardada» y descarta lo escrito', () => {
  const form = { ...formOf(SAVED), change_secret_key: true, secret_key: 'valor-de-prueba' };
  const out = cancelChange(form, 'secret_key');
  assert.deepEqual(out, formOf(SAVED));
  assert.equal(isDirty(out, SAVED), false);
});

test('«Cambiar»: el campo nuevo toma el foco una sola vez, y solo el que se pidió', () => {
  const pending = { current: 'secret_key' };
  const focused = [];
  const el = (name) => ({ focus: () => focused.push(name) });
  focusPending(pending, 'access_key')(el('access_key'));
  focusPending(pending, 'secret_key')(null);
  focusPending(pending, 'secret_key')(el('secret_key'));
  focusPending(pending, 'secret_key')(el('secret_key'));
  assert.deepEqual(focused, ['secret_key']);
});
