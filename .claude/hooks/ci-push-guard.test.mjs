// Pruebas del hook ci-push-guard.js: node --test .claude/hooks/ci-push-guard.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import http from 'node:http';
import { fileURLToPath } from 'node:url';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)), 'ci-push-guard.js');

function git(cwd, ...args) {
  const r = spawnSync('git', args, { cwd, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout.trim();
}

// Repo con origin (bare) y main publicada; API de GitHub falsa en un servidor local.
async function entorno(t) {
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
  // API de GitHub falsa: servidor local que devuelve los head_sha indicados (o un error HTTP).
  let respuesta = { status: 200, body: { workflow_runs: [] } };
  const server = http.createServer((req, res) => {
    res.writeHead(respuesta.status, { 'content-type': 'application/json' });
    res.end(JSON.stringify(respuesta.body));
  });
  await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
  t.after(() => server.close());
  const api = `http://127.0.0.1:${server.address().port}`;
  const run = async (command, { verdes = [], apiFalla = false, apiCaida = false } = {}) => {
    respuesta = apiFalla
      ? { status: 500, body: {} }
      : { status: 200, body: { workflow_runs: verdes.map((head_sha) => ({ head_sha })) } };
    const env = { ...process.env, CI_PUSH_GUARD_API: apiCaida ? 'http://127.0.0.1:1' : api, CI_PUSH_GUARD_REPO: 'o/r' };
    const p = spawn(process.execPath, [HOOK], { env });
    let stdout = '';
    let stderr = '';
    p.stdout.on('data', (c) => (stdout += c));
    p.stderr.on('data', (c) => (stderr += c));
    p.stdin.end(JSON.stringify({ cwd: dir, tool_input: { command } }));
    const status = await new Promise((ok) => p.on('close', ok));
    return { status, stdout, stderr };
  };
  return { dir, w, commit, run };
}

test('bloquea push a main con workflows sin validar', async (t) => {
  const e = await entorno(t);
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
    const r = await e.run(c, { verdes: [] });
    assert.equal(r.status, 2, `${c}: ${r.stderr}`);
    assert.match(r.stderr, /Arreglo de CI sin validar/);
  }
});

test('permite si el tree de workflows ya pasó CI en otro commit (rama)', async (t) => {
  const e = await entorno(t);
  git(e.dir, 'checkout', '-q', '-b', 'fix');
  e.w('.github/workflows/ci.yml', 'v2');
  const sha = e.commit('arreglo ci');
  e.w('src/a.txt', '2');
  e.commit('otro cambio');
  git(e.dir, 'checkout', '-q', 'main');
  git(e.dir, 'merge', '-q', '--ff-only', 'fix');
  const r = await e.run('git push origin main', { verdes: ['deadbeef'.repeat(5), sha] });
  assert.equal(r.status, 0, r.stderr);
});

test('bloquea si la API falla o no responde', async (t) => {
  const e = await entorno(t);
  e.w('.github/workflows/ci.yml', 'v2');
  e.commit('arreglo ci');
  const r1 = await e.run('git push origin main', { apiFalla: true });
  assert.equal(r1.status, 2);
  assert.match(r1.stderr, /No se pudo verificar/);
  const r2 = await e.run('git push origin main', { apiCaida: true });
  assert.equal(r2.status, 2);
  assert.match(r2.stderr, /No se pudo verificar/);
});

test('permite si no se tocan workflows (sin llamar a la API)', async (t) => {
  const e = await entorno(t);
  e.w('src/a.txt', '2');
  e.commit('cambio');
  const r = await e.run('git push origin main', { apiFalla: true });
  assert.equal(r.status, 0, r.stderr);
});

test('permite tags, otras ramas y comandos ajenos', async (t) => {
  const e = await entorno(t);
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
    const r = await e.run(c, { apiFalla: true });
    assert.equal(r.status, 0, `${c}: ${r.stderr}`);
  }
});

test('git push sin refspec en otra rama se permite', async (t) => {
  const e = await entorno(t);
  git(e.dir, 'checkout', '-q', '-b', 'fix');
  e.w('.github/workflows/ci.yml', 'v2');
  e.commit('arreglo ci');
  assert.equal((await e.run('git push', { apiFalla: true })).status, 0);
  assert.equal((await e.run('git push origin HEAD', { apiFalla: true })).status, 0);
});

test('entrada inválida no bloquea', () => {
  const r = spawnSync(process.execPath, [HOOK], { input: 'no json', encoding: 'utf8' });
  assert.equal(r.status, 0);
});
