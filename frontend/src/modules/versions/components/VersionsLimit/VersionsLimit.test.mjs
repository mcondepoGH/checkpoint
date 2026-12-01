// «Versiones guardadas» en General: tarjeta propia con su botón Guardar, que escribe SOLO max_versions sobre la config guardada.
// Render a HTML (esbuild + react-dom/server); la lógica de guardado se prueba con un cliente falso.
import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError } from '#src/shared/lib/api.js';
import { bundle } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import VersionsLimit, { saveVersionsLimit, saveErrorOf } from '#src/modules/versions/components/VersionsLimit/VersionsLimit.jsx';
  import { withSavedVersions, fromConfig, toConfig } from '#src/shared/lib/draft.js';
  export { React, renderToStaticMarkup, i18n, VersionsLimit, saveVersionsLimit, saveErrorOf, withSavedVersions, fromConfig, toConfig };`,
  { navigator: true, tag: 'ckpt-versions' },
);

const CFG = {
  max_versions: 5,
  devices: { 'pc-1a2b3c4d': { name: 'Mi PC', host: '10.0.0.1', user: 'u', os: 'linux', port: 22 } },
  games: {},
};
const LOADED = { version: 'v1', config: CFG };
const R = (el, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(el);
};

test('VersionsLimit: leyenda, campo, pista y botón Guardar (es y en)', { skip }, () => {
  const h = R(m.React.createElement(m.VersionsLimit, { loaded: LOADED, onApplied() {}, onReload() {} }));
  for (const s of ['Versiones guardadas', 'Máx. de versiones por juego', '0 = sin límite', 'value="5"', '>Guardar<'])
    assert.ok(h.includes(s), s);
  assert.match(h, /<button[^>]*disabled=""[^>]*>Guardar</, 'sin cambios: Guardar desactivado');
  const e = R(m.React.createElement(m.VersionsLimit, { loaded: LOADED, onApplied() {}, onReload() {} }), 'en');
  assert.ok(e.includes('Saved versions') || e.includes('Max'), e);
  assert.ok(e.includes('>Save<'), e);
});

test('saveVersionsLimit: guarda solo max_versions sobre la config guardada, con la versión base', { skip }, async () => {
  const calls = [];
  const save = async (config, base) => {
    calls.push([config, base]);
    return { version: 'v2', config };
  };
  const r = await m.saveVersionsLimit(LOADED, '7', save);
  assert.equal(calls.length, 1);
  const [config, base] = calls[0];
  assert.equal(base, 'v1');
  assert.deepEqual(config, { ...m.toConfig(m.fromConfig(CFG)), max_versions: 7 });
  assert.equal(r.version, 'v2');
});

test('saveVersionsLimit: valor fuera de rango no llama a la API', { skip }, async () => {
  let n = 0;
  const save = async () => n++;
  for (const v of ['', '-1', '1001', 'abc', '1.5']) {
    await assert.rejects(m.saveVersionsLimit(LOADED, v, save), (e) => e.code === 'err.config.versions_range', v);
  }
  assert.equal(n, 0);
});

test('saveErrorOf: validación (422), conflicto (409) y otros', { skip }, () => {
  const v = new ApiError(422, 'x', { errors: { max_versions: { code: 'err.config.versions_range', params: { max: 1000 } } } });
  assert.deepEqual(m.saveErrorOf(v), { field: { code: 'err.config.versions_range', params: { max: 1000 } } });
  assert.deepEqual(m.saveErrorOf(new ApiError(422, 'x', {})), { error: { code: 'save.invalid', params: {} } });
  assert.deepEqual(m.saveErrorOf(new ApiError(409, 'x', {})), { conflict: true });
  const other = new ApiError(500, 'boom', null);
  assert.equal(m.saveErrorOf(other).error, other);
});

test('withSavedVersions: cambia solo maxVersions del borrador y conserva sus cambios sin guardar', { skip }, () => {
  const d = { ...m.fromConfig(CFG), games: [{ key: 'g' }], maxVersions: '5' };
  const out = m.withSavedVersions(d, { ...CFG, max_versions: 9 });
  assert.equal(out.maxVersions, '9');
  assert.equal(out.games, d.games);
  assert.equal(out.devices, d.devices);
});
