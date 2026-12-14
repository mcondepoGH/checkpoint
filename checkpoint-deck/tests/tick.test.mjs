// Reloj compartido de 1 s (src/state/tick.ts). Se compila con el esbuild del frontend; sin él, se omite.
// Ejecutar: node --test tests/tick.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
let esbuild;
try {
  esbuild = createRequire(import.meta.url)(join(here, '../../frontend/node_modules/esbuild'));
} catch {
  /* sin esbuild: se omite */
}
const skip = esbuild ? false : 'falta ../frontend/node_modules/esbuild';

// Módulo nuevo por test (estado limpio) con setInterval/clearInterval falsos: cuenta intervalos vivos y permite disparar el tick.
async function load() {
  const out = join(mkdtempSync(join(tmpdir(), 'tk-')), 'tk.mjs');
  const r = await esbuild.build({ entryPoints: [join(here, '../src/state/tick.ts')], bundle: true, format: 'esm', write: false });
  writeFileSync(out, r.outputFiles[0].text);
  const live = new Map();
  let next = 1;
  const real = { si: globalThis.setInterval, ci: globalThis.clearInterval };
  globalThis.setInterval = (fn, ms) => (live.set(next, { fn, ms }), next++);
  globalThis.clearInterval = (id) => live.delete(id);
  const mod = await import(pathToFileURL(out) + '?' + Math.random());
  return { ...mod, live, fire: () => [...live.values()].forEach((t) => t.fn()), restore: () => Object.assign(globalThis, { setInterval: real.si, clearInterval: real.ci }) };
}

test('un solo intervalo de 1000 ms con varios suscriptores', { skip }, async () => {
  const t = await load();
  try {
    let a = 0, b = 0;
    t.subscribe(() => a++);
    t.subscribe(() => b++);
    assert.equal(t.live.size, 1);
    assert.equal([...t.live.values()][0].ms, 1000);
    t.fire();
    assert.deepEqual([a, b], [1, 1]);
  } finally {
    t.restore();
  }
});

test('se para al irse el último y rearranca con uno nuevo', { skip }, async () => {
  const t = await load();
  try {
    const u1 = t.subscribe(() => {});
    const u2 = t.subscribe(() => {});
    u1();
    assert.equal(t.live.size, 1);
    u2();
    u2(); // doble baja: inocua
    assert.equal(t.live.size, 0);
    t.subscribe(() => {});
    assert.equal(t.live.size, 1);
  } finally {
    t.restore();
  }
});

test('un suscriptor que lanza no impide a los demás', { skip }, async () => {
  const t = await load();
  try {
    let n = 0;
    t.subscribe(() => {
      throw new Error('boom');
    });
    t.subscribe(() => n++);
    t.fire();
    assert.equal(n, 1);
  } finally {
    t.restore();
  }
});

test('un suscriptor dado de baja durante la iteración no se llama', { skip }, async () => {
  const t = await load();
  try {
    let n = 0;
    let off2 = () => {};
    t.subscribe(() => off2());
    off2 = t.subscribe(() => n++);
    t.fire();
    assert.equal(n, 0);
  } finally {
    t.restore();
  }
});
