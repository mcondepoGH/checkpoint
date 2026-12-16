// Pruebas del hook readonly-git-guard.js: node --test .claude/hooks/readonly-git-guard.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'readonly-git-guard.js');

const run = (stdin) => spawnSync('node', [HOOK], { input: stdin, encoding: 'utf8' });
const call = (command, extra = {}) =>
  run(JSON.stringify({ tool_name: 'Bash', agent_id: 'ag1', tool_input: { command }, ...extra }));
const denegado = (cmd) => {
  const r = call(cmd);
  assert.equal(r.status, 0, cmd);
  const o = JSON.parse(r.stdout).hookSpecificOutput;
  assert.equal(o.hookEventName, 'PreToolUse');
  assert.equal(o.permissionDecision, 'deny');
  assert.match(o.permissionDecisionReason, /git show <rev>:<ruta>.*git diff.*git log/);
};
const permitido = (cmd) => {
  const r = call(cmd);
  assert.equal(r.status, 0, cmd);
  assert.equal(r.stdout, '', cmd);
};

test('lecturas permitidas', () => {
  for (const c of [
    'git status',
    'git diff HEAD~1',
    'git log --oneline -5',
    'git show abc123:backend/app.py',
    'git branch',
    'git branch -a',
    'git branch --list "feat/*"',
    'git branch --show-current',
    'git branch --contains abc123',
    'git tag',
    'git tag -l',
    'git tag --list "v2.*"',
    'git fetch origin',
    'git worktree list',
    'git stash list',
    'git -C /workspace log -3',
    'git --no-pager diff',
    'git -c core.pager=cat log',
    'git diff | head -5 && git status; git log',
    'ls checkout',
    'grep -rn "git checkout" docs/',
    "grep 'git reset --hard' README.md",
    'echo "git push"',
    'git log --grep="checkout"',
    'git log --grep checkout',
  ])
    permitido(c);
});

test('cambios de estado denegados', () => {
  for (const c of [
    'git checkout --detach',
    'git checkout main',
    'git switch main',
    'git reset --hard HEAD~1',
    'git stash',
    'git stash pop',
    'git commit -m x',
    'git merge main',
    'git rebase main',
    'git push origin main',
    'git tag v1.0',
    'git tag -d v1.0',
    'git tag -a v1 -m x',
    'git branch -d feat',
    'git branch -D feat',
    'git branch -m viejo nuevo',
    'git branch -M nuevo',
    'git branch nueva',
    'git branch nueva main',
    'git worktree add ../w main',
    'git worktree remove ../w',
    'git cherry-pick abc',
    'git revert abc',
    'git restore f.txt',
    'git clean -fd',
    'git am parche.patch',
    'git apply parche.patch',
    'git pull',
  ])
    denegado(c);
});

test('git -C y opciones globales no esquivan la barrera', () => {
  denegado('git -C /workspace checkout --detach');
  denegado('git -C "/mi ruta" checkout main');
  denegado('git --no-pager -c a=b reset --hard');
  denegado('git --git-dir=/x/.git checkout main');
  denegado('FOO=1 git checkout main');
});

test('cadenas, tuberías y sustituciones', () => {
  denegado('git status && git checkout main');
  denegado('git status; git reset --hard');
  denegado('git log | cat || git switch main');
  denegado('echo $(git checkout main)');
  denegado('echo `git checkout main`');
  denegado('echo "$(git checkout main)"');
  denegado('git status\ngit checkout main');
  denegado('cd /x && git -C /y push');
});

test('sin agent_id, otra herramienta o entrada rara: no decide nada', () => {
  const sin = run(JSON.stringify({ tool_name: 'Bash', tool_input: { command: 'git checkout main' } }));
  assert.equal(sin.status, 0);
  assert.equal(sin.stdout, '');
  assert.equal(run('no json').status, 0);
  assert.equal(run('no json').stdout, '');
  assert.equal(run(JSON.stringify({ agent_id: 'a', tool_input: {} })).stdout, '');
});
