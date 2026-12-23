// Tabs, CopyBox y la subpestaña Lanzadores (panel único con selector de juego), renderizados a HTML (esbuild + react-dom/server).
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from './helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import LauncherBlock from '#src/modules/launchers/components/LauncherBlock/LauncherBlock.jsx';
  import GameCard from '#src/modules/library/components/GameCard/GameCard.jsx';
  import Tabs from '#src/shared/ui/Tabs/Tabs.jsx';
import CopyBox from '#src/shared/ui/CopyBox/CopyBox.jsx';
  import { EntryMessage, EntryDetail, RunEntry, RunLog } from '#src/modules/autosync/components/AutoSyncLog/AutoSyncLog.jsx';
  export { React, renderToStaticMarkup, i18n, LauncherBlock, GameCard, Tabs, CopyBox, EntryMessage, EntryDetail, RunEntry, RunLog };`,
  { navigator: true, tag: 'ckpt-launcher' },
);
const KEY = 'ck_AbC123xyz';
const has = (h, s) => h.includes(s);
const R = (C, props, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(m[C], props));
};
const DEVS = [
  { id: 'mi-pc', name: 'Mi PC' },
  { id: 'deck', name: 'Deck' },
];
const game = (o = {}) => ({ sel: 'juego-1a2b3c4d', id: 'juego-1a2b3c4d', name: 'Juego', process: 'juego.exe', devices: DEVS, ...o });
const OTHER = {
  sel: 'otro-9f8e7d6c',
  id: 'otro-9f8e7d6c',
  name: 'Otro juego',
  process: 'otro.exe',
  devices: [{ id: 'mi-pc', name: 'Mi PC' }],
};
const block = (initial, o = {}, lang = 'es') =>
  R(
    'LauncherBlock',
    {
      games: [game(o.game), OTHER],
      active: true,
      defaultHub: 'http://hub.example.lan:8088',
      // `status` de las pruebas = estado del primer juego (el mapa por id lo pide LauncherBlock)
      initial: initial?.status ? { ...initial, status: { 'juego-1a2b3c4d': initial.status } } : initial,
      ...o,
      game: undefined,
    },
    lang,
  );
const WITH = { loaded: true, key: KEY };
// Opción del selector de dispositivo (nombre + etiqueta dentro) con la lista abierta.
const opt = (name, tag) => `<span class="device-select-name">${name}</span><span class="badge">${tag}</span>`;
const OPEN = { initialDeviceOpen: true };

test('LauncherBlock: URL del hub parcial no rompe el render y marca el error', () => {
  for (const hub of ['', 'h', 'http:', 'http://', 'http://:', 'http://[', 'ftp://x', '  ']) {
    let h;
    assert.doesNotThrow(() => (h = R('LauncherBlock', { games: [game()], active: true, initial: WITH, defaultHub: hub })), hub);
    assert.ok(has(h, 'URL no válida'), hub);
  }
  assert.ok(
    !has(R('LauncherBlock', { games: [game()], active: true, initial: WITH, defaultHub: 'http://127.0.0.1:8088' }), 'URL no válida'),
  );
});

test('Tabs: roles, aria-selected/controls y roving tabindex', { skip }, () => {
  const h = R(
    'Tabs',
    {
      tabs: [
        { id: 'a', label: 'A' },
        { id: 'b', label: 'B' },
      ],
      value: 'b',
      onChange() {},
      label: 'Lista',
    },
    'es',
  );
  const x = m.React.createElement(
    m.Tabs,
    {
      tabs: [
        { id: 'a', label: 'A' },
        { id: 'b', label: 'B' },
      ],
      value: 'b',
      onChange() {},
      label: 'Lista',
    },
    'contenido',
  );
  const html = m.renderToStaticMarkup(x);
  assert.ok(has(html, 'role="tablist"') && has(html, 'aria-label="Lista"') && has(html, 'role="tabpanel"') && has(html, 'contenido'));
  assert.match(html, /<button[^>]*role="tab"[^>]*class="uitab"[^>]*aria-selected="false"[^>]*tabindex="-1"[^>]*>A</);
  assert.match(html, /<button[^>]*role="tab"[^>]*class="uitab active"[^>]*aria-selected="true"[^>]*tabindex="0"[^>]*>B</);
  const panel = /<div class="uitabs-panel" role="tabpanel" id="([^"]+)" aria-labelledby="([^"]+)"/.exec(html);
  assert.ok(panel && has(html, `aria-controls="${panel[1]}"`) && has(html, `id="${panel[2]}"`));
  assert.ok(h.length > 0);
});

test('CopyBox: caja de solo lectura + botón de icono con aria-label; copiado = check', { skip }, () => {
  const h = R('CopyBox', { value: 'curl -X POST "x"', label: 'Comando' });
  assert.ok(
    has(h, 'class="copybox"') &&
      has(h, 'class="copybox-field"') &&
      has(h, 'role="textbox"') &&
      has(h, 'aria-readonly="true"') &&
      has(h, 'aria-label="Comando"'),
  );
  assert.ok(has(h, 'curl -X POST &quot;x&quot;'));
  assert.match(h, /<button[^>]*class="btn btn-icon copybox-copy"[^>]*aria-label="Copiar"/);
  assert.ok(has(h, 'M9 9h11') && !has(h, 'M20 6 9 17l-5-5'));
  const w = R('CopyBox', { value: 'x', label: 'C', what: 'comando de Steam' });
  assert.match(
    w,
    /<button[^>]*title="Copiar comando de Steam"[^>]*aria-label="Copiar comando de Steam"|<button[^>]*aria-label="Copiar comando de Steam"[^>]*title="Copiar comando de Steam"/,
  );
  assert.match(R('CopyBox', { value: 'x', label: 'C', what: 'Steam command' }, 'en'), /aria-label="Copy Steam command"/);
  const c = R('CopyBox', { value: 'x', label: 'C', initialCopied: true });
  assert.match(c, /aria-label="Copiado"/);
  assert.ok(has(c, 'M20 6 9 17l-5-5') && has(c, 'role="status"'));
});

test('Lanzador con key: pestañas de plataforma, URL del hub y comando Steam con %command% del juego elegido', { skip }, () => {
  const h = block(WITH, OPEN, 'es');
  for (const l of ['Steam / Steam Deck', 'Lutris', 'Heroic', 'Otros']) assert.ok(has(h, `>${l}</button>`), l);
  assert.ok(has(h, 'Opciones de lanzamiento') && has(h, 'El cierre lo vigila el hub solo'));
  assert.ok(has(h, 'URL del hub') && has(h, opt('Deck', 'SSH')) && has(h, '>Dispositivo</label>'), 'selector de dispositivo');
  assert.ok(
    has(h, `Bearer ${KEY}`) && has(h, 'http://hub.example.lan:8088/api/hook/juego-1a2b3c4d/opened?device=mi-pc') && has(h, '; %command%'),
  );
  assert.ok(has(h, 'aria-label="Copiar comando de Steam / Steam Deck de Juego"'), h);
  const en = R('LauncherBlock', { games: [game({ devices: DEVS })], active: true, initial: WITH, defaultHub: 'http://x:1' }, 'en');
  assert.ok(has(en, 'aria-label="Copy Steam / Steam Deck command for Juego"'), en);
});

test('Lanzador: sin key -> aviso informativo y ningún comando ni placeholder', { skip }, () => {
  const h = block({ loaded: true, key: null });
  assert.ok(has(h, 'Genera primero la API key en tu perfil.') && !has(h, 'curl') && !has(h, 'copybox') && !has(h, 'Bearer'));
  assert.ok(has(block({ loaded: true, key: null }, {}, 'en'), 'Generate the API key in your profile first.'));
});

test('Lanzador: sin process -> aviso; con process no', { skip }, () => {
  const h = block(WITH, { game: { process: '' } });
  assert.ok(
    has(h, '<code>process</code>') &&
      has(h, 'el hub reconoce el juego de Steam por su appid (Linux y Windows)') &&
      has(h, 'class="alert warn compact"'),
  );
  assert.ok(!has(block(WITH), 'no podrán vigilar'));
  assert.ok(has(block(WITH, { game: { process: '  ' } }), 'no podrán vigilar'));
});

test('Lanzador: juego sin guardar o sin dispositivos no muestra comandos', { skip }, () => {
  assert.ok(has(block(WITH, { game: { id: '' } }), 'Guarda el juego para obtener sus comandos.'));
  const h = block(WITH, { game: { devices: [] } });
  assert.ok(has(h, 'Elige los dispositivos') && !has(h, 'curl'));
});

test('Lanzador: cargando y error de API', { skip }, () => {
  assert.ok(has(block({ loaded: false }), 'role="status"'));
  assert.ok(has(block({ loaded: true, error: { code: 'err.main.origin_forbidden', params: {} } }), 'role="alert"'));
});

test('Un solo bloque con selector de juego (varios juegos) y de dispositivo, cada uno con su label', { skip }, () => {
  const h = block(WITH, OPEN);
  assert.equal((h.match(/class="launcher-panel"/g) || []).length, 1);
  assert.match(h, /<label for="([^"]+)">Juego<\/label><select[^>]*id="\1"/);
  assert.match(h, /<label for="([^"]+)">Dispositivo<\/label><div class="device-select"><button[^>]*id="\1"/);
  assert.ok(has(h, '>Juego</option>') && has(h, '>Otro juego</option>'), 'opciones de juego');
  assert.ok(has(h, '/api/hook/juego-1a2b3c4d/opened?device=mi-pc') && !has(h, '/api/hook/otro-9f8e7d6c/opened'), 'solo el juego elegido');
  assert.ok(has(h, opt('Deck', 'SSH')) && has(h, opt('Mi PC', 'SSH')));
  assert.equal(h.split(KEY).length - 1, 1, 'una sola orden');
  const o = block(WITH, { initialGame: 'otro-9f8e7d6c' });
  assert.ok(has(o, '/api/hook/otro-9f8e7d6c/opened?device=mi-pc') && !has(o, '/api/hook/juego-1a2b3c4d/opened'));
});

test('Selector de dispositivo visible también con un solo dispositivo', { skip }, () => {
  const h = block(WITH, { initialGame: 'otro-9f8e7d6c' });
  assert.ok(has(h, '>Dispositivo</label>') && has(h, opt('Mi PC', 'SSH')), h);
  assert.ok(has(one(CLIENT), opt('Sobremesa', 'Cliente')));
});

test('URL del hub: oculta sin dispositivos SSH ni locales (solo cliente, http sin tipo o Deck); visible con alguno', { skip }, () => {
  const only = (d) =>
    R('LauncherBlock', { games: [game({ devices: d })], active: true, initial: WITH, defaultHub: 'http://hub.example.lan:8088' });
  for (const d of [[CLIENT], [UNKNOWN], [CLIENT, DECK], [DECK]]) {
    const h = only(d);
    assert.ok(!has(h, 'URL del hub') && !has(h, 'hub.example.lan') && !has(h, 'no es seguro'), JSON.stringify(d));
  }
  assert.ok(has(only([PC]), 'URL del hub'));
  assert.ok(has(only([{ ...PC, local: true }]), 'URL del hub'));
  assert.ok(has(only([CLIENT, PC]), 'URL del hub'));
  assert.ok(
    has(R('LauncherBlock', { games: [game({ devices: [CLIENT] }), OTHER], active: true, initial: WITH }), 'URL del hub'),
    'otro juego con SSH',
  );
});

test('Al cambiar de juego, un dispositivo que no está en el nuevo pasa al primero válido', { skip }, () => {
  const games = [game({ devices: [PC, CLIENT] }), { ...OTHER, devices: [CLIENT] }];
  const h = R('LauncherBlock', { games, active: true, initial: WITH, initialGame: 'otro-9f8e7d6c', defaultHub: 'http://x:1' });
  assert.ok(has(h, 'checkpoint-client run') && has(h, opt('Sobremesa', 'Cliente')) && !has(h, 'Mi PC'), h);
});

test('Las pestañas de plataforma están una sola vez, con su panel', { skip }, () => {
  m.i18n.setLocale('es');
  const h = block(WITH);
  assert.equal((h.match(/class="copybox"/g) || []).length, 1, 'Steam: una orden');
  assert.equal((h.match(/role="tablist"/g) || []).length, 1);
  assert.ok(has(h, 'role="tabpanel"') && has(h, '>Lutris</button>'));
});

test(
  'Lutris y Heroic: el bloque muestra el script (shebang, /usr/bin/curl, || true), los dos pasos y el aviso de la clave',
  { skip },
  () => {
    for (const tab of ['lutris', 'heroic']) {
      for (const lang of ['es', 'en']) {
        const h = block(WITH, { initialTab: tab }, lang);
        assert.ok(has(h, '#!/bin/sh') && has(h, '/usr/bin/curl -fsS -m 60 --retry 3 -X POST') && has(h, '|| true'), `${tab}/${lang}`);
        assert.ok(!has(h, '%command%'), tab);
        assert.equal(h.split(KEY).length - 1, 1, `${tab}/${lang}: key una vez por script`);
        assert.ok(has(h, '~/checkpoint-hook-') && has(h, 'chmod 700'), `${tab}/${lang}`);
        assert.ok(has(h, lang === 'es' ? '1. Guarda este script' : '1. Save this script') && has(h, '2. '), `${tab}/${lang}`);
        assert.ok(has(h, lang === 'es' ? 'clave de API; por eso el chmod 700' : 'API key; that is why chmod 700'), `${tab}/${lang}`);
        assert.ok(has(h, lang === 'es' ? 'script de' : 'script for'), `${tab}/${lang}`);
      }
    }
    assert.ok(has(block(WITH, { initialTab: 'heroic' }), '.var/app/com.heroicgameslauncher.hgl/'));
    const w = one({ ...PC, os: 'windows' }, { initialTab: 'other' });
    assert.ok(!has(w, '#!/bin/sh') && has(w, 'curl.exe') && !has(w, 'chmod 700'));
    assert.ok(!has(block(WITH), '#!/bin/sh'), 'Steam sin script');
  },
);

test('Juego sin guardar: sin comandos; desactivado: sufijo en el selector y nota debajo', { skip }, () => {
  const h = block(WITH, { game: { id: '', sel: 'tmp' } });
  assert.ok(has(h, 'Guarda el juego para obtener sus comandos.') && !has(h, 'curl') && !has(h, '/api/hook/otro-9f8e7d6c'));
  const off = block(WITH, { game: { enabled: false } });
  assert.ok(
    has(off, '>Juego · Desactivado</option>') && has(off, 'Desactivado: el aviso se omitirá.') && has(off, '>Otro juego</option>'),
    off,
  );
  assert.ok(has(block(WITH, { game: { enabled: false } }, 'en'), '>Juego · Disabled</option>'));
  assert.ok(!has(block(WITH), 'Desactivado'));
});

test('Panel: sin juegos, mensaje vacío en es/en y sin URL ni comandos', { skip }, () => {
  const h = R('LauncherBlock', { games: [], active: true, initial: WITH });
  assert.ok(has(h, 'Añade un juego para obtener sus comandos.') && !has(h, 'curl') && !has(h, 'URL del hub'));
  assert.ok(has(R('LauncherBlock', { games: [], active: true, initial: WITH }, 'en'), 'Add a game to get its commands.'));
});

test('GameCard: sin bloque Lanzador ni botón «Ver comandos de lanzador» (los comandos viven en la subpestaña Lanzadores)', { skip }, () => {
  m.i18n.setLocale('es');
  const g = {
    key: 'g1',
    id: 'juego-1a2b3c4d',
    name: 'Juego',
    a: 'd1',
    b: 'd2',
    pathA: '/a',
    pathB: '/b',
    process: '',
    keep: '',
    onConflict: '',
  };
  const render = (o = {}, game = g) =>
    m.renderToStaticMarkup(
      m.React.createElement(m.GameCard, {
        game,
        devices: [
          { key: 'd1', name: 'PC' },
          { key: 'd2', name: 'Deck' },
        ],
        errors: {},
        globalMax: 20,
        nameA: 'PC',
        nameB: 'Deck',
        idA: 'pc',
        idB: 'deck',
        idText: 'juego-1a2b3c4d',
        renamed: false,
        onChange() {},
        onRemove() {},
        ...o,
      }),
    );
  const h = render();
  assert.ok(!has(h, 'class="launcher"') && !has(h, 'Lanzador') && !has(h, 'Ver comandos'), h);
  assert.ok(!has(render({ onShowLaunchers() {} }), 'Ver comandos') && !has(render({}, { ...g, id: '' }), 'lanzador'));
});

const NOTES = [
  [
    { result: 'skipped', code: 'err.hook.never_seen', params: { seconds: 120 } },
    'No se vio el proceso del juego abierto en 120 s: vigilancia descartada, sin checkpoint de cierre',
    'The game process was not seen running within 120 s: watch dropped, no closing checkpoint',
  ],
  [
    { result: 'skipped', code: 'err.hook.busy', params: {} },
    'Checkpoint de cierre omitido: ya había una sincronización de este juego en curso (no se reintenta)',
    'Closing checkpoint skipped: a sync of this game was already running (not retried)',
  ],
  [
    { result: 'skipped', code: 'err.hook.game_removed', params: {} },
    'Checkpoint de cierre omitido: el juego ya no está en la configuración',
    'Closing checkpoint skipped: the game is no longer in the configuration',
  ],
  [
    { result: 'error', code: 'err.hook.checkpoint_failed', params: { error: 'RuntimeError' } },
    'El checkpoint de cierre falló (RuntimeError); no se reintenta',
    'The closing checkpoint failed (RuntimeError); not retried',
  ],
];

test('Historial: descartes y omitidos del cierre con texto traducido (es/en) e icono, no solo color', { skip }, () => {
  for (const [entry, es, en] of NOTES) {
    const h = R('EntryMessage', { entry: { ...entry, message: '' } });
    assert.ok(has(h, es) && has(h, 'hook-note') && has(h, '<svg'), h);
    assert.ok(has(h, entry.result === 'error' ? 'is-error' : 'hook-note'), h);
    const e = R('EntryMessage', { entry: { ...entry, message: '' } }, 'en');
    assert.ok(has(e, en) && !has(e, 'vigilancia'), e);
  }
  // una entrada normal (sin código err.hook.*) no lleva icono
  assert.ok(!has(R('EntryMessage', { entry: { result: 'ok', code: 'err.scheduler.busy', params: {}, message: '' } }), 'hook-note'));
});

const count = (h, s) => h.split(s).length - 1;
const runEntry = (o) => ({ id: 'x1', started: '2026-11-09T11:00:00Z', duration: 0, trigger: 'hook_closed', message: '', params: {}, ...o });
const oneGame = (result, code, params = {}, name = 'Juego 0') =>
  runEntry({ result, code, params, games: { juego0: { name, result, code, params, message: '' } } });

test('Registro: una entrada omitida de un solo juego lleva UNA etiqueta de estado y UN mensaje (es/en)', { skip }, () => {
  for (const [entry, es, en] of NOTES) {
    const e = oneGame(entry.result, entry.code, entry.params);
    for (const [lang, text] of [
      ['es', es],
      ['en', en],
    ]) {
      const h = R('RunEntry', { entry: e }, lang);
      assert.equal(count(h, text), 1, h);
      assert.equal(count(h, '<svg'), 1, h);
      assert.equal(count(h, 'class="badge '), 1, h); // solo la de la cabecera
      assert.ok(has(h, 'Juego 0') && has(h, 'hook-note'), h);
      assert.equal(has(h, 'is-error'), entry.result === 'error', h);
    }
  }
});

test('Registro: varios juegos conservan su etiqueta y su mensaje; sin entrada de nota no cambia', { skip }, () => {
  const e = runEntry({
    result: 'skipped',
    code: 'err.hook.busy',
    games: {
      a: { name: 'Juego A', result: 'skipped', code: 'err.hook.busy', params: {}, message: '' },
      b: { name: 'Juego B', result: 'error', code: 'err.hook.checkpoint_failed', params: { error: 'RuntimeError' }, message: '' },
    },
  });
  const h = R('EntryDetail', { entry: e });
  assert.ok(has(h, 'Juego A') && has(h, 'Juego B'), h);
  assert.equal(count(h, 'class="badge aborted"'), 1, h);
  assert.equal(count(h, 'class="badge error"'), 1, h);
  assert.equal(count(h, 'ya había una sincronización'), 1, h); // el texto de la entrada no se repite en la fila A
  assert.equal(count(h, 'RuntimeError'), 1, h);
});

test('Registro: entrada correcta con mensaje de entrada y de juego distintos: una etiqueta, cada mensaje una vez', { skip }, () => {
  const e = runEntry({
    result: 'ok',
    trigger: 'scheduled',
    message: 'Todo bien',
    games: { g: { name: 'Juego', result: 'ok', message: 'Listo' } },
  });
  const h = R('RunEntry', { entry: e });
  assert.equal(count(h, 'Todo bien'), 1, h);
  assert.equal(count(h, 'Listo'), 1, h);
  assert.ok(!has(h, 'hook-note') && !has(h, '<svg'), h);
  assert.equal(count(h, 'class="badge '), 1, h);
});

test('Registro: correcta de un juego = cabecera + línea de juego, UNA etiqueta, sin tercera línea (es/en)', { skip }, () => {
  for (const [trigger, es, en] of [
    ['hook', 'Launcher', 'Launcher'],
    ['hook_closed', 'Launcher', 'Launcher'],
  ]) {
    const e = runEntry({ trigger, result: 'ok', device: 'mi-pc', games: { juego0: { name: 'Juego 0', result: 'ok', message: '' } } });
    for (const [lang, txt] of [
      ['es', es],
      ['en', en],
    ]) {
      const h = R('RunEntry', { entry: e }, lang);
      assert.equal(count(h, 'class="badge '), 1, h);
      assert.equal(count(h, 'Juego 0'), 1, h);
      assert.equal(count(h, 'mi-pc'), 1, h);
      assert.ok(has(h, txt) && !has(h, 'class="msg') && !has(h, '<svg'), h);
      assert.ok(has(h, '<li class="run"') && has(h, 'class="run-head"') && !has(h, '<details'), h);
    }
  }
});

test('Registro: error de un juego sin dispositivo: una etiqueta, mensaje una vez con icono', { skip }, () => {
  const e = oneGame('error', 'err.hook.checkpoint_failed', { error: 'RuntimeError' });
  const h = R('RunEntry', { entry: e });
  assert.equal(count(h, 'class="badge '), 1, h);
  assert.equal(count(h, 'RuntimeError'), 1, h);
  assert.equal(count(h, '<svg'), 1, h);
  assert.ok(!has(h, 'class="dev"'), h);
});

test('Registro: varios juegos con el mismo resultado que la cabecera no llevan etiqueta; con mezcla, todos', { skip }, () => {
  const same = runEntry({ result: 'ok', games: { a: { name: 'A', result: 'ok' }, b: { name: 'B', result: 'ok' } } });
  assert.equal(count(R('RunEntry', { entry: same }), 'class="badge '), 1);
  const mixed = runEntry({
    result: 'partial',
    games: {
      a: { name: 'A', result: 'ok' },
      b: { name: 'B', result: 'error', code: 'err.hook.checkpoint_failed', params: { error: 'X' } },
    },
  });
  const h = R('RunEntry', { entry: mixed });
  assert.equal(count(h, 'class="badge '), 3, h); // cabecera + dos filas
  assert.equal(count(h, 'El checkpoint de cierre falló (X)'), 1, h);
});

const gm = (n, result = 'ok', extra = {}) =>
  Object.fromEntries(Array.from({ length: n }, (_, i) => [`g${i}`, { name: `Juego ${i}`, result, message: '', ...extra }]));
const OFFLINE = { code: 'err.sync.all_offline', params: { devices: 'Deck' } };
const abortedScheduled = (trigger = 'scheduled') =>
  runEntry({
    trigger,
    result: 'aborted',
    duration: 1.2,
    code: 'err.scheduler.summary',
    params: { causes: [{ path: 'Juego 0', ...OFFLINE }] },
    games: { g0: { name: 'Juego 0', result: 'aborted', ...OFFLINE, message: '' } },
  });

test('Registro: programada correcta de un juego (es/en): una etiqueta, juego una vez, sin mensaje ni icono', { skip }, () => {
  const e = runEntry({ trigger: 'scheduled', result: 'ok', duration: 3.4, games: gm(1) });
  for (const [lang, txt, ok] of [
    ['es', 'Programado', 'correcta'],
    ['en', 'Scheduled', 'ok'],
  ]) {
    const h = R('RunEntry', { entry: e }, lang);
    assert.equal(count(h, 'class="badge '), 1, h);
    assert.equal(count(h, 'Juego 0'), 1, h);
    assert.ok(has(h, txt) && has(h, ok) && !has(h, '<svg') && !has(h, 'class="msg'), h);
  }
});

test('Registro: programada con varios juegos mezclados (<=3): todas las filas con etiqueta, sin plegar', { skip }, () => {
  const e = runEntry({
    trigger: 'scheduled',
    result: 'partial',
    games: {
      a: { name: 'A', result: 'ok' },
      b: { name: 'B', result: 'skipped', code: 'err.scheduler.busy', params: {} },
      c: { name: 'C', result: 'error', code: 'err.sync.unexpected', params: { type: 'X', detail: 'boom' } },
    },
  });
  for (const lang of ['es', 'en']) {
    const h = R('RunEntry', { entry: e }, lang);
    assert.equal(count(h, 'class="badge '), 4, h); // cabecera + 3 filas
    assert.equal(count(h, 'X: boom'), 1, h);
    assert.ok(!has(h, 'class="fold"') && !has(h, 'aria-expanded'), h);
  }
});

test('Registro: programada con >3 juegos: plegada, resumen accesible y juegos no correctos visibles (es/en)', { skip }, () => {
  const games = {
    ...gm(12),
    x: { name: 'Roto', result: 'error', code: 'err.sync.unexpected', params: { type: 'E', detail: 'fallo' }, message: '' },
  };
  const e = runEntry({ trigger: 'scheduled', result: 'error', games });
  for (const [lang, sum] of [
    ['es', '13 juegos: 12 correctos, 1 error'],
    ['en', '13 games: 12 succeeded, 1 failed'],
  ]) {
    const h = R('RunEntry', { entry: e }, lang);
    assert.ok(has(h, sum), h);
    assert.ok(has(h, 'aria-expanded="false"') && has(h, 'aria-controls='), h);
    assert.ok(has(h, 'Roto') && has(h, 'E: fallo'), h);
    assert.ok(!has(h, 'Juego 0') && !has(h, 'Juego 11'), h); // los correctos, plegados
    assert.equal(count(h, 'class="badge '), 2, h); // cabecera + el juego con error (hay mezcla)
    assert.equal(count(h, 'E: fallo'), 1, h);
  }
  // todos correctos: solo el resumen
  const h = R('RunEntry', { entry: runEntry({ trigger: 'scheduled', result: 'ok', games: gm(5) }) });
  assert.ok(has(h, '5 juegos: 5 correctos') && !has(h, 'Juego 0') && !has(h, '<ul'), h);
  // exactamente 3: sin plegar
  assert.ok(!has(R('RunEntry', { entry: runEntry({ result: 'ok', games: gm(3) }) }), 'class="fold"'));
});

test('Registro: arranque correcto (es/en), agrupado en Programado', { skip }, () => {
  const e = runEntry({ trigger: 'startup', result: 'ok', duration: 12, games: gm(2) });
  assert.ok(
    has(R('RunEntry', { entry: e }), 'pill origin-scheduled">Programado') &&
      has(R('RunEntry', { entry: e }, 'en'), 'pill origin-scheduled">Scheduled'),
  );
  assert.equal(count(R('RunEntry', { entry: e }), 'class="badge '), 1);
});

test('Registro: hook y hook_closed ok / omitida / error con dispositivo: una etiqueta, mensaje una vez (es/en)', { skip }, () => {
  const cases = [
    ['ok', null],
    ['skipped', 'err.hook.busy'],
    ['error', 'err.hook.checkpoint_failed'],
  ];
  for (const trigger of ['hook', 'hook_closed'])
    for (const [result, code] of cases) {
      const g = { name: 'Juego 0', result, message: '', ...(code ? { code, params: { error: 'RuntimeError' } } : {}) };
      const e = runEntry({
        trigger,
        result,
        device: 'mi-pc',
        ...(code ? { code, params: { error: 'RuntimeError' } } : {}),
        games: { juego0: g },
      });
      for (const lang of ['es', 'en']) {
        const h = R('RunEntry', { entry: e }, lang);
        assert.equal(count(h, 'class="badge '), 1, h);
        assert.equal(count(h, 'Juego 0'), 1, h);
        assert.equal(count(h, 'mi-pc'), 1, h);
        assert.equal(count(h, '<svg'), code ? 1 : 0, h);
        assert.equal(count(h, 'class="msg'), code ? 1 : 0, h);
      }
    }
});

test('Registro: abortada sin juegos con err.sync.all_offline: motivo traducido UNA vez con icono (es/en)', { skip }, () => {
  const e = runEntry({ trigger: 'scheduled', result: 'aborted', ...OFFLINE, games: {} });
  for (const [lang, txt] of [
    ['es', 'Deck no responden; no se toca nada'],
    ['en', null],
  ]) {
    const h = R('RunEntry', { entry: e }, lang);
    assert.equal(count(h, 'class="badge '), 1, h);
    assert.equal(count(h, '<svg'), 1, h);
    assert.equal(count(h, 'class="msg'), 1, h);
    assert.ok(!has(h, 'all_offline') && !has(h, 'err.sync') && !has(h, 'autolog.noDetail') && !has(h, 'class="games"'), h);
    if (txt) assert.equal(count(h, txt), 1, h);
  }
});

test('Registro: abortada con un juego y resumen «Juego: motivo»: el motivo sale una vez, no dos', { skip }, () => {
  for (const trigger of ['scheduled', 'hook'])
    for (const lang of ['es', 'en']) {
      const h = R('RunEntry', { entry: abortedScheduled(trigger) }, lang);
      assert.equal(count(h, 'class="msg'), 1, h);
      assert.equal(count(h, '<svg'), 1, h);
      assert.equal(count(h, 'class="badge '), 1, h);
      assert.ok(!has(h, 'Juego 0: '), h);
    }
});

test('Registro: ciclo sin juegos y sin mensaje: «Sin detalle por juego.» una vez; duración 0 o vacía = «—»', { skip }, () => {
  const e = runEntry({ trigger: 'scheduled', result: 'ok', duration: 0, games: {} });
  const h = R('RunEntry', { entry: e });
  assert.equal(count(h, 'Sin detalle por juego.'), 1, h);
  assert.ok(has(h, '<span class="dur">—</span>'), h);
  assert.ok(has(R('RunEntry', { entry: { ...e, duration: undefined } }), '<span class="dur">—</span>'));
  assert.ok(has(R('RunEntry', { entry: { ...e, duration: 2.5 } }), '2,5 s'));
  assert.ok(has(R('RunEntry', { entry: e }, 'en'), 'No per-game detail.'));
});

test('Registro: entrada antigua (solo message, sin device ni code) y tipo desconocido se muestran tal cual', { skip }, () => {
  const old = {
    id: 'o1',
    started: '2026-01-02T03:04:05Z',
    duration: 4,
    trigger: 'zzz',
    result: 'weird',
    message: 'Texto viejo',
    games: { g: { name: 'Viejo', result: 'weird', message: 'Texto viejo' } },
  };
  for (const lang of ['es', 'en']) {
    const h = R('RunEntry', { entry: old }, lang);
    assert.ok(has(h, '>zzz<') && has(h, '>weird<'), h);
    assert.equal(count(h, 'Texto viejo'), 1, h);
    assert.equal(count(h, 'class="badge'), 1, h);
    assert.ok(!has(h, 'class="dev"'), h);
  }
  const noTrig = R('RunEntry', { entry: { ...old, trigger: undefined } });
  assert.ok(has(noTrig, '<span class="trig">—</span>'), noTrig);
});

test('Registro: SCSS del registro sin font-size suelto y con rejilla colapsable en móvil', { skip }, async () => {
  const fs = await import('node:fs');
  const scss = fs.readFileSync(new URL('../src/modules/autosync/components/AutoSync/_autosync.scss', import.meta.url), 'utf8');
  const log = scss.slice(scss.indexOf('.autosync-log'));
  assert.doesNotMatch(log, /font-size: *[\d.]/);
  assert.match(log, /font-size: v\.\$fs-/);
  assert.match(log, /@media \(max-width: v\.\$bp-sm\)[\s\S]*grid-template-areas/);
  assert.doesNotMatch(log, /animation|transition/);
});

test(
  'Registro: origen en 3 etiquetas con color propio (manual, programado = scheduled + startup, launcher = hook + hook_closed)',
  { skip },
  () => {
    const cases = [
      ['manual', 'manual', 'Manual', 'Manual'],
      ['scheduled', 'scheduled', 'Programado', 'Scheduled'],
      ['startup', 'scheduled', 'Programado', 'Scheduled'],
      ['hook', 'launcher', 'Launcher', 'Launcher'],
      ['hook_closed', 'launcher', 'Launcher', 'Launcher'],
    ];
    for (const [trigger, tone, es, en] of cases)
      for (const [lang, txt] of [
        ['es', es],
        ['en', en],
      ]) {
        const h = R('RunEntry', { entry: runEntry({ trigger, result: 'ok', games: gm(1) }) }, lang);
        assert.ok(has(h, `<span class="trig"><span class="pill origin-${tone}">${txt}</span></span>`), h);
      }
  },
);

const LOG = [
  runEntry({ id: 'a', trigger: 'manual', result: 'ok', games: gm(1) }),
  runEntry({ id: 'b', trigger: 'scheduled', result: 'ok', games: gm(1) }),
  runEntry({ id: 'c', trigger: 'startup', result: 'ok', games: gm(1) }),
  runEntry({ id: 'd', trigger: 'hook', result: 'ok', games: gm(1) }),
  runEntry({ id: 'e', trigger: 'hook_closed', result: 'ok', games: gm(1) }),
  runEntry({ id: 'f', trigger: 'zzz', result: 'ok', games: gm(1) }),
];

test('Filtro por origen: lógica pura (Programado = scheduled + startup, Launcher = hook + hook_closed, desconocido solo en Todos)', async () => {
  const { filterEntries, FILTERS } = await import('#src/modules/autosync/lib/runLog.js');
  assert.deepEqual(FILTERS, ['all', 'manual', 'scheduled', 'launcher']);
  const ids = (f) =>
    filterEntries(LOG, f)
      .map((e) => e.id)
      .join('');
  assert.equal(ids('all'), 'abcdef');
  assert.equal(ids('manual'), 'a');
  assert.equal(ids('scheduled'), 'bc');
  assert.equal(ids('launcher'), 'de');
  assert.equal(ids('???'), 'abcdef');
});

test('Filtro por origen: control accesible (tablist con etiqueta, 4 opciones) y lista filtrada (es/en)', { skip }, () => {
  for (const [lang, label, all, sch] of [
    ['es', 'Filtrar por origen', 'Todos', 'Programado'],
    ['en', 'Filter by origin', 'All', 'Scheduled'],
  ]) {
    const h = R('RunLog', { entries: LOG }, lang);
    assert.ok(has(h, `role="tablist" aria-label="${label}"`), h);
    assert.equal(count(h, 'role="tab"'), 4, h);
    assert.ok(has(h, `>${all}</button>`) && has(h, `>${sch}</button>`) && has(h, 'aria-selected="true"'), h);
    assert.equal(count(h, 'class="run"'), 6, h);
    const f = R('RunLog', { entries: LOG, initialFilter: 'scheduled' }, lang);
    assert.equal(count(f, 'class="run"'), 2, f);
    assert.ok(!has(f, '>zzz<') && has(f, 'aria-selected="true"'), f);
  }
});

test('Filtro por origen: sin entradas de ese origen, mensaje (es/en) y sin lista', { skip }, () => {
  const only = [LOG[1]];
  for (const [lang, txt] of [
    ['es', 'Ninguna ejecución con este origen.'],
    ['en', 'No runs with this origin.'],
  ]) {
    const h = R('RunLog', { entries: only, initialFilter: 'manual' }, lang);
    assert.ok(has(h, txt) && !has(h, 'class="run"') && !has(h, 'class="runlog"'), h);
  }
});

const PC = { id: 'mi-pc', name: 'Mi PC' };
const CLIENT = { id: 'sobremesa', name: 'Sobremesa', http: true, agent: 'client' };
const DECK = { id: 'deck', name: 'Deck', http: true, agent: 'deck' };
const UNKNOWN = { id: 'viejo', name: 'Viejo', http: true };
// El bloque con el primer juego elegido (el de prueba); `OTHER` solo aparece como opción del selector de juego.
const firstRow = (h) => h;
const one = (d, o = {}, init = WITH, lang = 'es') => firstRow(block(init, { game: { devices: [d] }, ...o }, lang));

test('Lanzador: dispositivo cliente -> checkpoint-client run, sin Authorization ni URL, con insignia y dónde pegarlo', { skip }, () => {
  const h = one(CLIENT);
  assert.ok(has(h, 'checkpoint-client run') && has(h, '%command%'), h);
  assert.ok(!has(h, 'Authorization') && !has(h, 'Bearer') && !has(h, 'curl') && !has(h, 'device=sobremesa'));
  assert.ok(has(h, '>Cliente<') && has(h, 'el cliente sube la partida') && !has(h, 'El cierre lo vigila el hub solo'));
  assert.ok(!has(h, 'role="tablist" aria-label="Dispositivo del lanzador"'), 'sin interruptor');
});

test('Lanzador: dispositivo SSH muestra curl, insignia SSH y la nota de la API; local, insignia Local', { skip }, () => {
  const h = one(PC);
  assert.ok(has(h, 'Authorization') && has(h, 'device=mi-pc') && has(h, '>SSH<') && has(h, 'El cierre lo vigila el hub solo'));
  assert.ok(has(one({ ...PC, local: true }), '>Local<'));
});

test('Lanzador: dispositivo http sin agent -> siempre órdenes del cliente, sin interruptor y con relink', { skip }, () => {
  const h = one(UNKNOWN);
  assert.ok(has(h, 'checkpoint-client link') && has(h, 'checkpoint-client run') && has(h, '>Plugin<'), h);
  assert.ok(
    !has(h, 'Authorization') && !has(h, 'device=viejo') && !has(h, 'Con API key') && !has(h, 'role="tablist" aria-label="Dispositivo'),
  );
});

test('Lanzador: el aviso de sin process solo sale con órdenes de API (el cliente vigila él mismo)', { skip }, () => {
  for (const d of [CLIENT, UNKNOWN]) assert.ok(!has(one(d, { game: { process: '', devices: [d] } }), 'no podrán vigilar'));
  assert.ok(has(one(PC, { game: { process: '', devices: [PC] } }), 'no podrán vigilar'));
});

test('Lanzador: solo Deck -> deckOnly; Deck más SSH -> solo el SSH en el selector', { skip }, () => {
  const h = one(DECK);
  assert.ok(has(h, 'no necesita órdenes') && !has(h, 'checkpoint-client run') && !has(h, 'Authorization'));
  assert.ok(has(one(DECK, {}, WITH, 'en'), 'needs no commands'));
  const m = firstRow(block(WITH, { game: { devices: [PC, DECK] }, ...OPEN }));
  assert.ok(has(m, 'device=mi-pc') && has(m, opt('Mi PC', 'SSH')) && !has(m, '>Deck<') && !has(m, 'device=deck'));
});

test('Lanzador: con varios dispositivos cada opción del selector lleva su etiqueta dentro', { skip }, () => {
  const h = firstRow(block(WITH, { game: { devices: [PC, CLIENT] }, ...OPEN }));
  assert.ok(has(h, 'Dispositivo') && has(h, opt('Mi PC', 'SSH')) && has(h, opt('Sobremesa', 'Cliente')), h);
});

test('Lanzador: sin API key el cliente tiene órdenes y el SSH muestra noKey', { skip }, () => {
  const NOKEY = { loaded: true, key: null };
  const c = one(CLIENT, {}, NOKEY);
  assert.ok(has(c, 'checkpoint-client run') && !has(c, 'Genera primero la API key'));
  const s = one(PC, {}, NOKEY);
  assert.ok(has(s, 'Genera primero la API key') && !has(s, 'Authorization'));
  assert.ok(has(block(NOKEY), 'URL del hub'));
});

test('Lanzador: Otros con cliente muestra script previo y posterior', { skip }, () => {
  const h = one(CLIENT, { initialTab: 'other' });
  assert.ok(
    has(h, 'Script previo') &&
      has(h, 'Script posterior') &&
      has(h, 'checkpoint-client sync') &&
      has(h, 'la segunda en el de después de cerrarlo'),
  );
  assert.ok(has(one(CLIENT, { initialTab: 'other' }, WITH, 'en'), 'Pre-start script'));
});

test('Lanzador: cliente Windows en Steam muestra comillas dobles; cliente Linux, simples', { skip }, () => {
  const named = (os) => firstRow(block(WITH, { game: { id: 'mi juego', devices: [{ ...CLIENT, os }] } }));
  assert.ok(has(named('windows'), 'run &quot;mi juego&quot; -- %command%'), named('windows'));
  assert.ok(has(named('linux'), 'run &#x27;mi juego&#x27; -- %command%'), named('linux'));
});

test('Lanzadores: sin «Último aviso» ni vigilancia por dispositivo; la nota apunta al registro de General (es y en)', { skip }, () => {
  const h = block(WITH, { onShowLog() {} });
  for (const x of ['Último aviso', 'launcher-last', 'vigilando', 'sin avisos todavía']) assert.ok(!has(h, x), x);
  assert.ok(has(h, 'Los avisos de los lanzadores salen en el '), h);
  assert.match(h, /<button[^>]*class="launcher-log-link"[^>]*>registro de Ajustes generales<\/button>\./);
  const e = block(WITH, { onShowLog() {} }, 'en');
  assert.ok(!has(e, 'Last notice') && !has(e, 'watching:'));
  assert.match(e, /Launcher notices appear in the <button[^>]*>log in General settings<\/button>\./);
});

test('LauncherBlock: el enlace del registro llama a onShowLog; sin sondeo de hook-status', { skip }, () => {
  let n = 0;
  globalThis.__links = [];
  const orig = m.React.createElement;
  m.React.createElement = (type, props, ...kids) => {
    if (type === 'button' && props?.className === 'launcher-log-link') globalThis.__links.push(props);
    return orig(type, props, ...kids);
  };
  try {
    block(WITH, { onShowLog: () => n++ });
  } finally {
    m.React.createElement = orig;
  }
  assert.equal(globalThis.__links.length, 1);
  globalThis.__links[0].onClick();
  assert.equal(n, 1);
  const src = readSrc('modules', 'launchers', 'components', 'LauncherBlock', 'LauncherBlock.jsx');
  assert.ok(!src.includes('hookStatus') && !src.includes('POLL_MS') && !src.includes('lastTitle'));
  assert.ok(!readSrc('shared', 'api', 'sync.js').includes('hookStatus'), 'sin uso en el frontend: fuera del cliente');
});

// Pestaña «Otros»: órdenes y texto de «dónde pegarlo» por tipo de dispositivo y sistema.
const esc = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/'/g, '&#x27;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const HOOK = (device) => `http://hub.example.lan:8088/api/hook/juego-1a2b3c4d/opened?device=${device}`;
const OTHER_CURL = (device) => `curl -fsS -m 60 --retry 3 -X POST -H "Authorization: Bearer ${KEY}" "${HOOK(device)}"`;
const OTHER_PS = (device) =>
  `Invoke-WebRequest -Method Post -Uri "${HOOK(device)}" -Headers @{Authorization='Bearer ${KEY}'} -TimeoutSec 60 -UseBasicParsing`;
