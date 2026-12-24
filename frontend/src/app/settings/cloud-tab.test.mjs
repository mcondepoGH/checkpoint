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

test('sin configurar o activada: estado y conexión; apagada con conexión guardada: solo estado', { skip }, async () => {
  for (const state of [EMPTY, { ...SAVED, enabled: true }]) {
    const h = await render(state);
    assert.ok(h.includes('cloud-status-title') && h.includes('cloud-connection-title'));
  }
  const off = await render(SAVED);
  assert.ok(off.includes('cloud-status-title') && !off.includes('cloud-connection-title'));
});

test('error de la primera carga: aviso y botón para reintentar', { skip }, async () => {
  m.clearViewCache();
  const store = m.createCloudStore({ getCloud: () => Promise.reject({ code: 'err.cloud.settings_unreadable' }) });
  await store.load();
  const h = show(store);
  assert.ok(h.includes('class="alert error"') && /<button[^>]*>Reintentar ahora<\/button>/.test(h));
  assert.ok(!h.includes('<input'));
});
