// Diálogo «Añadir dispositivo» renderizado a HTML en cada fase.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../../test/helpers/bundle.mjs';

const { mod, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import AddDeviceDialog from '#src/modules/library/components/AddDeviceDialog/AddDeviceDialog.jsx';
  export { React, renderToStaticMarkup, AddDeviceDialog };`,
  { tag: 'ckpt-adddev' },
);

const html = (initial) =>
  mod.renderToStaticMarkup(
    mod.React.createElement(mod.AddDeviceDialog, {
      onClose() {},
      onManual() {},
      dirty: false,
      onReload() {},
      hub: 'http://hub:8000',
      initial,
    }),
  );

test('elegir: dos opciones con etiqueta', { skip }, () => {
  const h = html({ phase: 'choose' });
  assert.ok(h.includes('role="dialog"'));
  assert.ok(h.includes('Equipo con el cliente'));
  assert.ok(h.includes('SSH o carpeta local'));
  assert.ok(h.includes('type="radio"'));
});

test('formulario: nombre y Generar comando', { skip }, () => {
  const h = html({ phase: 'form' });
  assert.ok(h.includes('Nombre del equipo'));
  assert.ok(h.includes('Generar comando'));
  assert.ok(h.includes('<form'), 'Intro en el nombre genera el comando');
});

test('esperando: comando, cuenta atrás y estado', { skip }, () => {
  const h = html({ phase: 'waiting', id: 'i1', token: 'tk_1', name: 'PC', left: 600 });
  assert.ok(h.includes('checkpoint-client link http://hub:8000 --token tk_1'));
  assert.ok(h.includes('10:00'));
  assert.ok(h.includes('Esperando al equipo'));
  assert.ok(h.includes('aria-live="polite"'));
  assert.ok(h.includes('Cómo instalarlo'));
});

test('vinculado y caducado', { skip }, () => {
  const l = html({ phase: 'linked', name: 'PC' });
  assert.ok(l.includes('PC vinculado.'));
  assert.ok(!l.includes('--token'));
  const e = html({ phase: 'expired', name: 'PC' });
  assert.ok(e.includes('El comando ha caducado. Genera otro.'));
  assert.ok(e.includes('Generar comando'));
});
