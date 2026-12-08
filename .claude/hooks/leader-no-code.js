#!/usr/bin/env node
// Hook PreToolUse (Edit|Write|MultiEdit|NotebookEdit): el líder (sesión principal) no escribe código.
// Con `agent_id` (llamada de un subagente) no decide nada. En la sesión principal permite `.md`, rutas bajo
// `.claude/` (del proyecto o de $HOME, mismo directorio montado), rutas fuera del proyecto y, en cualquier ruta,
// un Edit (o un MultiEdit con todas sus entradas) con old_string y new_string de 3 líneas o menos; el resto lo deniega.
// Sin dependencias. Un fallo del hook nunca bloquea. Pruebas: node --test .claude/hooks/leader-no-code.test.mjs

const path = require('node:path');
const os = require('node:os');

const MOTIVO =
  'El líder solo hace ediciones de ≤3 líneas con Edit; para el resto, delega en el agente implementer (Sonnet) con el plan y el contexto en el prompt.';

function dentro(ruta, base) {
  const rel = path.relative(base, ruta);
  return rel === '' || (!rel.startsWith('..') && !path.isAbsolute(rel));
}

function permitida(ruta, proyecto, home) {
  if (ruta.toLowerCase().endsWith('.md')) return true;
  if (dentro(ruta, path.join(proyecto, '.claude'))) return true;
  if (home && dentro(ruta, path.join(home, '.claude'))) return true;
  return !dentro(ruta, proyecto);
}

const corta = (e) =>
  !!e && typeof e.old_string === 'string' && e.old_string.length > 0 && typeof e.new_string === 'string' &&
  e.old_string.split('\n').length <= 3 && e.new_string.split('\n').length <= 3;

function edicionMinima(nombre, entrada) {
  if (nombre === 'Edit') return corta(entrada);
  if (nombre === 'MultiEdit') return Array.isArray(entrada.edits) && entrada.edits.length > 0 && entrada.edits.every(corta);
  return false;
}

let datos = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (datos += c));
process.stdin.on('end', () => {
  try {
    const j = JSON.parse(datos);
    if (j.agent_id) process.exit(0);
    const entrada = j.tool_input || {};
    const bruta = entrada.file_path || entrada.notebook_path;
    if (typeof bruta !== 'string' || !bruta) process.exit(0);
    const proyecto = path.resolve(process.env.CLAUDE_PROJECT_DIR || j.cwd || process.cwd());
    const ruta = path.resolve(j.cwd || proyecto, bruta);
    const home = process.env.HOME || os.homedir();
    if (permitida(ruta, proyecto, home) || edicionMinima(j.tool_name, entrada)) process.exit(0);
    process.stdout.write(
      JSON.stringify({
        hookSpecificOutput: {
          hookEventName: 'PreToolUse',
          permissionDecision: 'deny',
          permissionDecisionReason: MOTIVO,
        },
      }) + '\n',
    );
  } catch {
    // error del hook: no bloquear
  }
  process.exit(0);
});