const OTHER_WHERE = {
  api: {
    es: 'Pégalo en el script que tu lanzador ejecuta antes de abrir el juego.',
    en: 'Paste it in the script your launcher runs before starting the game.',
  },
  client: {
    es: 'Pega la primera orden en el script que tu lanzador ejecuta antes de abrir el juego y la segunda en el de después de cerrarlo.',
    en: 'Paste the first command in the script your launcher runs before starting the game and the second in the one it runs after closing it.',
  },
};

test('Otros: cliente, SSH y local en Windows y Linux (número de órdenes, texto y dónde pegarlo, es/en)', { skip }, () => {
  const sync = 'checkpoint-client sync juego-1a2b3c4d';
  for (const [kind, device] of [
    ['client', CLIENT],
    ['ssh', PC],
    ['local', { ...PC, local: true }],
  ])
    for (const os of ['windows', 'linux'])
      for (const lang of ['es', 'en']) {
        const h = one({ ...device, os }, { initialTab: 'other' }, WITH, lang);
        const id = `${kind}/${os}/${lang}`;
        const want =
          kind === 'client'
            ? [sync, sync]
            : os === 'windows'
              ? [OTHER_PS(device.id), `curl.exe${OTHER_CURL(device.id).slice(4)}`]
              : [OTHER_CURL(device.id)];
        const boxes = [...h.matchAll(/role="textbox"[^>]*>([\s\S]*?)<\/(?:div|code|pre|span)>/g)].map((x) => x[1]);
        assert.deepEqual(boxes, want.map(esc), id);
        assert.ok(has(h, `>${lang === 'es' ? 'Otros' : 'Other'}</button>`), id);
        assert.ok(has(h, esc(OTHER_WHERE[kind === 'client' ? 'client' : 'api'][lang])), id);
        assert.ok(!has(h, '|| true') && !has(h, '#!/bin/sh'), id);
      }
});

