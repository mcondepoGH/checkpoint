// Pruebas del hook tdd-gate.js: node --test .claude/hooks/tdd-gate.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'tdd-gate.js');

function run(stdin, tmp) {
  return spawnSync('node', [HOOK], { input: stdin, encoding: 'utf8', env: { ...process.env, TMPDIR: tmp, CLAUDE_PROJECT_DIR: '/workspace' } });
}
const tmp = () => mkdtempSync(path.join(tmpdir(), 'tddgate-'));
const call = (t, file, extra = {}) =>
  run(JSON.stringify({ cwd: '/workspace', tool_name: 'Edit', agent_id: 'ag1', tool_input: { file_path: file }, ...extra }), t);
const denegado = (r) => {
  assert.equal(r.status, 0);
  const o = JSON.parse(r.stdout).hookSpecificOutput;
  assert.equal(o.hookEventName, 'PreToolUse');
  assert.equal(o.permissionDecision, 'deny');
  assert.match(o.permissionDecisionReason, /^TDD: escribe o modifica primero el test que falla/);
};
const permitido = (r) => {
  assert.equal(r.status, 0);
  assert.equal(r.stdout, '');
};

test('código sin marca: deniega', () => {
  denegado(call(tmp(), '/workspace/backend/app/x.py'));
});
test('test y luego código: permite', () => {
  const t = tmp();
  permitido(call(t, '/workspace/backend/tests/test_x.py'));
  permitido(call(t, '/workspace/backend/app/x.py'));
});
test('la marca es por agent_id', () => {
  const t = tmp();
  permitido(call(t, '/workspace/frontend/src/a.test.js'));
  denegado(call(t, '/workspace/frontend/src/a.js', { agent_id: 'otro' }));
});
test('nombres de test: *_test.py, *.spec.ts, __tests__', () => {
  for (const f of ['/workspace/a_test.py', '/workspace/a.spec.ts', '/workspace/__tests__/a.js', '/workspace/test/a.mjs', '/w/a.test.mts']) {
    const t = tmp();
    permitido(call(t, f));
    permitido(call(t, '/w/src/code.ts'));
  }
});
test('md, json, yml, Dockerfile: permite sin marca', () => {
  const t = tmp();
  for (const f of ['/w/a.md', '/w/a.json', '/w/a.yml', '/w/Dockerfile', '/w/a.css', '/w/a.sh']) permitido(call(t, f));
});
test('sin agent_id: permite', () => {
  permitido(run(JSON.stringify({ tool_input: { file_path: '/w/a.py' } }), tmp()));
});
test('sin file_path: permite', () => {
  permitido(run(JSON.stringify({ agent_id: 'a', tool_input: {} }), tmp()));
});
test('JSON roto o vacío: permite', () => {
  permitido(run('no es json', tmp()));
  permitido(run('', tmp()));
});

test('tests en la ruta absoluta fuera del proyecto: no es test', () => {
  denegado(call(tmp(), '/home/x/tests/proj/app.py'));
});
test('ruta relativa con tests/: es test', () => {
  const t = tmp();
  permitido(call(t, 'backend/tests/test_x.py'));
  permitido(call(t, 'backend/app/x.py'));
});
test('contest.py y latest.js no son test', () => {
  denegado(call(tmp(), '/workspace/contest.py'));
  denegado(call(tmp(), '/workspace/latest.js'));
});
test('test que no es código no crea marca', () => {
  for (const f of ['/workspace/tests/data.json', '/workspace/tests/x.md', '/workspace/a.test.md']) {
    const t = tmp();
    permitido(call(t, f));
    denegado(call(t, '/workspace/app/x.py'));
  }
});
test('.mts y .cts son código', () => {
  denegado(call(tmp(), '/workspace/a.mts'));
  denegado(call(tmp(), '/workspace/a.cts'));
});
test('agent_id con ../ no escapa del directorio de marcas', () => {
  const t = tmp();
  permitido(call(t, '/workspace/tests/test_x.py', { agent_id: '../esc' }));
  assert.equal(existsSync(path.join(t, 'esc')), false);
  assert.equal(existsSync(path.join(t, 'tdd-gate', '___esc')), true);
  permitido(call(t, '/workspace/app/x.py', { agent_id: '../esc' }));
});
