// Selector de dispositivo con la etiqueta dentro: render a HTML (roles y aria), teclado (lógica pura) y su uso en LauncherBlock.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import DeviceSelect from '#src/modules/launchers/components/DeviceSelect/DeviceSelect.jsx';
  import { deviceKeyAction } from '#src/modules/launchers/lib/deviceSelectKeys.js';
  import LauncherBlock from '#src/modules/launchers/components/LauncherBlock/LauncherBlock.jsx';
  export { React, renderToStaticMarkup, i18n, DeviceSelect, deviceKeyAction, LauncherBlock };`,
  { navigator: true, tag: 'ckpt-devsel' },
);
const OPTS = [
  { value: 'a', label: 'Mi PC', tag: 'SSH' },
  { value: 'b', label: 'Sobremesa', tag: 'Cliente' },
  { value: 'c', label: 'Portátil', tag: 'Local' },
];
const R = (props) =>
  m.renderToStaticMarkup(m.React.createElement(m.DeviceSelect, { id: 'dev', options: OPTS, value: 'b', onChange() {}, ...props }));

test('DeviceSelect cerrado: botón con aria-haspopup=listbox, nombre y etiqueta dentro, sin lista', { skip }, () => {
  const h = R();
  assert.match(h, /<button[^>]*id="dev"[^>]*aria-haspopup="listbox"[^>]*aria-expanded="false"/);
  assert.ok(h.includes('Sobremesa') && h.includes('>Cliente<'));
  assert.ok(!h.includes('role="listbox"') && !h.includes('Mi PC'));
  assert.ok(h.includes('<svg'), 'chevron');
});

test('DeviceSelect abierto: listbox con una opción por dispositivo (nombre + etiqueta) y aria-selected en la elegida', { skip }, () => {
  const h = R({ open: true });
  assert.match(h, /aria-expanded="true"[^>]*aria-controls="dev-list"|aria-controls="dev-list"[^>]*aria-expanded="true"/);
  assert.match(h, /<ul[^>]*id="dev-list"[^>]*role="listbox"|<ul[^>]*role="listbox"[^>]*id="dev-list"/);
  const opts = [...h.matchAll(/<li[^>]*role="option"[^>]*>/g)].map((x) => x[0]);
  assert.equal(opts.length, 3);
  assert.deepEqual(
    opts.map((o) => /aria-selected="true"/.test(o)),
    [false, true, false],
  );
  for (const [n, t] of [
    ['Mi PC', 'SSH'],
    ['Sobremesa', 'Cliente'],
    ['Portátil', 'Local'],
  ])
    assert.ok(h.includes(n) && h.includes(`>${t}<`));
});

test('deviceKeyAction: abrir, mover, Home/End, elegir, Esc y Tab', () => {
  const k = (key, open, active = 1, count = 3) => m.deviceKeyAction(key, { open, active, count });
  for (const key of ['Enter', ' ', 'ArrowDown', 'ArrowUp']) assert.deepEqual(k(key, false), { type: 'open', prevent: true }, key);
  assert.deepEqual(k('ArrowDown', true), { type: 'move', active: 2, prevent: true });
  assert.deepEqual(k('ArrowDown', true, 2), { type: 'move', active: 2, prevent: true });
  assert.deepEqual(k('ArrowUp', true), { type: 'move', active: 0, prevent: true });
  assert.deepEqual(k('ArrowUp', true, 0), { type: 'move', active: 0, prevent: true });
  assert.deepEqual(k('Home', true), { type: 'move', active: 0, prevent: true });
  assert.deepEqual(k('End', true), { type: 'move', active: 2, prevent: true });
  for (const key of ['Enter', ' ']) assert.deepEqual(k(key, true), { type: 'pick', active: 1, prevent: true }, key);
  assert.deepEqual(k('Escape', true), { type: 'close', focus: true, prevent: true });
  assert.deepEqual(k('Tab', true), { type: 'close', focus: false, prevent: false });
  assert.equal(k('a', true).type, 'none');
  assert.equal(k('Escape', false).type, 'none');
});

test('LauncherBlock: el dispositivo usa DeviceSelect y la etiqueta ya no va duplicada fuera', { skip }, () => {
  m.i18n.setLocale('es');
  const devs = [
    { id: 'mi-pc', name: 'Mi PC' },
    { id: 'sobremesa', name: 'Sobremesa', http: true, agent: 'client' },
  ];
  const h = m.renderToStaticMarkup(
    m.React.createElement(m.LauncherBlock, {
      games: [{ sel: 'j', id: 'j', name: 'Juego', process: 'j.exe', devices: devs }],
      active: true,
      initial: { loaded: true, key: 'ck_x' },
      defaultHub: 'http://hub.example.lan:8088',
    }),
  );
  assert.match(h, /<button[^>]*aria-haspopup="listbox"[^>]*>[\s\S]*?Mi PC[\s\S]*?>SSH</);
  assert.equal((h.match(/>SSH</g) || []).length, 1, 'etiqueta SSH solo dentro del selector');
  assert.match(h, /<label[^>]*for="([^"]+)"[^>]*>Dispositivo<\/label>[\s\S]*?<button[^>]*id="\1"/);
  assert.ok(h.includes('<select'), 'el selector de juego sigue nativo');
  assert.equal((h.match(/<select/g) || []).length, 1);
});

test('DeviceSelect: altura táctil de 44 px, tokens de tipografía y sin animaciones', () => {
  const scss = readSrc('modules', 'launchers', 'components', 'DeviceSelect', '_device-select.scss');
  assert.match(scss, /min-height: 44px/);
  assert.doesNotMatch(scss, /font-size: *[\d.]/);
  assert.match(scss, /font-size: v\.\$fs-/);
});