// Steam en un equipo Windows sin checkpoint-client: no hay orden, solo el aviso.
const STEAM_WIN = {
  es: 'En Windows, Steam necesita el cliente de Checkpoint. Instálalo y vincúlalo en ese equipo para obtener la orden.',
  en: 'On Windows, Steam needs the Checkpoint client. Install and link it on that computer to get the command.',
};
const WIN_PC = { ...PC, os: 'windows' };

test('Steam en Windows por API (SSH o local): solo el aviso, con o sin key, URL no válida o juego sin process (es/en)', { skip }, () => {
  for (const device of [WIN_PC, { ...WIN_PC, local: true }])
    for (const lang of ['es', 'en'])
      for (const [name, o, init] of [
        ['con key', {}, WITH],
        ['sin key', {}, { loaded: true, key: null }],
        ['URL no válida', { defaultHub: 'http://' }, WITH],
        ['sin process', { game: { devices: [device], process: '' } }, WITH],
      ]) {
        const h = block(init, { game: { devices: [device] }, ...o }, lang);
        const id = `${name}/${lang}/${device.local ? 'local' : 'ssh'}`;
        const body = h.slice(h.indexOf('class="launcher-body"'), h.indexOf('launcher-lognote'));
        assert.equal(count(body, 'class="alert '), 1, id);
        assert.ok(has(body, 'class="alert info') && has(body, esc(STEAM_WIN[lang])), id);
        assert.ok(!has(body, 'copybox') && !has(body, 'launcher-note') && !has(body, 'curl') && !has(body, '<code>process</code>'), id);
      }
});

test('Steam en Linux por API, en Windows con cliente y el resto de pestañas en Windows sin cliente: sin cambios', { skip }, () => {
  const notice = esc(STEAM_WIN.es);
  const linux = one({ ...PC, os: 'linux' });
  assert.ok(has(linux, '; %command%') && !has(linux, notice));
  const client = one({ ...CLIENT, os: 'windows' });
  assert.ok(has(client, 'checkpoint-client run juego-1a2b3c4d -- %command%') && !has(client, notice));
  for (const tab of ['lutris', 'heroic', 'other']) {
    const h = block({ loaded: true, key: null }, { game: { devices: [WIN_PC], process: '' }, initialTab: tab });
    assert.ok(has(h, 'Genera primero la API key') && has(h, 'no podrán vigilar') && !has(h, notice), tab);
  }
});
