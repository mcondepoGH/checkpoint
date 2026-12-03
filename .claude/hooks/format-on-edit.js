#!/usr/bin/env node
// Hook PostToolUse (Edit|Write|MultiEdit): formatea el fichero editado con ruff (Python) o Prettier (frontend).
// Nunca bloquea: siempre exit 0 y errores en silencio. Sin dependencias.
// Pruebas: node --test .claude/hooks/format-on-edit.test.mjs

const { spawnSync } = require('node:child_process');
const { existsSync } = require('node:fs');
const path = require('node:path');

const TIMEOUT_MS = 15000;
const PY_DIRS = ['backend', 'checkpoint-client', 'checkpoint-core'];
const FRONT_EXT = /\.(js|jsx|mjs|scss|css|json)$/;

// Devuelve { raiz, resto } para el último segmento de la ruta absoluta que sea uno de `dirs`, o null.
function componente(file, dirs) {
  const partes = file.split('/');
  for (let i = partes.length - 2; i >= 0; i--) {
    if (dirs.includes(partes[i])) {
      return { raiz: partes.slice(0, i + 1).join('/') || '/', resto: partes.slice(i + 1) };
    }
  }
  return null;
}

function ejecutar(cmd, args, cwd) {
  try {
    spawnSync(cmd, args, { cwd, timeout: TIMEOUT_MS, stdio: 'ignore' });
  } catch {
    /* silencio */
  }
}

function enPath(nombre) {
  for (const d of (process.env.PATH || '').split(path.delimiter)) {
    if (d && existsSync(path.join(d, nombre))) return true;
  }
  return false;
}

function formatear(file) {
  if (!path.isAbsolute(file) || !existsSync(file)) return;
  if (file.endsWith('.py')) {
    const c = componente(file, PY_DIRS);
    if (c && !c.resto.includes('node_modules') && enPath('ruff')) ejecutar('ruff', ['format', file], c.raiz);
    return;
  }
  if (FRONT_EXT.test(file)) {
    const c = componente(file, ['frontend']);
    if (!c || c.resto.includes('node_modules')) return;
    if (c.resto.join('/').startsWith('src/shared/locales/')) return; // Prettier los excluye (.prettierignore)
    const prettier = path.join(c.raiz, 'node_modules', '.bin', 'prettier');
    if (existsSync(prettier)) ejecutar(prettier, ['--write', file], c.raiz);
  }
}

let datos = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (datos += c));
process.stdin.on('end', () => {
  try {
    const file = JSON.parse(datos).tool_input.file_path;
    if (typeof file === 'string') formatear(file);
  } catch {
    /* silencio */
  }
  process.exit(0);
});
