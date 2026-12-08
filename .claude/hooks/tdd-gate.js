#!/usr/bin/env node
// Hook PreToolUse (Edit|Write|MultiEdit) del agente implementer: TDD. Antes de tocar código hay que haber escrito
// o modificado un fichero de test en esa misma sesión del subagente (marca en $TMPDIR/tdd-gate/<agent_id>).
// Solo se registra en el frontmatter de .claude/agents/implementer.md. Sin `agent_id` o sin ruta no decide nada.
// Sin dependencias. Un fallo del hook nunca bloquea. Pruebas: node --test .claude/hooks/tdd-gate.test.mjs

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const MOTIVO =
  'TDD: escribe o modifica primero el test que falla (rojo) y después el código. Si el cambio no admite test, explícalo en el informe y crea o ajusta igualmente la prueba que lo cubra.';

const esCodigo = (ruta) => /\.(py|jsx?|tsx?|mjs|cjs|mts|cts)$/i.test(ruta);
// Clasifica sobre la ruta relativa a la base del proyecto; fuera de ella, solo por el nombre del fichero.
const esTest = (ruta, base) => {
  const rel = path.relative(base, path.resolve(base, ruta));
  const dentro = !rel.startsWith('..') && !path.isAbsolute(rel);
  const partes = (dentro ? rel : path.basename(ruta)).split(/[\\/]/);
  const nombre = partes[partes.length - 1];
  return (
    partes.slice(0, -1).some((p) => ['tests', 'test', '__tests__'].includes(p)) ||
    /^test_.*\.py$|_test\.py$|\.test\.[^.]+$|\.spec\.[^.]+$/.test(nombre)
  );
};

let datos = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (datos += c));
process.stdin.on('end', () => {
  try {
    const j = JSON.parse(datos);
    const ruta = (j.tool_input || {}).file_path;
    if (!j.agent_id || typeof ruta !== 'string' || !ruta) process.exit(0);
    const marca = path.join(os.tmpdir(), 'tdd-gate', String(j.agent_id).replace(/[^A-Za-z0-9_-]/g, '_'));
    const base = path.resolve(process.env.CLAUDE_PROJECT_DIR || j.cwd || process.cwd());
    if (esTest(ruta, base)) {
      if (!esCodigo(ruta)) process.exit(0);
      fs.mkdirSync(path.dirname(marca), { recursive: true });
      fs.writeFileSync(marca, '');
    } else if (esCodigo(ruta) && !fs.existsSync(marca)) {
      process.stdout.write(
        JSON.stringify({
          hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: MOTIVO },
        }) + '\n',
      );
    }
  } catch {
    // error del hook: no bloquear
  }
  process.exit(0);
});
