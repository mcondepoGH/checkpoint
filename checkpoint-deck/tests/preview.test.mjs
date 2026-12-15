// Banco de pruebas visual del panel (dev/preview/). Sin Decky ni Steam: el panel real (src/Content.tsx) con imitaciones.
// Se compila con el esbuild del frontend del hub (../frontend/node_modules); sin él, se omite.
// Ejecutar: node --no-liftoff --test tests/preview.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { mkdtempSync, writeFileSync, readFileSync, readdirSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const preview = join(here, '../dev/preview');
let esbuild;
try {
  esbuild = createRequire(import.meta.url)(join(here, '../../frontend/node_modules/esbuild'));
} catch {
  /* sin esbuild: se omite */
}
const skip = esbuild ? false : 'falta ../frontend/node_modules/esbuild';
const ESTADOS = ['sin-vincular', 'vinculado', 'sincronizando', 'error', 'conflicto'];

// Nombres de callable tal como están en src/api/callables.ts (no una lista copiada)
const NAMES = [...readFileSync(join(here, '../src/api/callables.ts'), 'utf8').matchAll(/callable<[^(]*\("([a-z_]+)"\)/g)].map((m) => m[1]);

async function loadBackend() {
  const out = join(mkdtempSync(join(tmpdir(), 'pv-')), 'backend.mjs');
  const r = await esbuild.build({ entryPoints: [join(preview, 'fakes/backend.ts')], bundle: true, format: 'esm', write: false });
  writeFileSync(out, r.outputFiles[0].text);
  return import(pathToFileURL(out));
}

function freePort() {
  return new Promise((res, rej) => {
    const s = createServer();
    s.listen(0, '127.0.0.1', () => {
      const { port } = s.address();
      s.close(() => res(port));
    });
    s.on('error', rej);
  });
}

test('callables.ts da nombres', { skip }, () => {
  assert.ok(NAMES.length >= 30, `solo ${NAMES.length}`);
  assert.ok(NAMES.includes('get_state') && NAMES.includes('report_error'));
});

test('el bundle de main.tsx compila con los alias sin imports sin resolver', { skip }, async () => {
  const { bundleOptions } = await import(pathToFileURL(join(preview, 'serve.mjs')).href + '?lib');
  const r = await esbuild.build({ ...bundleOptions(esbuild), write: false, logLevel: 'silent' });
  assert.equal(r.errors.length, 0);
  assert.match(r.outputFiles[0].text, /Content/);
});

// Renderiza cada pestaña de verdad (renderToString de react-dom del hub) con los datos de cada estado. Compilar no basta:
// dos copias de React (react-icons resuelve el suyo por pnpm) solo fallan al pintar, con «Objects are not valid as a React child».
test('cada pestaña se pinta en cada estado sin lanzar y con una sola copia de React', { skip, timeout: 60000 }, async () => {
  const src = (f) => JSON.stringify(join(here, '../src', f));
  const entry = `
    import { renderToString } from 'react-dom/server';
    import { createElement as h } from 'react';
    import { setEstado } from ${JSON.stringify(join(preview, 'fakes/decky-api.ts'))};
    import { getState, getSyncState } from ${src('api/callables.ts')};
    import { shared } from ${src('state/shared.ts')};
    import { TabBar, Note } from ${src('components/ui.tsx')};
    import { ConnectionCheck } from ${src('components/ConnectionCheck.tsx')};
    import { HomeTab } from ${src('tabs/HomeTab.tsx')};
    import { GamesTab } from ${src('tabs/GamesTab.tsx')};
    import { SaveSuggestions, PendTab } from ${src('tabs/PendTab.tsx')};
    import { SettingsTab, PairingForm } from ${src('tabs/SettingsTab.tsx')};
    import { VersionTab } from ${src('tabs/VersionTab.tsx')};
    const no = () => {};
    export async function render(estado) {
      setEstado(estado);
      const state = await getState();
      const sync = await getSyncState();
      const gate = { link: state.status, online: true, outdated: false, playing: null, running: sync.running };
      const ctx = { state, sync, setSync: no, sh: shared, playing: null, outdated: false, online: true, gate, preparing: false, setTab: no, syncAllClick: no, syncRestClick: no, cancel: no, run: () => no, names: {} };
      const settings = { ctx, url: state.hub_url, setUrl: no, urlError: null, name: state.device_name, setName: no, nameError: null, busy: false, saveName: no, showUnconfigured: true, changeShowUnconfigured: no, lookup: true, changeLookup: no, link: no, check: no, ping: null, askUnlink: no };
      const tabs = {
        barra: h(TabBar, { tab: 'home', onTab: no, disabled: () => false, dots: () => null }),
        inicio: h(HomeTab, { ctx, form: null }),
        juegos: h(GamesTab, { ctx }),
        juegosGeneral: h(GamesTab, { ctx: { ...ctx, sync: { ...sync, games: sync.games.map((g) => ({ ...g, state: 'up_to_date' })) } } }),
        sugerencias: h(SaveSuggestions, { sync, setSync: no, editing: {}, openForm: no, closeForm: no }),
        pendientes: h(PendTab, { ctx, showUnconfigured: true, onShow: no, editing: {} }),
        ajustes: h(SettingsTab, settings),
        version: h(VersionTab, { ctx }),
        conexion: h(ConnectionCheck, { check: no, ping: 'Conectado de prueba', disabled: false }),
        esperando: h(PairingForm, { state: { ...state, status: 'waiting', code: '4F7K-29QX', seconds_left: 60 }, url: state.hub_url, setUrl: no, urlError: null, name: state.device_name, setName: no, nameError: null, busy: false, link: no, cancel: no }),
        ayuda: h(Note, { kind: 'help' }, 'texto de ayuda'),
        vincular: h(PairingForm, { state, url: state.hub_url, setUrl: no, urlError: null, name: state.device_name, setName: no, nameError: null, busy: false, link: no, cancel: no }),
      };
      return Object.fromEntries(Object.entries(tabs).map(([k, v]) => [k, renderToString(v)]));
    }`;
  const { bundleOptions } = await import(pathToFileURL(join(preview, 'serve.mjs')).href + '?lib');
  const r = await esbuild.build({ ...bundleOptions(esbuild), entryPoints: undefined, stdin: { contents: entry, resolveDir: preview, loader: 'tsx' }, platform: 'node', format: 'cjs', sourcemap: false, metafile: true, logLevel: 'silent' });
  const reacts = Object.keys(r.metafile.inputs).filter((k) => /(^|\/)react\/index\.js$/.test(k));
  assert.equal(reacts.length, 1, `varias copias de React: ${reacts}`);
  const out = join(mkdtempSync(join(tmpdir(), 'pv-')), 'render.cjs');
  writeFileSync(out, r.outputFiles[0].text);
  const { render } = createRequire(import.meta.url)(out);
  for (const estado of ESTADOS) {
    const html = await render(estado);
    for (const [tab, h] of Object.entries(html)) assert.ok(h.length > 0, `${estado}/${tab} vacío`);
    assert.ok(html.conexion.includes('Probar conexión') && html.conexion.includes('Conectado de prueba') && html.conexion.includes('role="status"'), 'ConnectionCheck: botón y estado');
    assert.ok(html.inicio.includes('Probar conexión'), 'Inicio usa ConnectionCheck');
    assert.ok(html.ajustes.includes('Estado') && html.vincular.includes('Estado'), 'fila «Estado» en Ajustes y en Vincular');
    assert.match(html.esperando, /<div style="[^"]*white-space:nowrap[^"]*">4F7K-29QX</, 'el código de emparejamiento no se parte en líneas');
    assert.ok(html.ayuda.includes('font-size:0.9em') && html.ayuda.includes('opacity:0.75') && !html.ayuda.includes('role='), 'Note help: estilo de ayuda y sin role');
    assert.ok(estado === 'sin-vincular' || html.ajustes.includes('Probar conexión'), 'Ajustes usa ConnectionCheck');
    // Cada mensaje una sola vez: la última sincronización va en una línea y el error del juego solo en su tarjeta
    assert.ok(!html.juegos.includes('Última sincronización: hace'), `${estado}: línea de fecha suelta`);
    // un error general sin tarjeta que lo muestre sigue saliendo arriba
    if (estado === 'error') assert.equal(html.juegosGeneral.split('El hub respondió con un error inesperado').length - 1, 1, 'error general desaparecido');
    if (estado === 'error') assert.equal((html.juegos.match(/Última sincronización: subido \(\d ficheros\), /g) ?? []).length, 1, 'última sincronización');
    if (estado === 'error') { const i = [...html.juegos.matchAll(/El hub respondió con un error inesperado/g)].map((m) => html.juegos.slice(m.index - 300, m.index + 60)); assert.equal(i.length, 1, 'error del juego repetido en Juegos:\n' + i.join('\n----\n')); }
  }
});

test('confirm() pasa título, descripción, OK y «Cancelar» a ConfirmModal', { skip }, async () => {
  // @decky/ui falso, salvo showModal: guarda el elemento en vez de pintarlo en un DOM
  const dir = mkdtempSync(join(tmpdir(), 'pv-'));
  const stub = join(dir, 'ui-stub.tsx');
  writeFileSync(stub, `export * from ${JSON.stringify(join(preview, 'fakes/decky-ui.tsx'))}; export const showModal = (el: any) => { (globalThis as any).__modal = el; return { Close() {} }; };`);
  const { bundleOptions } = await import(pathToFileURL(join(preview, 'serve.mjs')).href + '?lib');
  const o = bundleOptions(esbuild);
  const entry = `import { confirm } from ${JSON.stringify(join(here, '../src/components/ui.tsx'))}; export { confirm };`;
  const r = await esbuild.build({ ...o, alias: { ...o.alias, '@decky/ui': stub }, entryPoints: undefined, stdin: { contents: entry, resolveDir: preview, loader: 'tsx' }, platform: 'node', format: 'cjs', sourcemap: false, logLevel: 'silent' });
  const out = join(dir, 'confirm.cjs');
  writeFileSync(out, r.outputFiles[0].text);
  const { confirm } = createRequire(import.meta.url)(out);
  let ok = 0;
  confirm({ title: 'T', description: 'D', ok: 'Sí' }, () => ok++);
  const p = globalThis.__modal.props;
  assert.deepEqual([p.strTitle, p.strDescription, p.strOKButtonText, p.strCancelButtonText], ['T', 'D', 'Sí', 'Cancelar']);
  p.onOK();
  assert.equal(ok, 1);
});

test('ninguna pestaña importa de otra pestaña', () => {
  const dir = join(here, '../src/tabs');
  const bad = [];
  for (const f of readdirSync(dir).filter((n) => /\.tsx?$/.test(n))) {
    for (const m of readFileSync(join(dir, f), 'utf8').matchAll(/from\s+["']\.\/([A-Za-z]+)["']/g)) if (m[1] !== 'ctx') bad.push(`${f} -> ./${m[1]}`);
  }
  assert.deepEqual(bad, []);
});

test('cada callable tiene respuesta en cada estado', { skip }, async () => {
  const { makeBackend } = await loadBackend();
  for (const estado of ESTADOS) {
    const b = makeBackend(estado);
    for (const name of NAMES) {
      assert.ok(b.has(name), `${estado}: sin respuesta para ${name}`);
      const v = await b.call(name, []);
      assert.notEqual(v, undefined, `${estado}: ${name} devuelve undefined`);
    }
  }
});

test('cada estado da un getState y juegos coherentes', { skip }, async () => {
  const { makeBackend } = await loadBackend();
  const st = {};
  for (const e of ESTADOS) {
    const b = makeBackend(e);
    st[e] = { s: await b.call('get_state', []), sync: await b.call('get_sync_state', []) };
  }
  assert.notEqual(st['sin-vincular'].s.status, 'linked');
  assert.equal(st['sin-vincular'].sync.games.length, 0);
  for (const e of ESTADOS.slice(1)) {
    assert.equal(st[e].s.status, 'linked', e);
    assert.ok(st[e].sync.games.length > 0, e);
  }
  assert.ok(st['conflicto'].sync.games.some((g) => g.state === 'conflict'));
  assert.ok(st['error'].sync.games.some((g) => g.state === 'error'));
  assert.equal(st['sincronizando'].sync.running, true);
  assert.equal(st['vinculado'].sync.running, false);
});

test('los contadores avanzan entre llamadas', { skip }, async () => {
  const { makeBackend } = await loadBackend();
  const b = makeBackend('sincronizando');
  const a = (await b.call('get_sync_state', [])).done;
  const c = (await b.call('get_sync_state', [])).done;
  assert.ok(c > a, `${a} -> ${c}`);
  const p = makeBackend('sin-vincular');
  await p.call('start_pairing', []);
  const x = (await p.call('get_state', [])).seconds_left;
  const y = (await p.call('get_state', [])).seconds_left;
  assert.notEqual(x, y);
});

test('los pendientes de Inicio cambian con el tiempo (vinculado)', { skip }, async () => {
  const { makeBackend } = await loadBackend();
  const seen = new Set();
  for (let t = 0; t < 6; t++) {
    const { games } = await makeBackend('vinculado', () => t * 4000).call('get_sync_state', []);
    seen.add(games.map((g) => g.state).join());
  }
  assert.ok(seen.size > 1, 'los estados de los juegos no varían con el reloj');
});

test('serve.mjs arranca, sirve la página y el bundle con Content', { skip, timeout: 60000 }, async () => {
  const port = await freePort();
  const child = spawn(process.execPath, ['--no-liftoff', join(preview, 'serve.mjs')], { env: { ...process.env, PORT: String(port) }, stdio: ['ignore', 'pipe', 'pipe'] });
  let out = '';
  child.stdout.on('data', (d) => (out += d));
  child.stderr.on('data', (d) => (out += d));
  try {
    for (let i = 0; i < 100 && !out.includes('http://'); i++) await new Promise((r) => setTimeout(r, 200));
    assert.ok(out.includes(`http://localhost:${port}`), out);
    const base = `http://127.0.0.1:${port}`;
    const page = await fetch(base + '/');
    assert.equal(page.status, 200);
    const html = await page.text();
    const js = html.match(/src="([^"]+\.js)"/)?.[1];
    assert.ok(js, 'la página no enlaza un .js');
    const r = await fetch(new URL(js, base + '/'));
    assert.equal(r.status, 200);
    assert.match(await r.text(), /Content/);
    // No sirve ficheros fuera de la página y el bundle
    for (const p of ['/../package.json', '/%2e%2e/main.py', '/main.tsx']) assert.equal((await fetch(base + p)).status, 404, p);
  } finally {
    child.kill();
  }
});

test('.dockerignore excluye checkpoint-deck/dev', () => {
  const lines = readFileSync(join(here, '../../.dockerignore'), 'utf8').split('\n').map((l) => l.trim());
  assert.ok(lines.includes('checkpoint-deck/dev'));
});

test('WRAP, MONO y MUTED parten solo por overflowWrap, sin break-all', () => {
  const ui = readFileSync(join(here, '../src/components/ui.tsx'), 'utf8');
  const wrap = ui.match(/export const WRAP = \{[^}]*\}/)[0];
  assert.match(wrap, /overflowWrap: "anywhere"/);
  assert.doesNotMatch(wrap, /break-all/);
  for (const n of ['MONO', 'MUTED']) assert.match(ui, new RegExp(`export const ${n} = \\{ \\.\\.\\.WRAP`));
});

// Barra de pestañas: contador en línea tras la etiqueta; pestaña desactivada con candado y texto legible.
test('TabBar: contador en línea y pestaña desactivada con candado', { skip, timeout: 60000 }, async () => {
  const entry = `
    import { renderToString } from 'react-dom/server';
    import { createElement as h } from 'react';
    import { TabBar } from ${JSON.stringify(join(here, '../src/components/ui.tsx'))};
    import { LOCKED_TAB_LABEL } from ${JSON.stringify(join(here, '../src/texts.ts'))};
    const no = () => {};
    export const label = LOCKED_TAB_LABEL;
    export const html = renderToString(h(TabBar, { tab: 'home', onTab: no, disabled: (t) => t === 'games', dots: (t) => (t === 'pend' ? { kind: 'count', n: 3, label: '3 pendientes' } : null) }));`;
  const { bundleOptions } = await import(pathToFileURL(join(preview, 'serve.mjs')).href + '?lib');
  const r = await esbuild.build({ ...bundleOptions(esbuild), entryPoints: undefined, stdin: { contents: entry, resolveDir: preview, loader: 'tsx' }, platform: 'node', format: 'cjs', sourcemap: false, logLevel: 'silent' });
  const out = join(mkdtempSync(join(tmpdir(), 'pv-')), 'bar.cjs');
  writeFileSync(out, r.outputFiles[0].text);
  const { html, label } = createRequire(import.meta.url)(out);
  assert.equal(label, 'Disponible al vincular la Deck');
  const count = html.match(/Pendientes<span[^>]*aria-label="3 pendientes"[^>]*>/);
  assert.ok(count, 'el contador no va justo tras la etiqueta');
  assert.ok(!/position:\s*absolute/.test(count[0]), 'el contador sigue absoluto');
  const games = html.match(/<button[^>]*data-tab="games"[^>]*>.*?<\/button>/)[0];
  assert.ok(games.includes(`aria-label="${label}"`), 'sin candado en la pestaña desactivada');
  assert.ok(!html.match(/<button[^>]*data-tab="home"[^>]*>.*?<\/button>/)[0].includes(label), 'candado en pestaña activa');
});

// Escala tipográfica, filas y avisos compartidos, pestaña desactivada legible.
async function bundleUi(body) {
  const entry = `
    import { renderToString } from 'react-dom/server';
    import { createElement as h } from 'react';
    import * as ui from ${JSON.stringify(join(here, '../src/components/ui.tsx'))};
    const no = () => {};
    ${body}`;
  const { bundleOptions } = await import(pathToFileURL(join(preview, 'serve.mjs')).href + '?lib');
  const r = await esbuild.build({ ...bundleOptions(esbuild), entryPoints: undefined, stdin: { contents: entry, resolveDir: preview, loader: 'tsx' }, platform: 'node', format: 'cjs', sourcemap: false, logLevel: 'silent' });
  const out = join(mkdtempSync(join(tmpdir(), 'pv-')), 'ui.cjs');
  writeFileSync(out, r.outputFiles[0].text);
  return createRequire(import.meta.url)(out);
}

test('TYPE: siete tipos y solo pesos 400 y 700', { skip, timeout: 60000 }, async () => {
  const { TYPE, SPACE } = await bundleUi('export const TYPE = ui.TYPE; export const SPACE = ui.SPACE;');
  assert.deepEqual(Object.keys(TYPE).sort(), ['code', 'help', 'label', 'mono', 'normal', 'subtitle', 'title']);
  for (const t of Object.values(TYPE)) {
    assert.match(t.fontSize, /^[\d.]+em$/);
    assert.ok([400, 700].includes(t.fontWeight), `peso ${t.fontWeight}`);
  }
  assert.deepEqual(Object.values(SPACE).sort((a, b) => a - b), [4, 8, 16]);
});

test('InfoRow y Callout: título, valor y borde de color', { skip, timeout: 60000 }, async () => {
  const { row, stacked, call } = await bundleUi(`
    export const row = renderToString(h(ui.InfoRow, { title: 'Juego A', value: 'Subiendo', tone: 'info', strong: true }));
    export const stacked = renderToString(h(ui.InfoRow, { title: 'Instalada', value: '1.2.3', stacked: true }));
    export const call = renderToString(h(ui.Callout, { tone: 'warn', title: 'Aviso X' }, h('span', null, 'Cuerpo Y')));`);
  assert.match(row, /Juego A/);
  assert.match(row, /Subiendo/);
  assert.match(stacked, /Instalada/);
  assert.match(stacked, /1\.2\.3/);
  assert.match(call, /Aviso X/);
  assert.match(call, /Cuerpo Y/);
  assert.match(call, /border-left:\s*4px solid #f2bd4b/);
});

test('TabBar: la pestaña desactivada lleva opacity 1', { skip, timeout: 60000 }, async () => {
  const { html } = await bundleUi(`export const html = renderToString(h(ui.TabBar, { tab: 'home', onTab: no, disabled: (t) => t === 'games', dots: () => null }));`);
  assert.match(html.match(/<button[^>]*data-tab="games"[^>]*>/)[0], /opacity:\s*1[;"]/);
});

test('Note: fila de texto con WRAP y role según el tipo', { skip, timeout: 60000 }, async () => {
  const { err, st, info } = await bundleUi(`
    export const err = renderToString(h(ui.Note, { kind: 'error' }, 'Falló X'));
    export const st = renderToString(h(ui.Note, { kind: 'status' }, 'Cargando…'));
    export const info = renderToString(h(ui.Note, { kind: 'info' }, 'Ayuda Z'));`);
  assert.match(err, /role="alert"[^>]*>Falló X</);
  assert.match(st, /role="status"[^>]*>Cargando…</);
  assert.doesNotMatch(info, /role=/);
  for (const html of [err, st, info]) assert.match(html, /overflow-wrap:\s*anywhere/);
});

test('PathRow: ruta en monoespaciada, seleccionable y con etiqueta opcional', { skip, timeout: 60000 }, async () => {
  const { solo, con } = await bundleUi(`
    export const solo = renderToString(h(ui.PathRow, { path: '/home/deck/saves' }));
    export const con = renderToString(h(ui.PathRow, { label: 'Carpeta', path: '/x/y' }));`);
  assert.match(solo, /font-family:\s*monospace/);
  assert.match(solo, /user-select:\s*all/);
  assert.match(solo, />\/home\/deck\/saves</);
  assert.ok(!solo.includes('Carpeta'));
  assert.match(con, /Carpeta/);
  assert.match(con, />\/x\/y</);
});

test('BadgeField: etiqueta (la del badge si no se da), descripción e insignia', { skip, timeout: 60000 }, async () => {
  const { a, b } = await bundleUi(`
    const badge = { tone: 'ok', label: 'Al día' };
    export const a = renderToString(h(ui.BadgeField, { badge, description: 'Todo copiado' }));
    export const b = renderToString(h(ui.BadgeField, { badge, label: 'Mi Deck', description: 'Hub X' }));`);
  assert.match(a, /Al día.*Todo copiado/s);
  assert.ok((a.match(/Al día/g) ?? []).length === 2, 'etiqueta e insignia');
  assert.match(b, /Mi Deck/);
  assert.match(b, /Hub X/);
  assert.ok((b.match(/Al día/g) ?? []).length === 1, 'solo la insignia');
});

test('ValidatedField: campo de texto y, si hay error, su línea con role alert', { skip, timeout: 60000 }, async () => {
  const { ok, mal } = await bundleUi(`
    export const ok = renderToString(h(ui.ValidatedField, { label: 'Nombre X', description: 'Ayuda Y', value: 'v', onChange: no, error: null }));
    export const mal = renderToString(h(ui.ValidatedField, { label: 'Nombre X', value: 'v', onChange: no, error: 'Dirección no válida' }));`);
  assert.match(ok, /Nombre X/);
  assert.match(ok, /Ayuda Y/);
  assert.doesNotMatch(ok, /role="alert"/);
  assert.match(mal, /role="alert"[^>]*>Dirección no válida</);
});

test('HelpButtonRow: texto de ayuda y botón, con descripción opcional en el botón', { skip, timeout: 60000 }, async () => {
  const { a, b } = await bundleUi(`
    export const a = renderToString(h(ui.HelpButtonRow, { help: 'Ayuda Q', label: 'Pulsar R', onClick: no }));
    export const b = renderToString(h(ui.HelpButtonRow, { help: 'Ayuda Q', label: 'Pulsar R', onClick: no, disabled: true, description: 'Motivo S' }));`);
  assert.match(a, /Ayuda Q.*Pulsar R/s);
  assert.doesNotMatch(a, /disabled/);
  assert.match(b, /disabled/);
  assert.match(b, /Motivo S/);
});

test('runConnectionCheck: tras un fallo de testConnection el estado no queda en «Comprobando…»', { skip, timeout: 60000 }, async () => {
  const entry = `
    export { runConnectionCheck } from ${JSON.stringify(join(here, '../src/components/ConnectionCheck.tsx'))};
    export { VER_CHECKING, CONN_CHECK } from ${JSON.stringify(join(here, '../src/texts.ts'))};`;
  const { bundleOptions } = await import(pathToFileURL(join(preview, 'serve.mjs')).href + '?lib');
  const r = await esbuild.build({ ...bundleOptions(esbuild), entryPoints: undefined, stdin: { contents: entry, resolveDir: preview, loader: 'tsx' }, platform: 'node', format: 'cjs', sourcemap: false, logLevel: 'silent' });
  const out = join(mkdtempSync(join(tmpdir(), 'pv-')), 'cc.cjs');
  writeFileSync(out, r.outputFiles[0].text);
  const { runConnectionCheck, VER_CHECKING, CONN_CHECK } = createRequire(import.meta.url)(out);
  assert.equal(CONN_CHECK, 'Probar conexión');
  const pings = [];
  const busy = [];
  const errs = [];
  await runConnectionCheck((v) => pings.push(v), (v) => busy.push(v), { run: async () => { throw new Error('boom'); }, onError: (e) => errs.push(e) });
  assert.equal(pings[0], VER_CHECKING);
  assert.equal(pings.at(-1), null, 'se queda en «Comprobando…»');
  assert.deepEqual(busy, [true, false]);
  assert.equal(errs.length, 1);
});
