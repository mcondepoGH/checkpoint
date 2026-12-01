// Pruebas del hook deck-zip-guard.js: node --test .claude/hooks/deck-zip-guard.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'deck-zip-guard.js');

function run(stdin) {
  return spawnSync('node', [HOOK], { input: stdin, encoding: 'utf8' });
}
const cmd = (command) => run(JSON.stringify({ tool_input: { command } }));

const BLOCKED = [
  'bash scripts/package.sh',
  'bash checkpoint-deck/scripts/package.sh',
  './scripts/package.sh out',
  'cd checkpoint-deck && bash scripts/package.sh --no-save-manifest',
  'cd checkpoint-deck && pnpm run zip',
  'cd checkpoint-deck && npm run zip',
  'cd checkpoint-deck && yarn run zip',
  'cd checkpoint-deck && npm run package',
  'cd /workspace/checkpoint-deck; npm run package',
  'npm --prefix checkpoint-deck run zip',
  'npm run zip --prefix checkpoint-deck',
  'pnpm -C checkpoint-deck run zip',
  'pnpm run zip -C ./checkpoint-deck',
  'echo hola && sh checkpoint-deck/scripts/package.sh',
  'cd checkpoint-deck && npx rollup -c && bash scripts/package.sh',
  'bash -c "cd checkpoint-deck && pnpm run zip"',
  'cd "checkpoint-deck" && npm run zip',
];
const ALLOWED = [
  'npx rollup -c',
  'cd checkpoint-deck && npx rollup -c',
  'cd checkpoint-deck && npm run build',
  'cd checkpoint-deck && pytest -q',
  'grep -n package.sh docs/development.md',
  'cat checkpoint-deck/scripts/package.sh',
  'git add checkpoint-deck/scripts/package.sh',
  'cd frontend && npm run zip',
  'ls',
  'git commit -m "Docs: no usar cd checkpoint-deck && npm run zip"',
  "echo 'bash scripts/package.sh' > nota.txt",
  "cat <<'EOF' > nota.md\ncd checkpoint-deck && pnpm run zip\nbash scripts/package.sh\nEOF",
  'cd "checkpoint-deck" && npx rollup -c',
];

for (const c of BLOCKED) {
  test(`bloquea: ${c}`, () => {
    const r = cmd(c);
    assert.equal(r.status, 2);
    assert.match(r.stderr, /etapa `deck` del Dockerfile/);
  });
}
for (const c of ALLOWED) {
  test(`permite: ${c}`, () => {
    assert.equal(cmd(c).status, 0);
  });
}
test('JSON inválido: deja pasar', () => {
  assert.equal(run('no es json').status, 0);
  assert.equal(run('').status, 0);
});
test('sin tool_input.command: deja pasar', () => {
  assert.equal(run('{}').status, 0);
  assert.equal(run('{"tool_input":{}}').status, 0);
});
