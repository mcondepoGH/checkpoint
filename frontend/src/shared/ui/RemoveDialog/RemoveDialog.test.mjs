// Renderiza RemoveDialog a HTML (react-dom/server) y comprueba textos, orden de botones y variantes.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../test/helpers/bundle.mjs';

const { mod, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import RemoveDialog from '#src/shared/ui/RemoveDialog/RemoveDialog.jsx';
  export { React, renderToStaticMarkup, RemoveDialog };`,
  { tag: 'ckpt-remove', navigator: true },
);
const render = (props) =>
  mod.renderToStaticMarkup(
    mod.React.createElement(mod.RemoveDialog, { title: '¿Eliminar X?', onCancel() {}, onKeep() {}, onTrash() {}, ...props }),
  );

test('con checkpoints: tres botones en orden, Papelera en peligro, texto y ayuda', { skip }, () => {
  const h = render({ count: 3, usedBy: 'Lo usan: A.' });
  assert.match(h, /¿Eliminar X\?/);
  assert.match(h, /Lo usan: A\./);
  assert.match(h, /Tiene 3 checkpoints guardados/);
  assert.match(h, /Cancelar.*Mantenerlos.*btn danger[^>]*>Mover a la papelera/s);
  assert.doesNotMatch(h, /Huérfanos|Qué hacemos/);
  assert.match(h, /Tiene 3 checkpoints guardados\./);
});

test('un checkpoint usa el singular', { skip }, () => {
  assert.match(render({ count: 1 }), /Tiene 1 checkpoint guardado/);
});

test('sin número (error al listar): popup completo sin cifra', { skip }, () => {
  const h = render({ count: null });
  assert.match(h, /Mantenerlos/);
  assert.match(h, /Mover a la papelera/);
  assert.doesNotMatch(h, /Tiene \d|Qué hacemos/);
  assert.match(h, /Tiene checkpoints guardados\./);
});

test('sin checkpoints: solo Cancelar y Eliminar', { skip }, () => {
  const h = render({ count: 0, usedBy: 'Lo usan: A.' });
  assert.match(h, /Cancelar.*Eliminar/s);
  assert.doesNotMatch(h, /Mantenerlos|papelera|checkpoints guardados/);
});
