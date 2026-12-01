// Registro de ejecuciones: el disparador «hook_opened» se muestra como Launcher y el resultado es visible en la fila.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../../test/helpers/bundle.mjs';
import { originOf } from '#src/modules/autosync/lib/runLog.js';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import { RunEntry } from '#src/modules/autosync/components/AutoSyncLog/AutoSyncLog.jsx';
  export { React, renderToStaticMarkup, i18n, RunEntry };`,
  { navigator: true, tag: 'ckpt-runentry' },
);
const has = (h, s) => h.includes(s);

test('registro: hook_opened es Launcher; resultado visible en la fila', { skip }, () => {
  assert.equal(originOf('hook_opened'), 'launcher');
  m.i18n.setLocale('es');
  const e = {
    id: 'x',
    started: '2026-01-01T10:00:00Z',
    duration: 0,
    trigger: 'hook_opened',
    result: 'ok',
    device: 'deck',
    code: 'hook.sync.uploaded',
    params: {},
    message: '',
    games: { a: { name: 'Juego', result: 'ok', code: 'hook.sync.uploaded', params: {}, message: '' } },
  };
  const h = m.renderToStaticMarkup(m.React.createElement(m.RunEntry, { entry: e }));
  assert.ok(has(h, 'origin-launcher') && has(h, 'Subido al hub'), h);
});
