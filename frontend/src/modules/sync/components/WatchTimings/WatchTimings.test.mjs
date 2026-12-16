// «Vigilancia de cierre» en General: render a HTML (esbuild + react-dom/server) y clasificación de fallos de guardado.
import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError } from '#src/shared/lib/api.js';
import { bundle } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import WatchTimings, { saveErrorOf } from '#src/modules/sync/components/WatchTimings/WatchTimings.jsx';
  export { React, renderToStaticMarkup, i18n, WatchTimings, saveErrorOf };`,
  { navigator: true, tag: 'ckpt-watch-timings' },
);

const LOADED = {
  version: 'v1',
  config: { max_versions: 5, watch_first_seen: 300, devices: {}, games: {} },
  watch_defaults: { poll: 15, settle: 3, first_seen: 600, misses: 2 },
};
const R = (lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(m.WatchTimings, { loaded: LOADED, onApplied() {}, onReload() {} }));
};

test('WatchTimings: título, campos, placeholder por defecto (first_seen en min) y valor guardado', { skip }, () => {
  const h = R();
  for (const s of [
    'Vigilancia de cierre',
    'Intervalo de sondeo (s)',
    'por defecto: 15',
    'por defecto: 10',
    'value="5"',
    'Los cambios valen',
    '>Guardar<',
  ])
    assert.ok(h.includes(s), s);
  assert.match(h, /<button[^>]*disabled=""[^>]*>Guardar</, 'sin cambios: Guardar desactivado');
  assert.ok(R('en').includes('default: 15'));
});

test('saveErrorOf: 422 por campo, 409 conflicto, otro error', { skip }, () => {
  const err = { code: 'err.config.watch_range', params: { min: 60, max: 1800 } };
  const e422 = new ApiError(422, 'x', { errors: { watch_first_seen: err } });
  assert.deepEqual(m.saveErrorOf(e422), { errors: { first_seen: err } });
  assert.deepEqual(m.saveErrorOf(new ApiError(409, 'x', {})), { conflict: true });
  assert.ok(m.saveErrorOf(new ApiError(500, 'x', {})).error);
});
