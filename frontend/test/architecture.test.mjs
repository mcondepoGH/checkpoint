// Estructura «react-modular» de src/ (ver docs/structure.md), comprobada leyendo rutas e imports:
//   app/              arranque, composición de pantallas y estilos globales (app/styles/ es el único sitio de SCSS global)
//   modules/<m>/      index.js (API pública), <Algo>Page.jsx, components/<Nombre>/, hooks/, api/, lib/
//   shared/           ui/<Nombre>/, hooks/, api/, lib/, locales/, assets/
// Reglas: 1) cada fichero vive en una de las tres capas y en una subcarpeta permitida; 2) los estilos solo en app/styles/
// o en la carpeta de su componente; 3) dirección de los imports: un módulo no importa otro módulo ni app/, shared/ no importa
// modules/ ni app/, y app/ solo importa un módulo por su index.js. Los estilos pueden usar @use de app/styles/ (tokens).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { SRC } from './helpers/bundle.mjs';

const walk = (d) =>
  fs.readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]));
const rel = (f) => path.relative(SRC, f).split(path.sep).join('/');

// Carpetas y ficheros de la estructura antigua que aún no se han migrado (se vacía al terminar la migración).
const LEGACY = new Set(['App.jsx', 'main.jsx', 'components', 'pages', 'hooks', 'lib', 'styles']);

const STYLE = /\.(?:scss|sass|css)$/;
const MODULE_ROOT_FILE = /^(?:index\.(?:js|jsx|mjs)|index\.test\.mjs|[A-Z][A-Za-z0-9]*Page\.jsx|[A-Z][A-Za-z0-9]*Page\.test\.mjs)$/;
const MODULE_DIRS = ['hooks', 'api', 'lib'];
const SHARED_DIRS = ['hooks', 'api', 'lib', 'locales', 'assets'];
const styleFits = (file, name) =>
  file === `${name}.scss` || file === `${name}.sass` || file === `${name}.css` || /^_[^/]+\.s[ac]ss$/.test(file);

/** Capa de una ruta relativa a src: { layer: 'app' | 'shared' | 'module', module? } o null (fuera de las capas). */
function layerOf(r) {
  const p = r.split('/');
  if (p.length < 2) return null;
  if (p[0] === 'app' || p[0] === 'shared') return { layer: p[0] };
  if (p[0] === 'modules') return { layer: 'module', module: p[1] };
  return null;
}

/** Reglas 1 y 2 sobre la ruta de un fichero (relativa a src). Devuelve un mensaje o null. */
function pathProblem(r) {
  const p = r.split('/');
  const style = STYLE.test(r);
  const notStyle = 'los estilos solo van en app/styles/ o en la carpeta de su componente (<Nombre>/<Nombre>.scss o un parcial _algo.scss)';
  if (p.length === 1) return 'fichero suelto en la raíz de src: va en app/, modules/<módulo>/ o shared/';
  if (p[0] === 'app') return style && !(p[1] === 'styles' && p.length >= 3) ? `estilo global fuera de app/styles/: ${notStyle}` : null;
  if (p[0] === 'modules') {
    if (p.length < 3) return 'un fichero suelto en modules/: cada módulo es una carpeta modules/<módulo>/';
    const rest = p.slice(2);
    if (rest.length === 1)
      return MODULE_ROOT_FILE.test(rest[0])
        ? null
        : 'en la raíz de un módulo solo van index.js y las <Algo>Page.jsx; lo demás, en components/, hooks/, api/ o lib/';
    if (rest[0] === 'components') {
      if (rest.length < 3) return 'un fichero suelto en components/: cada componente tiene su carpeta components/<Nombre>/';
      return style && !(rest.length === 3 && styleFits(rest[2], rest[1])) ? notStyle : null;
    }
    if (MODULE_DIRS.includes(rest[0])) return style ? notStyle : null;
    return `carpeta «${rest[0]}» no permitida en un módulo (solo components/, hooks/, api/, lib/)`;
  }
  if (p[0] === 'shared') {
    if (p.length < 3) return 'un fichero suelto en shared/: usa ui/, hooks/, api/, lib/, locales/ o assets/';
    if (p[1] === 'ui') {
      if (p.length < 4) return 'un fichero suelto en shared/ui/: cada componente tiene su carpeta shared/ui/<Nombre>/';
      return style && !(p.length === 4 && styleFits(p[3], p[2])) ? notStyle : null;
    }
    if (SHARED_DIRS.includes(p[1])) return style ? notStyle : null;
    return `carpeta «${p[1]}» no permitida en shared/ (solo ui/, hooks/, api/, lib/, locales/, assets/)`;
  }
  return `carpeta «${p[0]}» fuera de app/, modules/ y shared/`;
}

