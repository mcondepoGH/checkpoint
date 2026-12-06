// Pruebas del hook leader-no-code.js: node --test .claude/hooks/leader-no-code.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'leader-no-code.js');
const PROYECTO = '/workspace';
const HOME = '/home/coder';

function run(stdin) {
  return spawnSync('node', [HOOK], {
    input: stdin,
    encoding: 'utf8',
    env: { ...process.env, CLAUDE_PROJECT_DIR: PROYECTO, HOME },
  });
}
const call = (obj) => run(JSON.stringify({ cwd: PROYECTO, tool_name: 'Edit', ...obj }));
const denegado = (r) => {
  assert.equal(r.status, 0);
  const o = JSON.parse(r.stdout).hookSpecificOutput;
  assert.equal(o.hookEventName, 'PreToolUse');
  assert.equal(o.permissionDecision, 'deny');
  assert.match(o.permissionDecisionReason, /implementer/);
};
const permitido = (r) => {
  assert.equal(r.status, 0);
  assert.equal(r.stdout, '');
};

test('subagente con .py: permite', () => {
  permitido(call({ agent_id: 'a1', tool_input: { file_path: '/workspace/backend/app/x.py' } }));
});
test('principal con backend/app/x.py: deniega', () => {
  denegado(call({ tool_input: { file_path: '/workspace/backend/app/x.py' } }));
});
test('principal con docs/x.md: permite', () => {
  permitido(call({ tool_input: { file_path: '/workspace/docs/x.md' } }));
});
test('principal con .claude/hooks/x.js: permite', () => {
  permitido(call({ tool_input: { file_path: '/workspace/.claude/hooks/x.js' } }));
});
test('principal con memoria bajo $HOME/.claude: permite', () => {
  permitido(call({ tool_input: { file_path: '/home/coder/.claude/projects/-workspace/memory/x.md' } }));
});
test('principal con $HOME/.claude/x.js: permite', () => {
  permitido(call({ tool_input: { file_path: '/home/coder/.claude/hooks/x.js' } }));
});
test('principal con /tmp/x.py: permite', () => {
  permitido(call({ tool_input: { file_path: '/tmp/x.py' } }));
});
test('NotebookEdit en el proyecto: deniega', () => {
  denegado(call({ tool_name: 'NotebookEdit', tool_input: { notebook_path: '/workspace/n.ipynb' } }));
});
test('ruta relativa frontend/src/a.ts con cwd del proyecto: deniega', () => {
  denegado(call({ tool_input: { file_path: 'frontend/src/a.ts' } }));
});
test('ruta relativa docs/x.md: permite', () => {
  permitido(call({ tool_input: { file_path: 'docs/x.md' } }));
});
test('traversal ../ fuera de .claude: deniega', () => {
  denegado(call({ tool_input: { file_path: '/workspace/.claude/../backend/x.py' } }));
});
test('stdin roto o vacío: permite', () => {
  permitido(run('no es json'));
  permitido(run(''));
});
test('sin ruta: permite', () => {
  permitido(call({ tool_input: {} }));
  permitido(run('{}'));
});
