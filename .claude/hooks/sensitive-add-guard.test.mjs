// Pruebas del hook sensitive-add-guard.js: node --test .claude/hooks/sensitive-add-guard.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'sensitive-add-guard.js');

function git(cwd, ...args) {
  const r = spawnSync('git', args, { cwd, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
}

// Repo temporal con un fichero sano rastreado y, opcionalmente, ficheros sensibles sin ignorar.
function repo(t, { sensibles = [], ignorados = [] } = {}) {
  const dir = realpathSync(mkdtempSync(path.join(tmpdir(), 'sens-hook-')));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  git(dir, 'init', '-q');
  git(dir, 'config', 'user.email', 't@t');
  git(dir, 'config', 'user.name', 't');
  const w = (rel, txt = 'x') => {
    mkdirSync(path.dirname(path.join(dir, rel)), { recursive: true });
    writeFileSync(path.join(dir, rel), txt);
  };
  w('src/app.py');
  w('README.md');
  git(dir, 'add', 'src/app.py', 'README.md');
  git(dir, 'commit', '-q', '-m', 'inicio');
  for (const r of sensibles) w(r);
  if (ignorados.length) {
    writeFileSync(path.join(dir, '.gitignore'), ignorados.join('\n') + '\n');
  }
  return { dir, w };
}

const run = (dir, command) =>
  spawnSync('node', [HOOK], { input: JSON.stringify({ cwd: dir, tool_input: { command } }), encoding: 'utf8' });

const EXPLICITAS = [
  'git add .claude/cache',
  'git add .claude/cache/npm/x',
  'git add .claude/.credentials.json',
  'git add .claude/.claude.json',
  'git add .claude/settings.json',
  'git add .claude/projects/p/s.jsonl',
  'git add -f .claude/file-history/a',
  'git add src/app.py .env',
  'git add backend/.env',
  'git add .env.local',
  'git -C . add .claude/settings.json',
  'git add -- .claude/settings.json',
  'cd .claude && git add settings.json',
  'echo hola && git add .claude/cache',
  'bash -c "git add .claude/settings.json"',
];
for (const c of EXPLICITAS) {
  test(`bloquea (ruta explícita): ${c}`, (t) => {
    const { dir } = repo(t);
    const r = run(dir, c);
    assert.equal(r.status, 2, r.stderr);
    assert.match(r.stderr, /ficheros sensibles/);
  });
}

const AMPLIAS = ['git add -A', 'git add --all', 'git add .', 'git add -A .', 'git add src .', 'git -C {D} add -A', 'git add .claude'];
for (const c of AMPLIAS) {
  test(`bloquea (amplia con sensibles sin ignorar): ${c}`, (t) => {
    const { dir } = repo(t, { sensibles: ['.claude/cache/a.txt', '.env'] });
    const r = run(dir, c.replace('{D}', dir));
    assert.equal(r.status, 2, r.stderr);
  });
}

test('bloquea git commit -a con un sensible rastreado y modificado', (t) => {
  const { dir, w } = repo(t);
  w('.env', 'a');
  git(dir, 'add', '-f', '.env');
  git(dir, 'commit', '-q', '-m', 'forzado');
  w('.env', 'b');
  for (const c of ['git commit -a -m fix', 'git commit -am fix', 'git commit --all -m fix']) {
    assert.equal(run(dir, c).status, 2, c);
  }
});

const SANOS = [
  'git add src/app.py',
  'git add src/app.py README.md',
  'git add src',
  'git add -p src/app.py',
  'git add .env.example',
  'git status',
  'git commit -m "Docs: no hacer git add .claude/cache"',
  'git commit -m fix',
  'git log --oneline',
  'echo ".claude/settings.json"',
  "cat <<'EOF' > nota.md\ngit add .claude/cache\nEOF",
  'ls .claude/cache',
];
for (const c of SANOS) {
  test(`permite: ${c}`, (t) => {
    const { dir } = repo(t, { sensibles: ['.claude/cache/a.txt', '.env'] });
    assert.equal(run(dir, c).status, 0);
  });
}

test('git add -A y git commit -a: pasan si lo sensible está ignorado', (t) => {
  const { dir } = repo(t, { sensibles: ['.claude/cache/a.txt', '.env'], ignorados: ['.claude/cache/', '.env'] });
  for (const c of ['git add -A', 'git add .', 'git add --all', 'git commit -am fix']) {
    assert.equal(run(dir, c).status, 0, c);
  }
});

test('git add -A en un subdirectorio sin sensibles dentro: pasa', (t) => {
  const { dir } = repo(t, { sensibles: ['.env'] });
  assert.equal(run(dir, 'cd src && git add .').status, 0);
  assert.equal(run(dir, 'git -C src add .').status, 0);
  assert.equal(run(dir, 'git add .').status, 2);
});

test('git add -A fuera de un repo: pasa', (t) => {
  const dir = realpathSync(mkdtempSync(path.join(tmpdir(), 'sens-nogit-')));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  assert.equal(run(dir, 'git add -A').status, 0);
});

test('JSON inválido o sin comando: deja pasar', () => {
  const sin = (input) => spawnSync('node', [HOOK], { input, encoding: 'utf8' }).status;
  assert.equal(sin('no es json'), 0);
  assert.equal(sin(''), 0);
  assert.equal(sin('{}'), 0);
  assert.equal(sin('{"tool_input":{}}'), 0);
});
