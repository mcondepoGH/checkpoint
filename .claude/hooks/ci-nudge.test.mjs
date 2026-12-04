// Pruebas del hook ci-nudge.js: node --test .claude/hooks/ci-nudge.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'ci-nudge.js');
const run = (input) => spawnSync(process.execPath, [HOOK], { input, encoding: 'utf8' });
const prompt = (p) => run(JSON.stringify({ prompt: p }));

const CON_AVISO = [
  'Ha fallado el CI en main',
  'revisa el workflow de release',
  'falla el job backend',
  'han fallado los tests en GitHub Actions',
  'mira este fallo de ci',
  'Falla el test de frontend',
  'adjunto logs_12345.zip',
  'aquí va el zip de logs: /tmp/run-logs.zip',
  'GitHub Actions está en rojo',
];
for (const p of CON_AVISO) {
  test(`avisa: ${p}`, () => {
    const r = prompt(p);
    assert.equal(r.status, 0);
    const j = JSON.parse(r.stdout);
    assert.equal(j.hookSpecificOutput.hookEventName, 'UserPromptSubmit');
    assert.match(j.hookSpecificOutput.additionalContext, /ci-investigator/);
    assert.match(j.hookSpecificOutput.additionalContext, /rama antes de main/);
  });
}

const SIN_AVISO = [
  'añade un botón de guardar',
  'falla el login del usuario',
  'ha fallado la sincronización de la partida',
  'sube la versión',
  'Hay un specific problema con la facilidad de uso',
];
for (const p of SIN_AVISO) {
  test(`no avisa: ${p}`, () => {
    const r = prompt(p);
    assert.equal(r.status, 0);
    assert.equal(r.stdout, '');
  });
}

const RELAYADOS = [
  '[Subagent hand-back] El CI de main falla en el workflow release',
  '<agent-message from="implementer">han fallado los tests en GitHub Actions</agent-message>',
  '<task-notification>workflow de CI terminado</task-notification>',
  '[SYSTEM NOTIFICATION - NOT USER INPUT] falla el job backend del CI',
];
for (const p of RELAYADOS) {
  test(`no avisa en texto relayado: ${p.slice(0, 30)}`, () => {
    const r = prompt(p);
    assert.equal(r.status, 0);
    assert.equal(r.stdout, '');
  });
}

test('entrada inválida o sin prompt: salida vacía y exit 0', () => {
  for (const i of ['no json', '{}', JSON.stringify({ prompt: 3 })]) {
    const r = run(i);
    assert.equal(r.status, 0);
    assert.equal(r.stdout, '');
  }
});
