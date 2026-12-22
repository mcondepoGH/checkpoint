// Tipografía: tamaños y grosores salen de la escala ($fs-* / $fw-*), nunca de literales en las hojas de estilo.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as sass from 'sass';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const src = path.join(root, 'src');
const SCALE = path.join(src, 'app/styles/_variables.scss');

const token = (name) => String.raw`(?:#\{\s*(?:[\w-]+\.)?\$${name}\s*\}|(?:[\w-]+\.)?\$${name}|var\(\s*--[\w-]+\s*\))`;
const allowed = (name) => new RegExp(`^(?:inherit|initial|unset|revert|${token(name)})$`);
const ALLOWED = {
  'font-size': allowed(String.raw`fs-[\w-]+`),
  'font-weight': allowed(String.raw`fw-[\w-]+`),
  font: /^(?:inherit|initial|unset|revert)$/,
};
const ANY_TOKEN = token(String.raw`[\w-]+`);
// En `font:` solo valen la escala y las variables de familia.
const FONT_TOKEN = token(String.raw`(?:fs-[\w-]+|fw-[\w-]+|font|display|mono)(?![\w-])`);
const WEIGHT_WORD = /^(?:bold|bolder|lighter|normal)$/i;
const SIZE_WORD = /^(?:(?:xx?x?-)?(?:small|large)|medium|smaller|larger)$/i;

