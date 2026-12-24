// Tarjeta «Al borrar una copia del hub»: render a HTML sin DOM, guardado y cliente de la API.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../../test/helpers/bundle.mjs';
import { byText, findAll } from '../../../../../test/helpers/tree.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import CloudDeletePolicy, { DeletePolicyForm } from '#src/modules/cloud/components/CloudDeletePolicy/CloudDeletePolicy.jsx';
  import { savePolicy } from '#src/modules/cloud/lib/policy.js';
  import { putOnDelete } from '#src/modules/cloud/api/cloud.js';
  import { clearViewCache } from '#src/shared/lib/viewCache.js';
  export { React, renderToStaticMarkup, i18n, CloudDeletePolicy, DeletePolicyForm, savePolicy, putOnDelete, clearViewCache };`,
  { navigator: true, tag: 'ckpt-cloud-policy' },
);
const render = (type, props, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(type, props));
};
const card = (props = {}, lang = 'es') =>
  render(m.DeletePolicyForm, { saved: 'delete', value: 'delete', busy: '', onChange() {}, onSave() {}, ...props }, lang);
const save = (h) => /<button[^>]*>(Guardar|Guardando…|Save|Saving…)<\/button>/.exec(h)?.[0];
// Desactivado sin `disabled` nativo: el control conserva el foco.
const off = (tag) => tag.includes('aria-disabled="true"') && !/ disabled=/.test(tag);
// Llama al formulario como función dentro de un render, para alcanzar sus manejadores.
const treeOf = (props) => {
  let tree;
  const Probe = () => {
    tree = m.DeletePolicyForm({ saved: 'delete', value: 'delete', busy: '', onChange() {}, onSave() {}, ...props });
    return null;
  };
  render(Probe, {});
  return tree;
};

test('textos aprobados en es y en, y las dos opciones', { skip }, () => {
  const h = card();
  for (const s of [
    'Al borrar una copia del hub',
    'Borrarla también de la nube',
    'Conservarla en la nube',
    'Las copias de la papelera siguen en la nube hasta que se vacía.',
  ])
    assert.ok(h.includes(s), s);
  assert.match(h, /<option value="delete" selected="">/);
  assert.match(h, /<option value="keep">/);
  const e = card({}, 'en');
  for (const s of [
    'When a copy is deleted from the hub',
    'Delete it from the cloud too',
    'Keep it in the cloud',
    'Copies in the trash stay in the cloud until it is emptied.',
  ])
    assert.ok(e.includes(s), s);
});

test('grupo con nombre, desplegable con nombre y nota, región de estado siempre montada', { skip }, () => {
  const h = card();
  const title = /<section class="card cloud-delete-policy" aria-labelledby="([^"]+)"><h3 id="\1">Al borrar una copia del hub<\/h3>/.exec(
    h,
  )?.[1];
  assert.ok(title, 'sección con su h3, como las demás tarjetas');
  const select = /<select[^>]*>/.exec(h)[0];
  assert.ok(select.includes(`aria-labelledby="${title}"`));
  const note = /aria-describedby="([^"]+)"/.exec(select)[1];
  assert.ok(h.includes(`id="${note}"`));
  assert.match(h, /<div role="status" aria-live="polite"><\/div>/);
});

test('sin cambios no se guarda; con otra opción, sí; elegir avisa del valor', { skip }, () => {
  assert.ok(off(save(card())));
  assert.doesNotMatch(save(card({ value: 'keep' })), /disabled/);
  const seen = [];
  const tree = treeOf({ value: 'keep', onChange: (v) => seen.push(v), onSave: () => seen.push('guardar') });
  findAll(tree, (n) => n.props?.options)[0].props.onChange({ target: { value: 'delete' } });
  byText(tree, 'Guardar').props.onClick();
  assert.deepEqual(seen, ['delete', 'guardar']);
});

test('mientras se guarda: bloqueado y anunciado; con otra petición en curso, también bloqueado', { skip }, () => {
  const saving = card({ value: 'keep', busy: 'policy' });
  assert.ok(off(/<select[^>]*>/.exec(saving)[0]));
  assert.ok(off(save(saving)) && save(saving).includes('Guardando…'));
  assert.match(saving, /<div role="status" aria-live="polite"><span class="sr-only">Guardando…<\/span><\/div>/);
  const other = card({ value: 'keep', busy: 'toggle' });
  assert.ok(off(/<select[^>]*>/.exec(other)[0]));
  assert.ok(off(save(other)) && save(other).includes('Guardar'));
});

test('desactivado, ni el botón ni el desplegable envían nada', { skip }, () => {
  const seen = [];
  for (const over of [{}, { value: 'keep', busy: 'toggle' }]) {
    const tree = treeOf({ ...over, onChange: () => seen.push('elegir'), onSave: () => seen.push('guardar') });
    byText(tree, 'Guardar').props.onClick();
    if (over.busy) findAll(tree, (n) => n.props?.options)[0].props.onChange({ target: { value: 'delete' } });
  }
  assert.deepEqual(seen, []);
});

test('el error se muestra en la región de estado', { skip }, () => {
  const h = card({ error: { code: 'err.cloud.body_invalid', params: {} } });
  assert.match(h, /<div role="status" aria-live="polite"><div class="alert error"/);
});

test('el contenedor muestra el valor guardado', { skip }, () => {
  const h = render(m.CloudDeletePolicy, { saved: 'keep', busy: '', onBusy() {}, onSaved() {}, onError() {}, onFail() {} });
  assert.match(h, /<option value="keep" selected="">/);
});

const run = async (put) => {
  m.clearViewCache();
  const seen = { busy: [], saved: [], msg: [], choice: [], reread: [] };
  await m.savePolicy({
    choice: 'keep',
    put,
    onBusy: (b) => seen.busy.push(b),
    onSaved: (s) => seen.saved.push(s),
    setMsg: (x) => seen.msg.push(x),
    setChoice: (c) => seen.choice.push(c),
    reload: async () => seen.reread.push(seen.busy.at(-1)),
  });
  return seen;
};

test('guardar: marca la petición, entrega el estado nuevo y suelta la elección', { skip }, async () => {
  const sent = [];
  const seen = await run(async (v) => (sent.push(v), { on_delete: v }));
  assert.deepEqual(sent, ['keep']);
  assert.deepEqual(seen.busy, ['policy', '']);
  assert.deepEqual(seen.saved, [{ on_delete: 'keep' }]);
  assert.deepEqual(seen.choice, [null]);
  assert.deepEqual(seen.reread, []);
});

test('si falla: muestra el error y vuelve al valor real', { skip }, async () => {
  const seen = await run(async () => {
    throw { code: 'err.cloud.body_invalid' };
  });
  assert.deepEqual(seen.saved, []);
  assert.equal(seen.msg.at(-1).body.code, 'err.cloud.body_invalid');
  assert.deepEqual(seen.choice, [null]);
  assert.deepEqual(seen.reread, ['policy'], 'relee con la petición aún marcada');
  assert.deepEqual(seen.busy, ['policy', '']);
});

test('cliente: PUT on_delete', { skip }, async () => {
  const calls = [];
  globalThis.fetch = async (url, opts) => (calls.push([url, opts.method, opts.body]), { ok: true, json: async () => ({}) });
  await m.putOnDelete('keep');
  assert.deepEqual(calls, [['/api/cloud/on-delete', 'PUT', JSON.stringify({ on_delete: 'keep' })]]);
});
