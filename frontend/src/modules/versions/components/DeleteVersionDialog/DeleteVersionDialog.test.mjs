// Diálogo de confirmación para mover una versión a la papelera: título, texto con nº de orígenes y días, botones y errores.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import DeleteVersionDialog from '#src/modules/versions/components/DeleteVersionDialog/DeleteVersionDialog.jsx';
  export { React, renderToStaticMarkup, i18n, DeleteVersionDialog };`,
  { navigator: true, tag: 'ckpt-delete-version' },
);
const render = (props, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(
    m.React.createElement(m.DeleteVersionDialog, {
      version: '2026-01-01_090000',
      count: 3,
      days: 30,
      onConfirm() {},
      onCancel() {},
      ...props,
    }),
  );
};

test('título, texto con orígenes y días, y los dos botones', { skip }, () => {
  const h = render({});
  assert.ok(h.includes('role="dialog"'));
  assert.ok(h.includes('¿Eliminar la versión 2026-01-01_090000?'));
  assert.ok(h.includes('todos sus orígenes (3)') && h.includes('durante 30 días'));
  assert.ok(h.includes('Ajustes generales') && h.includes('Papelera'));
  assert.ok(h.includes('Cancelar') && h.includes('Mover a la papelera'));
  assert.ok(h.includes('btn danger'), 'confirmar en rojo');
});

test('Cancelar va antes que el botón destructivo (como el resto de diálogos)', { skip }, () => {
  const h = render({});
  assert.ok(h.indexOf('Cancelar') < h.indexOf('Mover a la papelera'));
});

test('sin días (no se pudieron conocer) el texto no los inventa', { skip }, () => {
  const h = render({ days: null });
  assert.ok(h.includes('todos sus orígenes (3)') && !h.includes('días') && !h.includes('undefined'));
  assert.ok(render({ days: null }, 'en').includes('all its origins (3)'));
});

test('mientras mueve, los botones van deshabilitados', { skip }, () => {
  const h = render({ busy: true });
  assert.equal((h.match(/disabled=""/g) || []).length, 2);
  assert.ok(!render({}).includes('disabled'));
});

test('error: Alert con el texto del error', { skip }, () => {
  const h = render({ error: { code: 'err.versions.not_found', params: {} } });
  assert.ok(h.includes('alert') && h.includes('esa versión ya no existe'));
  assert.ok(!render({}).includes('alert'));
});

test('en inglés', { skip }, () => {
  const h = render({}, 'en');
  assert.ok(h.includes('Delete version 2026-01-01_090000?') && h.includes('for 30 days') && h.includes('Move to trash'));
});