// Borra comentarios conservando los saltos de línea; cadenas y url() se respetan (su `//` no es comentario).
const stripComments = (text) =>
  text.replace(
    /("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|url\([^)\n]*\))|\/\*[\s\S]*?\*\/|\/\/[^\n]*/g,
    (m, opaque) => opaque ?? m.replace(/[^\n]/g, ''),
  );

// Corta en el `)` que cierra un mapa o @include y, salvo en `font:` (lista de familias), en la coma.
function cutValue(raw, prop) {
  let depth = 0;
  for (let i = 0; i < raw.length; i++) {
    if (raw[i] === '(') depth++;
    else if (raw[i] === ')' && depth-- === 0) return raw.slice(0, i);
    else if (raw[i] === ',' && depth === 0 && prop !== 'font') return raw.slice(0, i);
  }
  return raw;
}

// En `font:` solo importan peso y tamaño: se quitan familia entre comillas, interlineado y tokens.
function shorthandLiterals(value) {
  const rest = value
    .replace(/"[^"]*"|'[^']*'/g, ' ')
    .replace(new RegExp(String.raw`\/\s*(?:${ANY_TOKEN}|normal\b|[\d.]+[a-z%]*)`, 'gi'), ' ')
    .replace(new RegExp(FONT_TOKEN, 'g'), ' ')
    .replace(/#\{|\}/g, ' ');
  return rest.split(/[\s,()]+/).flatMap((word) => {
    if (WEIGHT_WORD.test(word) || /^\d+$/.test(word)) return [{ kind: 'weight', literal: word }];
    if (word.includes('$') || SIZE_WORD.test(word) || /^\d*\.?\d+(?:[a-z]+|%)?$/i.test(word)) return [{ kind: 'size', literal: word }];
    return [];
  });
}

function findLiterals(text) {
  const clean = stripComments(text);
  const found = [];
  // `font: {` (propiedad anidada) se rechaza entero: esconde `size:` y `weight:`.
  const declarations = /(?<![-\w$])(font-size|font-weight|font)\s*:(\s*\{|(?:#\{[^}]*\}|[^;{}])*)/g;
  for (const m of clean.matchAll(declarations)) {
    const [, prop, raw] = m;
    const value = cutValue(raw, prop)
      .replace(/!important/, '')
      .trim();
    if (!value || ALLOWED[prop].test(value)) continue;
    const line = clean.slice(0, m.index).split('\n').length;
    let literals = [{ kind: prop === 'font-weight' ? 'weight' : 'size', literal: value }];
    if (prop === 'font' && value !== '{') literals = shorthandLiterals(value);
    for (const { kind, literal } of literals) found.push({ line, kind, text: `${prop}: ${literal}` });
  }
  return found;
}

const files = fs
  .readdirSync(src, { recursive: true })
  .filter((f) => /\.s?css$/.test(f))
  .map((f) => path.join(src, f))
  .filter((f) => f !== SCALE);

const offenders = (kind) =>
  files.flatMap((file) =>
    findLiterals(fs.readFileSync(file, 'utf8'))
      .filter((f) => f.kind === kind)
      .map((f) => `${path.relative(root, file)}:${f.line} ${f.text}`),
  );

test('el recorrido encuentra hojas de estilo', () => {
  assert.ok(files.length > 0);
});

test('el detector rechaza literales', () => {
  for (const [css, kind] of [
    ['a { font-size: 0.85em; }', 'size'],
    ['a { font-size: 12px !important }', 'size'],
    ['a { font-size: small; }', 'size'],
    ['a { font-size: calc(#{v.$fs-body} + 1px); }', 'size'],
    ['a { font-size: var(--x, 12px); }', 'size'],
    ['a { font-weight: 700; }', 'weight'],
    ['a { font-weight: bold; }', 'weight'],
    ['a { font-weight: normal; }', 'weight'],
    ['a { font: 500 #{v.$fs-body}/ 1.45 v.$font; }', 'weight'],
    ['a { font: bold v.$fs-body v.$font; }', 'weight'],
    ['a { font: v.$fw-bold 14px/1.2 v.$mono; }', 'size'],
    ['a { font: { size: 12px; weight: 700; } }', 'size'],
    ['a { font: #{12px} x; }', 'size'],
    ['a { font: #{700} #{v.$fs-body} x; }', 'weight'],
    ['a { background: url(http://x/y.png); font-size: 12px; }', 'size'],
    ['$x: 13px; a { font-size: $x; }', 'size'],
    ['a { font-weight: v.$fs-body; }', 'weight'],
    ['a { font: $x v.$font; }', 'size'],
  ]) {
    assert.deepEqual(
      findLiterals(css).map((f) => f.kind),
      [kind],
      css,
    );
  }
});

test('el detector acepta tokens, herencia y comentarios', () => {
  for (const css of [
    'a { font-size: v.$fs-body; }',
    'a { font-size: $fs-body }',
    'a { font-size: #{v.$fs-body}; }',
    'a { font-size: var(--fs); }',
    'a { font-size: inherit; font-weight: initial; font: unset; }',
    'a { font: inherit; }',
    'a { font: v.$fw-normal #{v.$fs-body}/ 1.45 v.$font; }',
    'a { font-family: v.$font; }',
    'a { font-size: revert; font-weight: revert; font: revert; }',
    '$m: (font-size: v.$fs-body, font-weight: v.$fw-bold);',
    '@include t((font-size: v.$fs-body));',
    // Límite: no se revisan los argumentos con nombre propio de un mixin.
    '@include t($size: 12px);',
    '// font-size: 12px\n/* font-weight: 700;\n font: 500 1rem x */',
  ]) {
    assert.deepEqual(findLiterals(css), [], css);
  }
});

test('el detector indica la línea', () => {
  assert.equal(findLiterals('/* a\n b */\na {\n  font-weight: 700;\n}')[0].line, 4);
});

test('ningún tamaño de texto escrito a mano', () => {
  assert.deepEqual(offenders('size'), []);
});

test('ningún grosor de texto escrito a mano', () => {
  assert.deepEqual(offenders('weight'), []);
});

// Sin estas reglas manda la hoja del navegador: `b`/`strong` son `bolder` (900 dentro de 700) y `small` es `smaller`.
test('la hoja base fija con la escala el grosor de b y strong y el tamaño de small', () => {
  const { css } = sass.compile(path.join(src, 'app/styles/_base.scss'));
  const scale = fs.readFileSync(SCALE, 'utf8');
  const value = (name) => scale.match(new RegExp(String.raw`^\$${name}:\s*([^;]+);`, 'm'))[1];
  const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)];
  const declared = (tag, prop) =>
    rules
      .filter(([, selectors]) => selectors.split(',').some((s) => s.trim() === tag))
      .map(([, , body]) => body.match(new RegExp(String.raw`(?<![-\w])${prop}:\s*([^;]+);`))?.[1])
      .find(Boolean);
  assert.equal(declared('b', 'font-weight'), value('fw-bold'));
  assert.equal(declared('strong', 'font-weight'), value('fw-bold'));
  assert.equal(declared('small', 'font-size'), value('fs-hint'));
});
