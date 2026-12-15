// Banco de pruebas visual del panel (dev/preview/). Sin Decky ni Steam: el panel real (src/Content.tsx) con imitaciones.
// Se compila con el esbuild del frontend del hub (../frontend/node_modules); sin él, se omite.
// Ejecutar: node --no-liftoff --test tests/preview.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { mkdtempSync, writeFileSync, readFileSync } from 'node:fs';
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
    import { TabBar } from ${src('components/ui.tsx')};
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
        sugerencias: h(SaveSuggestions, { sync, setSync: no, editing: {}, openForm: no, closeForm: no }),
        pendientes: h(PendTab, { ctx, showUnconfigured: true, onShow: no, editing: {} }),
        ajustes: h(SettingsTab, settings),
        version: h(VersionTab, { ctx }),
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
  }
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
