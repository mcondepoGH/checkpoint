// Pruebas del hook ci-push-guard.js: node --test .claude/hooks/ci-push-guard.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, realpathSync, chmodSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'ci-push-guard.js');

function git(cwd, ...args) {
  const r = spawnSync('git', args, { cwd, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout.trim();
}

// Repo con origin (bare) y main publicada; gh falso en PATH (lista los headSha verdes que se le indiquen).
function entorno(t) {
  const raiz = realpathSync(mkdtempSync(path.join(tmpdir(), 'ci-guard-')));
  t.after(() => rmSync(raiz, { recursive: true, force: true }));
  const origin = path.join(raiz, 'origin.git');
  const dir = path.join(raiz, 'work');
  mkdirSync(dir);
  git(raiz, 'init', '-q', '--bare', '-b', 'main', origin);
  git(dir, 'init', '-q', '-b', 'main');
  git(dir, 'config', 'user.email', 't@t');
  git(dir, 'config', 'user.name', 't');
  git(dir, 'remote', 'add', 'origin', origin);
  const w = (rel, txt) => {
    mkdirSync(path.dirname(path.join(dir, rel)), { recursive: true });
    writeFileSync(path.join(dir, rel), txt);
  };
  const commit = (msg) => {
    git(dir, 'add', '-A');
    git(dir, 'commit', '-q', '-m', msg);
    return git(dir, 'rev-parse', 'HEAD');
  };
  w('src/a.txt', '1');
  w('.github/workflows/ci.yml', 'v1');
  commit('inicio');
  git(dir, 'push', '-q', 'origin', 'main');
  const bin = path.join(raiz, 'bin');
  mkdirSync(bin);
  const gh = path.join(bin, 'gh');
  writeFileSync(
    gh,
    '#!/bin/sh\nif [ -n "$FAKE_GH_FAIL" ]; then echo "gh: sin red" >&2; exit 1; fi\nprintf "%s" "$FAKE_GH_OUT"\n',
  );
  chmodSync(gh, 0o755);
  // PATH solo con git (sin gh).
  const soloGit = path.join(raiz, 'solo-git');
  mkdirSync(soloGit);
  symlinkSync(spawnSync('which', ['git'], { encoding: 'utf8' }).stdout.trim(), path.join(soloGit, 'git'));
  const run = (command, { verdes = [], ghFalla = false, sinGh = false } = {}) => {
    const env = { ...process.env, PATH: sinGh ? soloGit : `${bin}:${process.env.PATH}` };
    env.FAKE_GH_OUT = JSON.stringify(verdes.map((headSha) => ({ headSha })));
    if (ghFalla) env.FAKE_GH_FAIL = '1';
    return spawnSync(process.execPath, [HOOK], {
      input: JSON.stringify({ cwd: dir, tool_input: { command } }),
      encoding: 'utf8',
      env,
    });
  };
  return { dir, w, commit, run };
}

test('bloquea push a main con workflows sin validar', (t) => {
  const e = entorno(t);
  e.w('.github/workflows/ci.yml', 'v2');
  e.commit('arreglo ci');
  for (const c of [
    'git push origin main',
    'git push',
    'git push origin HEAD:main',
    'git push origin HEAD:refs/heads/main',
    'git push origin +main:main',
    `cd ${e.dir} && git push origin main`,
    `git -C ${e.dir} push origin main`,
    'echo x; git push origin main',
  ]) {
    const r = e.run(c, { verdes: [] });
    assert.equal(r.status, 2, `${c}: ${r.stderr}`);
    assert.match(r.stderr, /Arreglo de CI sin validar/);
  }
});

test('permite si el tree de workflows ya pasó CI en otro commit (rama)', (t) => {
  const e = entorno(t);
  git(e.dir, 'checkout', '-q', '-b', 'fix');
  e.w('.github/workflows/ci.yml', 'v2');
  const sha = e.commit('arreglo ci');
  e.w('src/a.txt', '2');
  e.commit('otro cambio');
  git(e.dir, 'checkout', '-q', 'main');
  git(e.dir, 'merge', '-q', '--ff-only', 'fix');
  const r = e.run('git push origin main', { verdes: ['deadbeef'.repeat(5), sha] });
  assert.equal(r.status, 0, r.stderr);
});

test('bloquea si gh falla o no existe', (t) => {
  const e = entorno(t);
  e.w('.github/workflows/ci.yml', 'v2');
  e.commit('arreglo ci');
  const r1 = e.run('git push origin main', { ghFalla: true });
  assert.equal(r1.status, 2);
  assert.match(r1.stderr, /No se pudo verificar/);
  const r2 = e.run('git push origin main', { sinGh: true });
  assert.equal(r2.status, 2);
  assert.match(r2.stderr, /No se pudo verificar/);
});

test('permite si no se tocan workflows (sin llamar a gh)', (t) => {
  const e = entorno(t);
  e.w('src/a.txt', '2');
  e.commit('cambio');
  const r = e.run('git push origin main', { ghFalla: true });
  assert.equal(r.status, 0, r.stderr);
});

test('permite tags, otras ramas y comandos ajenos', (t) => {
  const e = entorno(t);
  e.w('.github/workflows/ci.yml', 'v2');
  e.commit('arreglo ci');
  for (const c of [
    'git push --tags',
    'git push origin v2.10.2',
    'git push origin refs/tags/v2.10.2',
    'git push origin tag v2.10.2',
    'git push origin fix/ci',
    'git push origin HEAD:fix/ci',
    'git push -u origin fix/ci',
    'git status',
    'ls',
  ]) {
    const r = e.run(c, { ghFalla: true });
    assert.equal(r.status, 0, `${c}: ${r.stderr}`);
  }
});

test('git push sin refspec en otra rama se permite', (t) => {
  const e = entorno(t);
  git(e.dir, 'checkout', '-q', '-b', 'fix');
  e.w('.github/workflows/ci.yml', 'v2');
  e.commit('arreglo ci');
  assert.equal(e.run('git push', { ghFalla: true }).status, 0);
  assert.equal(e.run('git push origin HEAD', { ghFalla: true }).status, 0);
});

test('entrada inválida no bloquea', () => {
  const r = spawnSync(process.execPath, [HOOK], { input: 'no json', encoding: 'utf8' });
  assert.equal(r.status, 0);
});
