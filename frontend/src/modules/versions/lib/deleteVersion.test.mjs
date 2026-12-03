// Lógica de «mover una versión a la papelera» (sin React): confirmar, cierre protegido y a dónde va el foco.
import test from 'node:test';
import assert from 'node:assert/strict';
import { runDelete, guardClose, nextFocusIndex } from './deleteVersion.js';

const hooks = () => {
  const log = [];
  return {
    log,
    h: {
      setBusy: (b) => log.push(`busy:${b}`),
      setError: (e) => log.push(`error:${e ? e.code || e.message : e}`),
      close: () => log.push('close'),
      reload: () => log.push('reload'),
    },
  };
};
const err = (code) => Object.assign(new Error(code), { code });

test('éxito: cierra y recarga', async () => {
  const { log, h } = hooks();
  await runDelete(async () => ({ ok: true }), h);
  assert.deepEqual(log, ['busy:true', 'error:null', 'close', 'reload', 'busy:false']);
});

test('error: el diálogo sigue abierto con el error y no recarga', async () => {
  const { log, h } = hooks();
  await runDelete(async () => Promise.reject(err('err.versions.move_failed')), h);
  assert.deepEqual(log, ['busy:true', 'error:null', 'error:err.versions.move_failed', 'busy:false']);
});

test('juego ocupado (busy): no cierra', async () => {
  const { log, h } = hooks();
  await runDelete(async () => Promise.reject(err('err.versions.busy')), h);
  assert.ok(!log.includes('close') && log.includes('error:err.versions.busy'));
});

test('404 not_found: ya no existe, cierra y recarga', async () => {
  const { log, h } = hooks();
  await runDelete(async () => Promise.reject(err('err.versions.not_found')), h);
  assert.deepEqual(log, ['busy:true', 'error:null', 'close', 'reload', 'busy:false']);
});

test('guardClose: mientras borra no se cierra (Esc ni clic de fondo)', () => {
  let n = 0;
  const f = () => n++;
  guardClose(true, f)();
  assert.equal(n, 0);
  guardClose(false, f)();
  assert.equal(n, 1);
});

test('foco: la X siguiente, la última si era la última, o ninguna (título)', () => {
  assert.equal(nextFocusIndex(3, 1), 1);
  assert.equal(nextFocusIndex(3, 5), 2);
  assert.equal(nextFocusIndex(0, 0), -1);
});
