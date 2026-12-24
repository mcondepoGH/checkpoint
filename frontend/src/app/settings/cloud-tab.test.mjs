// Pestaña «Copias en la nube»: sin datos no pinta «Sin configurar»; con datos, las tarjetas que tocan.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import CloudTab from '#src/app/settings/CloudTab.jsx';
  import { createCloudStore } from '#src/modules/cloud/index.js';
  import { cachedAction, clearViewCache } from '#src/shared/lib/viewCache.js';
  export { React, renderToStaticMarkup, i18n, CloudTab, createCloudStore, cachedAction, clearViewCache };`,
  { navigator: true, tag: 'ckpt-cloud-tab' },
);
const EMPTY = {
  enabled: false,
  endpoint: '',
  region: '',
  bucket: '',
  on_delete: 'delete',
  has_keys: false,
  configured: false,
  status: { state: 'unconfigured', count: 0, size: 0, last_upload: null, done: 0, total: 0, pending: 0, error: null },
};
const SAVED = { ...EMPTY, endpoint: 'https://s3.example.com', bucket: 'copias', has_keys: true, configured: true };
const show = (store) => {
  m.i18n.setLocale('es');
  return m.renderToStaticMarkup(m.React.createElement(m.CloudTab, { active: true, store }));
};
const render = async (state) => {
  m.clearViewCache();
  if (state) await m.cachedAction('cloud', async () => state);
  return show(m.createCloudStore());
};

test('sin respuesta aún: cargando, sin estado ni formulario', { skip }, async () => {
  const h = await render(null);
  assert.ok(h.includes('role="status"'));
  assert.ok(!h.includes('Sin configurar') && !h.includes('<input'));
});

test('sin configurar o activada: estado y conexión; apagada con conexión guardada: sin la conexión', { skip }, async () => {
  for (const state of [EMPTY, { ...SAVED, enabled: true }]) {
    const h = await render(state);
    assert.ok(h.includes('cloud-status-title') && h.includes('cloud-connection-title'));
  }
  const off = await render(SAVED);
  assert.ok(off.includes('cloud-status-title') && !off.includes('cloud-connection-title'));
});

test('«Recuperar de la nube»: con conexión guardada (también apagada), al final; sin conexión, no', { skip }, async () => {
  const has = (h) => h.includes('cloud-recovery-title');
  assert.ok(!has(await render(EMPTY)));
  assert.ok(has(await render(SAVED)));
  const on = await render({ ...SAVED, enabled: true });
  assert.ok(on.indexOf('cloud-recovery-title') > on.indexOf('cloud-delete-title'));
});

test('error de la primera carga: aviso y botón para reintentar', { skip }, async () => {
  m.clearViewCache();
  const store = m.createCloudStore({ getCloud: () => Promise.reject({ code: 'err.cloud.settings_unreadable' }) });
  await store.load();
  const h = show(store);
  assert.ok(h.includes('class="alert error"') && /<button[^>]*>Reintentar ahora<\/button>/.test(h));
  assert.ok(!h.includes('<input'));
});

test('«Al borrar»: solo con conexión guardada y la conexión a la vista', { skip }, async () => {
  const has = (h) => h.includes('Al borrar una copia del hub');
  assert.ok(has(await render({ ...SAVED, enabled: true })));
  assert.ok(!has(await render(EMPTY)) && !has(await render(SAVED)));
});

test('sondeo fallido con el estado cargado: aviso y las tarjetas siguen', { skip }, async () => {
  m.clearViewCache();
  await m.cachedAction('cloud', async () => ({ ...SAVED, enabled: true }));
  const store = m.createCloudStore({ getCloud: () => Promise.reject({ code: 'err.cloud.settings_unreadable' }) });
  await store.load();
  const h = show(store);
  assert.ok(h.includes('class="alert error"') && h.includes('cloud-status-title') && h.includes('cloud-connection-title'));
});

test('con la subpestaña abierta carga y sondea; cerrada, no; al soltarla para', { skip }, () => {
  const real = m.React.useEffect;
  const realSet = globalThis.setInterval;
  const realClear = globalThis.clearInterval;
  const timers = [];
  let effects = [];
  let loads = 0;
  const snap = { state: null, loadError: null, actionError: null, busy: '', settingUp: false };
  const store = { subscribe: () => () => {}, get: () => snap, load: () => (loads += 1) };
  m.React.useEffect = (fn) => effects.push(fn);
  globalThis.setInterval = (fn, ms) => timers.push(ms);
  globalThis.clearInterval = () => timers.pop();
  try {
    for (const active of [false, true]) {
      effects = [];
      m.renderToStaticMarkup(m.React.createElement(m.CloudTab, { active, store }));
      const stops = effects.map((f) => f());
      assert.equal(loads, active ? 1 : 0);
      assert.deepEqual(timers, active ? [30000] : []);
      stops.forEach((stop) => stop?.());
      assert.deepEqual(timers, []);
    }
  } finally {
    m.React.useEffect = real;
    globalThis.setInterval = realSet;
    globalThis.clearInterval = realClear;
  }
});

test('reintentando: la pestaña pasa el estado del almacén a la tarjeta', { skip }, async () => {
  const failed = { ...SAVED, enabled: true, status: { ...SAVED.status, state: 'error' } };
  m.clearViewCache();
  const store = m.createCloudStore({ getCloud: async () => failed, retryCloud: () => new Promise(() => {}) });
  await store.load();
  store.retry();
  assert.match(show(store), /<button[^>]*aria-disabled="true"[^>]*>Reintentando…<\/button>/);
});
