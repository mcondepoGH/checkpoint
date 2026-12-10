import test from 'node:test';
import assert from 'node:assert/strict';
import {
  INSTALL_URL,
  TOKEN_POLL_MS,
  formatMmSs,
  finalCheck,
  linkCommand,
  phaseOf,
  revokeNeeded,
} from '#src/modules/library/lib/addDevice.js';
import { createToken, revokeToken, tokenStatus } from '#src/modules/library/api/pairing.js';
import { es, en, flat } from '../../../../test/helpers/locales.mjs';

test('linkCommand: URL sin barra final y token', () => {
  assert.equal(linkCommand('http://hub.lan:8000/', 'tk_abc'), 'checkpoint-client link http://hub.lan:8000 --token tk_abc');
  assert.equal(linkCommand('https://h', 'x'), 'checkpoint-client link https://h --token x');
});

test('formatMmSs: mm:ss con ceros', () => {
  assert.equal(formatMmSs(600), '10:00');
  assert.equal(formatMmSs(65), '01:05');
  assert.equal(formatMmSs(0), '00:00');
  assert.equal(formatMmSs(-4), '00:00');
});

test('phaseOf: transiciones de la fase esperando', () => {
  assert.equal(phaseOf('pending', 30), 'waiting');
  assert.equal(phaseOf('linked', 30), 'linked');
  assert.equal(phaseOf('linked', 0), 'linked');
  assert.equal(phaseOf('expired', 30), 'expired');
  assert.equal(phaseOf('pending', 0), 'expired');
  assert.equal(phaseOf(undefined, 5), 'waiting');
});

test('revokeNeeded: solo se revoca con el token pendiente', () => {
  assert.equal(revokeNeeded('waiting', 'id1'), true);
  assert.equal(revokeNeeded('waiting', null), false);
  for (const p of ['choose', 'form', 'linked', 'expired']) assert.equal(revokeNeeded(p, 'id1'), false);
});

test('constantes', () => {
  assert.equal(TOKEN_POLL_MS, 2000);
  assert.match(INSTALL_URL, /^https:\/\/github\.com\/.+checkpoint-client\/README\.md#/);
});

test('api: rutas y métodos de los tokens', async () => {
  const calls = [];
  globalThis.fetch = async (path, init) => {
    calls.push([path, init.method, init.body]);
    return { ok: true, status: 200, json: async () => ({}) };
  };
  await createToken('Mi PC');
  await tokenStatus('a/b');
  await revokeToken('a/b');
  assert.deepEqual(calls, [
    ['/api/pairing/pending/tokens', 'POST', JSON.stringify({ name: 'Mi PC' })],
    ['/api/pairing/pending/tokens/a%2Fb', 'GET', undefined],
    ['/api/pairing/pending/tokens/a%2Fb', 'DELETE', undefined],
  ]);
});

test('claves de locale del diálogo en es y en', () => {
  const ke = flat(es)
    .map(([k]) => k)
    .filter((k) => k.startsWith('addDevice.'));
  const kn = new Set(flat(en).map(([k]) => k));
  assert.ok(ke.length > 10);
  for (const k of ke) assert.ok(kn.has(k), k);
});

test('finalCheck: última consulta al llegar a 0 (vinculado a tiempo o caducado)', async () => {
  assert.deepEqual(await finalCheck(async () => ({ status: 'linked', name: 'PC' })), { phase: 'linked', name: 'PC' });
  assert.equal((await finalCheck(async () => ({ status: 'pending', name: 'PC' }))).phase, 'expired');
  assert.equal((await finalCheck(async () => ({ status: 'expired' }))).phase, 'expired');
  assert.equal((await finalCheck(async () => Promise.reject(new Error('red')))).phase, 'expired');
});
