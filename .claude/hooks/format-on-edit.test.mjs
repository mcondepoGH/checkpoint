// Pruebas del hook format-on-edit.js: node --test .claude/hooks/format-on-edit.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync, chmodSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'format-on-edit.js');
const NODE_DIR = path.dirname(process.execPath);

// Binario simulado: anota su cwd y sus argumentos en `registro`.
function fake(ruta, registro) {
  mkdirSync(path.dirname(ruta), { recursive: true });
  writeFileSync(ruta, `#!/bin/sh\necho "$PWD|$*" >> "${registro}"\n`);
  chmodSync(ruta, 0o755);
}

function entorno(t) {
  const base = mkdtempSync(path.join(tmpdir(), 'fmt-hook-'));
  t.after(() => rmSync(base, { recursive: true, force: true }));
  const registro = path.join(base, 'registro.txt');
  const bin = path.join(base, 'bin');
  const write = (rel) => {
    const f = path.join(base, rel);
    mkdirSync(path.dirname(f), { recursive: true });
    writeFileSync(f, 'x');
    return f;
  };
  const run = (file, conPath = NODE_DIR) =>
    spawnSync('node', [HOOK], {
      input: JSON.stringify({ tool_input: { file_path: file } }),
      encoding: 'utf8',
      env: { ...process.env, PATH: conPath },
    });
  const llamadas = () => (existsSync(registro) ? readFileSync(registro, 'utf8').trim().split('\n').filter(Boolean) : []);
  return { base, registro, bin, write, run, llamadas, conRuff: [bin, NODE_DIR].join(path.delimiter) };
}

test('python del backend: ruff format con el fichero', (t) => {
  const e = entorno(t);
  fake(path.join(e.bin, 'ruff'), e.registro);
  const f = e.write('backend/app/x.py');
  const r = e.run(f, e.conRuff);
  assert.equal(r.status, 0);
  const l = e.llamadas();
  assert.equal(l.length, 1);
  assert.ok(l[0].endsWith(`|format ${f}`), l[0]);
  assert.ok(l[0].includes(path.join('backend')), l[0]);
});

test('python de checkpoint-client y checkpoint-core: ruff format', (t) => {
  const e = entorno(t);
  fake(path.join(e.bin, 'ruff'), e.registro);
  e.run(e.write('checkpoint-client/src/a.py'), e.conRuff);
  e.run(e.write('checkpoint-core/src/b.py'), e.conRuff);
  assert.equal(e.llamadas().length, 2);
});

test('python fuera de los componentes o sin ruff: no hace nada y sale 0', (t) => {
  const e = entorno(t);
  fake(path.join(e.bin, 'ruff'), e.registro);
  assert.equal(e.run(e.write('checkpoint-deck/x.py'), e.conRuff).status, 0);
  assert.equal(e.llamadas().length, 0);
  assert.equal(e.run(e.write('backend/y.py')).status, 0); // PATH sin ruff
  assert.equal(e.llamadas().length, 0);
});

test('frontend: prettier --write si existe node_modules/.bin/prettier', (t) => {
  const e = entorno(t);
  fake(path.join(e.base, 'frontend/node_modules/.bin/prettier'), e.registro);
  for (const rel of ['frontend/src/a.jsx', 'frontend/src/b.scss', 'frontend/vite.config.js', 'frontend/src/c.mjs']) {
    assert.equal(e.run(e.write(rel)).status, 0);
  }
  const l = e.llamadas();
  assert.equal(l.length, 4);
  assert.ok(l.every((x) => x.includes('|--write ')));
});

test('frontend: sin prettier, locales, node_modules y otras extensiones se ignoran', (t) => {
  const e = entorno(t);
  assert.equal(e.run(e.write('frontend/src/a.js')).status, 0); // sin prettier instalado
  fake(path.join(e.base, 'frontend/node_modules/.bin/prettier'), e.registro);
  e.run(e.write('frontend/src/shared/locales/es.json'));
  e.run(e.write('frontend/node_modules/x/y.js'));
  e.run(e.write('frontend/README.md'));
  e.run(e.write('docs/a.js'));
  assert.equal(e.llamadas().length, 0);
});

test('entradas raras no rompen: JSON inválido, sin ruta, fichero inexistente', (t) => {
  const e = entorno(t);
  assert.equal(spawnSync('node', [HOOK], { input: 'no json', encoding: 'utf8' }).status, 0);
  assert.equal(spawnSync('node', [HOOK], { input: '{"tool_input":{}}', encoding: 'utf8' }).status, 0);
  assert.equal(e.run(path.join(e.base, 'backend/no-existe.py')).status, 0);
});

test('frontend: solo formatea lo que cubre el script format de frontend/package.json', (t) => {
  const e = entorno(t);
  fake(path.join(e.base, 'frontend/node_modules/.bin/prettier'), e.registro);
  for (const rel of ['frontend/package.json', 'frontend/package-lock.json', 'frontend/src/data.json', 'frontend/test/a.js', 'frontend/scripts/b.js', 'frontend/other.mjs'])
    assert.equal(e.run(e.write(rel)).status, 0);
  assert.equal(e.llamadas().length, 0);
  for (const rel of ['frontend/src/x.jsx', 'frontend/test/a.mjs', 'frontend/scripts/b.mjs', 'frontend/eslint.config.js', 'frontend/vite.config.js'])
    e.run(e.write(rel));
  assert.equal(e.llamadas().length, 5);
});
