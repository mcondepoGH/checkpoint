// Tarjetas de «Copias en la nube» (estado y conexión): render a HTML sin DOM, y cliente de la API.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from '../../../../../test/helpers/bundle.mjs';
import { byText, findAll } from '../../../../../test/helpers/tree.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import CloudConnection, { ConnectionForm } from '#src/modules/cloud/components/CloudConnection/CloudConnection.jsx';
  import CloudStatus from '#src/modules/cloud/components/CloudStatus/CloudStatus.jsx';
  import { formOf } from '#src/modules/cloud/lib/cloud.js';
  import { getCloud, testCloud, putConnection, putEnabled, retryCloud } from '#src/modules/cloud/api/cloud.js';
  export { React, renderToStaticMarkup, i18n, CloudConnection, ConnectionForm, CloudStatus, formOf, getCloud, testCloud, putConnection, putEnabled, retryCloud };`,
  { navigator: true, tag: 'ckpt-cloud' },
);
const has = (h, s) => h.includes(s);
const EMPTY = { enabled: false, endpoint: '', region: '', bucket: '', on_delete: 'delete', has_keys: false, configured: false };
const SAVED = { ...EMPTY, endpoint: 'https://s3.example.com', bucket: 'copias', has_keys: true, configured: true };
const render = (type, props, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(type, props));
};
const form = (saved, over = {}, props = {}, lang = 'es') =>
  render(m.ConnectionForm, { saved, form: { ...m.formOf(saved), ...over }, onForm() {}, onTest() {}, onSave() {}, ...props }, lang);
const status = (state, props = {}, lang = 'es') => render(m.CloudStatus, { state, onToggle() {}, ...props }, lang);
const button = (h, label) => new RegExp(`<button[^>]*>${label}</button>`).exec(h)?.[0];
// Desactivado sin `disabled` nativo: el control conserva el foco.
const inert = (tag) => tag.includes('aria-disabled="true"') && !/ disabled=/.test(tag);

test('conexión sin configurar: textos aprobados, campos de claves vacíos y botones desactivados', { skip }, () => {
  const h = form(EMPTY);
  for (const s of [
    'Conexión',
    'Dirección del servicio',
    'Región',
    'Contenedor (bucket)',
    'Clave de acceso',
    'Clave secreta',
    'Se guardan cifradas y no se vuelven a mostrar.',
    'Las copias se suben sin cifrado propio: quien tenga acceso al contenedor podrá leerlas.',
  ])
    assert.ok(has(h, s), s);
  assert.match(h, /<input(?=[^>]*type="password")(?=[^>]*autoComplete="new-password")[^>]*>/i);
  assert.ok(!has(h, 'Guardada'));
  assert.ok(inert(button(h, 'Probar conexión')) && inert(button(h, 'Guardar')));
  const e = form(EMPTY, {}, {}, 'en');
  for (const s of ['Service address', 'Bucket', 'Access key', 'Secret key', 'Test connection']) assert.ok(has(e, s), s);
});

test('con claves guardadas: «Guardada [Cambiar]»; otra dirección vuelve a pedir ambas', { skip }, () => {
  const h = form(SAVED);
  assert.equal((h.match(/Guardada/g) || []).length, 2);
  assert.equal((h.match(/>Cambiar</g) || []).length, 2);
  assert.ok(!has(h, 'type="password"'));
  assert.ok(!/disabled/.test(button(h, 'Probar conexión')) && /disabled/.test(button(h, 'Guardar')), 'sin cambios');
  const moved = form(SAVED, { endpoint: 'https://otro.example.com' });
  assert.ok(!has(moved, 'Guardada') && has(moved, 'type="password"'));
  const one = form(SAVED, { change_secret_key: true });
  assert.ok(has(one, 'type="password"'));
  assert.equal((one.match(/>Cambiar</g) || []).length, 1);
});

test('«Cambiar» se puede cancelar, salvo si las claves las obliga la dirección', { skip }, () => {
  assert.ok(button(form(SAVED, { change_secret_key: true }), 'Cancelar'));
  assert.ok(!button(form(SAVED, { endpoint: 'https://otro.example.com' }), 'Cancelar'));
});

test('mientras se guarda, los campos quedan desactivados; al probar, no', { skip }, () => {
  const inputs = (h) => h.match(/<input[^>]*>/g);
  const locked = (i) => / readonly=""/i.test(i) && !/ disabled=/.test(i);
  assert.ok(inputs(form(EMPTY, {}, { busy: 'save' })).every(locked), 'solo lectura: el campo conserva el foco');
  assert.ok(inputs(form(EMPTY, {}, { busy: 'test' })).every((i) => !/ (readonly|disabled)=/i.test(i)));
  assert.ok(inert(button(form(SAVED, {}, { busy: 'save' }), 'Cambiar')));
  assert.ok(inert(button(form(SAVED, { change_secret_key: true }, { busy: 'save' }), 'Cancelar')));
});

test('durante la petición: botones desactivados y con texto de espera', { skip }, () => {
  const testing = form(SAVED, { region: 'x' }, { busy: 'test' });
  assert.ok(inert(button(testing, 'Probando…')));
  assert.ok(inert(button(testing, 'Guardar')));
  const saving = form(SAVED, { region: 'x' }, { busy: 'save' });
  assert.ok(inert(button(saving, 'Guardando…')));
  assert.ok(inert(button(saving, 'Probar conexión')));
});

test('resultado junto al formulario: éxito y error por código', { skip }, () => {
  const ok = form(SAVED, {}, { msg: { kind: 'ok', body: { code: 'cloud.ok', params: {} } } });
  assert.match(ok, /<div role="status" aria-live="polite">.*La conexión funciona\..*<\/div>/);
  const bad = form(SAVED, {}, { msg: { kind: 'error', body: { code: 'err.cloud.bad_keys', params: {} } } });
  assert.ok(has(bad, 'El servicio rechaza las claves.') && has(bad, 'class="alert error'));
});

const STATUS = {
  state: 'idle',
  count: 142,
  size: 3_328_000_000,
  last_upload: '2026-12-23T15:20:00Z',
  done: 0,
  total: 0,
  pending: 0,
  error: null,
};
const on = (over = {}) => ({ ...SAVED, enabled: true, status: { ...STATUS, ...over } });
const off = (over = {}) => ({ ...SAVED, status: { ...STATUS, state: 'off', ...over } });
const NONE = { ...EMPTY, status: { ...STATUS, state: 'unconfigured', count: 0, size: 0, last_upload: null } };

test('estado: insignia, interruptor y aviso al desactivarla', { skip }, () => {
  const unset = status(NONE);
  assert.ok(has(unset, 'Sin configurar') && has(unset, 'Guarda además cada copia y la partida actual'));
  assert.ok(has(unset, 'Al desactivarla se dejan de subir copias. Las que ya están en la nube no se borran.'));
  assert.match(unset, /<input(?=[^>]*role="switch")(?=[^>]*disabled="")[^>]*>/);
  assert.ok(!has(unset, 'Última subida'));
  const stopped = status(off());
  assert.ok(has(stopped, 'Desactivada') && !has(stopped, 'Sin configurar') && !/<input[^>]*disabled/.test(stopped));
  assert.ok(has(stopped, '142 copias'), 'apagada: los recuentos siguen siendo los de la nube');
  const up = status(on());
  assert.ok(has(up, 'class="badge ok"') && has(up, 'Al día') && /<input[^>]*checked=""/.test(up));
  assert.ok(inert(/<input[^>]*>/.exec(status(off(), { busy: true }))[0]), 'interruptor ocupado');
  assert.ok(has(status(off(), { error: { code: 'err.cloud.not_configured' } }), 'class="alert error"'));
});

test('estado al día: recuento, tamaño y última subida según el idioma', { skip }, () => {
  const when = (l) => new Date(STATUS.last_upload).toLocaleString(l);
  assert.ok(has(status(on()), `142 copias · 3,1 GB · Última subida: ${when('es')}`));
  assert.ok(has(status(on(), {}, 'en'), `142 copies · 3.1 GB · Last upload: ${when('en')}`));
  assert.ok(has(status(on({ count: 1, size: 10 })), '1 copia · 10 B'));
  assert.ok(!has(status(on({ count: 0, size: 0, last_upload: null })), 'Última subida'));
});

test('subiendo: progreso; comparando (total 0) sin «0 de 0»', { skip }, () => {
  const h = status(on({ state: 'uploading', done: 3, total: 8, pending: 5 }));
  assert.ok(has(h, 'Subiendo</span>') && has(h, 'class="badge running"') && has(h, 'Subiendo 3 de 8 copias…'));
  assert.ok(!has(h, 'sin subir') && !has(h, 'Reintentar'));
  const comparing = status(on({ state: 'uploading' }));
  assert.ok(has(comparing, 'Subiendo</span>') && !has(comparing, '0 de 0'));
});

test('con errores: pendientes, motivo traducido y «Reintentar ahora»', { skip }, () => {
  const bad = on({ state: 'error', pending: 2, error: { code: 'err.cloud.unreachable', params: {} } });
  const h = status(bad, { onRetry() {} });
  assert.ok(has(h, 'class="badge error"') && has(h, 'Con errores'));
  assert.ok(has(h, '2 copias sin subir. Siguen guardadas en el hub y se reintentará solo.'));
  assert.ok(has(h, 'Motivo: No se puede conectar con el servicio.'));
  assert.ok(!/disabled/.test(button(h, 'Reintentar ahora')));
  const waiting = button(status(bad, { busy: true, onRetry() {} }), 'Reintentar ahora');
  assert.match(waiting, /aria-disabled="true"/);
  assert.doesNotMatch(waiting, / disabled=/, 'sin disabled nativo: el botón conserva el foco');
  assert.ok(!has(status(on({ state: 'error', error: { code: 'err.cloud.unreachable' } })), 'sin subir'));
  for (const [code, es, en] of [
    ['no_local_space', 'No hay espacio libre en el hub para preparar la copia.', 'The hub has no free space to prepare the copy.'],
    ['copy_failed', 'No se ha podido preparar o comprobar una copia: X', 'A copy could not be prepared or checked: X'],
  ]) {
    const s = on({ state: 'error', error: { code: `err.cloud.${code}`, params: { reason: 'X' } } });
    assert.ok(has(status(s), es), es);
    assert.ok(has(status(s, {}, 'en'), en), en);
  }
});

test('cliente: estado, prueba, guardado y activación', { skip }, async () => {
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push([url, opts.method, opts.body]);
    return { ok: true, json: async () => ({ ok: true }) };
  };
  const body = { endpoint: 'https://s3.example.com', region: '', bucket: 'copias' };
  await m.getCloud();
  await m.testCloud(body);
  await m.putConnection(body);
  await m.putEnabled(true);
  await m.retryCloud();
  assert.deepEqual(calls, [
    ['/api/cloud', 'GET', undefined],
    ['/api/cloud/test', 'POST', JSON.stringify(body)],
    ['/api/cloud/connection', 'PUT', JSON.stringify(body)],
    ['/api/cloud/enabled', 'PUT', JSON.stringify({ enabled: true })],
    ['/api/cloud/retry', 'POST', undefined],
  ]);
});

test('estado: región role=status siempre montada con el texto del estado, sin el progreso', { skip }, () => {
  const region = (h) => /<div role="status"><span class="badge[^"]*">([^<]*)<\/span><\/div>/.exec(h)?.[1];
  assert.equal(region(status(NONE)), 'Sin configurar');
  assert.equal(region(status(off())), 'Desactivada');
  assert.equal(region(status(on({ state: 'uploading', done: 3, total: 8 }))), 'Subiendo');
});

// Llama al componente como función dentro de un render con hooks; `steps` son pasadas sucesivas (re-render por estado).
const drive = (steps) => {
  const Probe = () => {
    const [step, setStep] = m.React.useState(0);
    const [values, setValues] = m.React.useState(() => ({ ...m.formOf(SAVED), change_secret_key: true }));
    steps[step]({ values, setValues });
    if (step < steps.length - 1) setStep(step + 1);
    return null;
  };
  render(Probe, {});
};
const connectionForm = (values, onForm, over = {}) =>
  m.ConnectionForm({ saved: SAVED, form: values, onForm, busy: '', onTest() {}, onSave() {}, ...over });
const changeButtons = (tree) => findAll(tree, (n) => n.props?.children === 'Cambiar');

test('«Cambiar» pide la clave; «Cancelar» la devuelve y el foco vuelve a su «Cambiar»', { skip }, () => {
  const focused = [];
  const focus = (name) => ({ focus: () => focused.push(name) });
  let after;
  drive([
    ({ values, setValues }) => byText(connectionForm(values, setValues), 'Cancelar').props.onClick(),
    ({ values, setValues }) => {
      after = values;
      const buttons = changeButtons(connectionForm(values, setValues));
      for (const b of buttons) b.ref?.(focus(b.props['aria-describedby']));
    },
  ]);
  assert.ok(!after.change_secret_key);
  assert.deepEqual(focused, ['cloud-secret_key']);
  const changed = [];
  drive([({ setValues }) => changeButtons(connectionForm(m.formOf(SAVED), (v) => changed.push(v)))[0].props.onClick(setValues)]);
  assert.equal(changed[0].change_access_key, true);
});

test('«Reintentar ahora» llama a onRetry', { skip }, () => {
  let calls = 0;
  const Probe = () => {
    const tree = m.CloudStatus({ state: on({ state: 'error' }), onToggle() {}, onRetry: () => (calls += 1) });
    byText(tree, 'Reintentar ahora').props.onClick();
    return null;
  };
  render(Probe, {});
  assert.equal(calls, 1);
});

test('ocupado, «Reintentar ahora» no envía nada', { skip }, () => {
  let calls = 0;
  const Probe = () => {
    const tree = m.CloudStatus({ state: on({ state: 'error' }), busy: true, onToggle() {}, onRetry: () => (calls += 1) });
    byText(tree, 'Reintentar ahora').props.onClick();
    return null;
  };
  render(Probe, {});
  assert.equal(calls, 0);
});

test('un botón con aria-disabled se ve como uno desactivado y no reacciona al puntero', () => {
  const scss = readSrc('shared', 'ui', 'Button', '_button.scss');
  assert.equal((scss.match(/&:disabled,\s*&\[aria-disabled='true'\] \{/g) || []).length, 2, 'base y primary');
  assert.match(scss, /&:hover:not\(:disabled, \[aria-disabled='true'\]\)/);
});

// El foco que tenía el botón: efectos capturados y ejecutados a mano sobre un document de mentira.
const retryGone = ({ focus, elsewhere = false, blur }) => {
  const real = m.React.useEffect;
  const focused = [];
  let effects = [];
  m.React.useEffect = (fn) => effects.push(fn);
  const body = {};
  globalThis.document = { body, activeElement: elsewhere ? {} : body };
  try {
    const Probe = () => {
      const [step, setStep] = m.React.useState(0);
      effects = [];
      const tree = m.CloudStatus({ state: on({ state: step ? 'uploading' : 'error' }), onToggle() {}, onRetry() {} });
      tree.ref.current = { focus: () => focused.push(tree.props.tabIndex) };
      if (!step) {
        const retry = byText(tree, 'Reintentar ahora');
        if (focus) retry.props.onFocus();
        if (blur) {
          // Salir del botón lo deja fuera de activeElement; si solo lo pierde la ventana, sigue siéndolo.
          const target = { ownerDocument: {} };
          target.ownerDocument.activeElement = blur === 'ventana' ? target : body;
          retry.props.onBlur({ target });
        }
        setStep(1);
      }
      return null;
    };
    render(Probe, {});
    effects.forEach((f) => f());
  } finally {
    m.React.useEffect = real;
    delete globalThis.document;
  }
  return focused;
};

test('al desaparecer «Reintentar ahora» con el foco, va a la tarjeta; sin él o movido a otro sitio, no', { skip }, () => {
  assert.deepEqual(retryGone({ focus: true }), [-1]);
  assert.deepEqual(retryGone({ focus: false }), []);
  assert.deepEqual(retryGone({ focus: true, elsewhere: true }), []);
});

test('tras salir del botón no se roba el foco; si solo lo pierde la ventana, el rescate sigue', { skip }, () => {
  assert.deepEqual(retryGone({ focus: true, blur: 'fuera' }), []);
  assert.deepEqual(retryGone({ focus: true, blur: 'ventana' }), [-1]);
});

test('desactivados: probar, guardar, «Cambiar», «Cancelar» y el interruptor no hacen nada', { skip }, () => {
  const seen = [];
  const Probe = () => {
    const note = (x) => () => seen.push(x);
    const incomplete = m.ConnectionForm({
      saved: EMPTY,
      form: m.formOf(EMPTY),
      onForm: note('form'),
      busy: '',
      onTest: note('test'),
      onSave: note('save'),
    });
    byText(incomplete, 'Probar conexión').props.onClick();
    byText(incomplete, 'Guardar').props.onClick();
    const busy = connectionForm({ ...m.formOf(SAVED), change_secret_key: true }, note('form'), { busy: 'save' });
    byText(busy, 'Cancelar').props.onClick();
    changeButtons(busy)[0].props.onClick();
    const card = m.CloudStatus({ state: off(), busy: true, onToggle: note('toggle'), onRetry() {} });
    findAll(card, (n) => n.props?.checked !== undefined)[0].props.onChange({ target: { checked: true } });
    return null;
  };
  render(Probe, {});
  assert.deepEqual(seen, []);
});

test('Enter no envía: la tarjeta no es un formulario', { skip }, () => {
  assert.ok(!has(form(EMPTY), '<form'));
});

// Guardar con el foco en una clave (o en su «Cancelar»): al volver «Cambiar», lo recibe.
const keyReplaced = (leave) => {
  const focused = [];
  const rows = (tree) => findAll(tree, (n) => n.props?.className === 'row' && n.props.onFocus);
  drive([
    ({ values, setValues }) => {
      const [row] = rows(connectionForm(values, setValues));
      row.props.onFocus();
      if (leave) {
        const target = { ownerDocument: { activeElement: null } };
        row.props.onBlur({ target });
      }
      setValues(m.formOf(SAVED));
    },
    ({ values, setValues }) => {
      for (const b of changeButtons(connectionForm(values, setValues))) b.ref?.({ focus: () => focused.push(b.props['aria-describedby']) });
    },
  ]);
  return focused;
};

test('al sustituirse el campo que tenía el foco, va a su «Cambiar»; si ya había salido, no', { skip }, () => {
  assert.deepEqual(keyReplaced(false), ['cloud-secret_key']);
  assert.deepEqual(keyReplaced(true), []);
});

// El contenedor llamado como función, con su estado de mentira: devuelve con qué se llamó a `setMsg`.
const msgSet = (msg, before, after) => {
  const real = m.React.useState;
  const values = [m.formOf(before), before, msg];
  const sets = [];
  let i = 0;
  m.React.useState = () => {
    const at = i++;
    return [values[at], (next) => at === 2 && sets.push(next)];
  };
  try {
    m.CloudConnection({ saved: after, onSaved() {}, busy: '', onBusy() {} });
  } finally {
    m.React.useState = real;
  }
  return sets;
};

test('al pasar la subida a error se quita «La conexión funciona.»; probada con éxito estando en error, se queda', { skip }, () => {
  const ok = { kind: 'ok', body: { code: 'cloud.ok', params: {} } };
  const bad = { kind: 'error', body: { code: 'err.cloud.bad_keys', params: {} } };
  const failed = on({ state: 'error' });
  assert.deepEqual(msgSet(ok, on(), failed), [null]);
  assert.deepEqual(msgSet(ok, on({ state: 'uploading' }), failed), [null]);
  assert.deepEqual(msgSet(ok, failed, on({ state: 'error', pending: 2 })), [], 'ya estaba en error');
  assert.deepEqual(msgSet(bad, on(), failed), [], 'un error de la prueba no se toca');
  assert.deepEqual(msgSet(ok, on(), on({ state: 'uploading' })), []);
  assert.deepEqual(msgSet(ok, failed, failed), []);
});

test('reintentando: botón bloqueado sin `disabled` y con «Reintentando…»', { skip }, () => {
  const h = status(on({ state: 'error' }), { retrying: true });
  assert.ok(inert(button(h, 'Reintentando…')));
  assert.ok(button(status(on({ state: 'error' }), { retrying: true }, 'en'), 'Retrying…'));
  assert.ok(button(status(on({ state: 'error' })), 'Reintentar ahora'));
  assert.doesNotMatch(/<input[^>]*>/.exec(h)[0], /disabled/, 'el interruptor no se bloquea');
});