const JS_SPEC = /(?:\bfrom|\bimport)\s*\(?\s*(['"])([^'"\n]+)\1/g;
const SCSS_SPEC = /@(?:use|forward|import)\s+(['"])([^'"\n]+)\1/g;

/** Especificadores de import internos de un fichero, resueltos a ruta relativa a src (alias #src/ y relativos). */
function importsOf(file) {
  const src = fs.readFileSync(file, 'utf8');
  const style = STYLE.test(file);
  const out = [];
  for (const m of src.matchAll(style ? SCSS_SPEC : JS_SPEC)) {
    const spec = m[2];
    let target = null;
    if (spec.startsWith('#src/')) target = spec.slice(5);
    else if (spec.startsWith('.') || (style && !/^(?:sass:|[a-z][a-z0-9+.-]*:|\/)/i.test(spec)))
      target = rel(path.resolve(path.dirname(file), spec));
    if (target !== null && !target.startsWith('..')) out.push({ spec, target });
  }
  return out;
}

const isModuleIndex = (t) => /^modules\/[^/]+(?:\/index(?:\.[a-z]+)?)?\/?$/.test(t);

/** Regla 3: problema del import `from` -> `to` (rutas relativas a src) o null. */
function importProblem(from, to, style) {
  const a = layerOf(from);
  const b = layerOf(to);
  if (!a || !b) return null;
  if (style && (to === 'app/styles' || to.startsWith('app/styles/'))) return null;
  if (a.layer === 'module') {
    if (b.layer === 'module' && b.module !== a.module)
      return `el módulo «${a.module}» importa el módulo «${b.module}»; lo compartido va en shared/ y la composición en app/`;
    if (b.layer === 'app') return 'un módulo no importa app/';
    return null;
  }
  if (a.layer === 'shared') return b.layer === 'shared' ? null : `shared/ no importa ${b.layer === 'app' ? 'app/' : 'modules/'}`;
  if (b.layer === 'module' && !isModuleIndex(to)) return `app/ solo importa un módulo por modules/${b.module}/index.js`;
  return null;
}

const FILES = walk(SRC)
  .map(rel)
  .filter((r) => !LEGACY.has(r.split('/')[0]));

test('cada fichero de src/ vive en app/, modules/<m>/ o shared/, en una subcarpeta permitida', () => {
  const bad = FILES.map((r) => [r, pathProblem(r)])
    .filter(([, m]) => m)
    .map(([r, m]) => `${r}: ${m}`);
  assert.deepEqual(bad, []);
});

test('los imports respetan la dirección app -> modules -> shared (sin cruces entre módulos)', () => {
  const bad = [];
  for (const r of FILES.filter((x) => /\.(?:js|jsx|mjs|scss|sass|css)$/.test(x))) {
    for (const { spec, target } of importsOf(path.join(SRC, r))) {
      const m = importProblem(r, target, STYLE.test(r));
      if (m) bad.push(`${r} importa ${spec}: ${m}`);
    }
  }
  assert.deepEqual(bad, []);
});

test('shared/lib y shared/api no importan React', () => {
  const bad = [];
  for (const r of FILES.filter((x) => /^shared\/(?:lib|api)\/(?!.*\.test\.mjs$).*\.js$/.test(x))) {
    for (const m of fs.readFileSync(path.join(SRC, r), 'utf8').matchAll(JS_SPEC))
      if (/^react(-dom)?(\/|$)/.test(m[2])) bad.push(`${r}: importa ${m[2]}`);
  }
  assert.deepEqual(bad, []);
});

test('el comprobador clasifica rutas e imports', () => {
  assert.equal(pathProblem('modules/sync/SyncPage.jsx'), null);
  assert.equal(pathProblem('modules/sync/components/PlayingBars/PlayingBars.scss'), null);
  assert.ok(pathProblem('modules/sync/Helper.jsx'));
  assert.ok(pathProblem('modules/sync/components/PlayingBars/Other.scss'));
  assert.ok(pathProblem('shared/styles/x.js'));
  assert.ok(pathProblem('shared/ui/Button.jsx'));
  assert.ok(pathProblem('app/foo.scss'));
  assert.equal(pathProblem('app/styles/main.scss'), null);
  assert.ok(importProblem('modules/a/index.js', 'modules/b/index.js', false));
  assert.ok(importProblem('modules/a/index.js', 'app/App.jsx', false));
  assert.ok(importProblem('shared/lib/x.js', 'modules/a/index.js', false));
  assert.ok(importProblem('app/App.jsx', 'modules/a/lib/x.js', false));
  assert.equal(importProblem('app/App.jsx', 'modules/a/index.js', false), null);
  assert.equal(importProblem('modules/a/components/X/X.scss', 'app/styles/variables', true), null);
  assert.ok(importProblem('modules/a/components/X/X.jsx', 'app/styles/variables', false));
});
