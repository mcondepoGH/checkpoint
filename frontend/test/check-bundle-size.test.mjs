// Carga inicial del bundle: suma de lo que dist/index.html referencia directamente (scripts, CSS y modulepreload).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { initialFiles, initialSize } from '../scripts/check-bundle-size.mjs';

function fakeDist(html, files) {
  const dist = fs.mkdtempSync(path.join(os.tmpdir(), 'cp-dist-'));
  if (html !== null) fs.writeFileSync(path.join(dist, 'index.html'), html);
  for (const [name, size] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(dist, name)), { recursive: true });
    fs.writeFileSync(path.join(dist, name), 'x'.repeat(size));
  }
  return dist;
}

const HTML = `<!doctype html><html><head>
<script type="module" crossorigin src="/assets/index-a.js"></script>
<link rel="modulepreload" crossorigin href="/assets/vendor-b.js">
<link rel="stylesheet" crossorigin href="/assets/index-c.css">
<link rel="icon" href="/favicon.svg">
<link rel="stylesheet" href="https://fonts.example.com/x.css">
<script src="https://cdn.example.com/y.js"></script>
</head><body></body></html>`;

test('suma scripts, modulepreload y CSS e ignora chunks no referenciados, iconos y URLs externas', () => {
  const dist = fakeDist(HTML, {
    'assets/index-a.js': 100,
    'assets/vendor-b.js': 200,
    'assets/index-c.css': 30,
    'assets/lazy-d.js': 5000,
    'favicon.svg': 7,
  });
  assert.deepEqual(initialFiles(dist).sort(), ['assets/index-a.js', 'assets/index-c.css', 'assets/vendor-b.js']);
  assert.equal(initialSize(dist), 330);
});

test('falla con mensaje claro si falta index.html', () => {
  assert.throws(() => initialSize(fakeDist(null, {})), /index\.html/);
});

test('falla con mensaje claro si falta un fichero referenciado', () => {
  assert.throws(() => initialSize(fakeDist(HTML, { 'assets/index-a.js': 1 })), /vendor-b\.js/);
});
