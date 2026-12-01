// Diagnóstico de suspender y reanudar (src/events/suspend.ts). Sin Decky ni Steam: `SteamClient` falso.
// Se compila con el esbuild del frontend del hub (../frontend/node_modules); sin él, se omite.
// Ejecutar: node --test tests/suspend.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
let esbuild;
try {
  esbuild = createRequire(import.meta.url)(join(here, '../../frontend/node_modules/esbuild'));
} catch {
  /* sin esbuild: se omite */
}
const skip = esbuild ? false : 'falta ../frontend/node_modules/esbuild';

async function load() {
  const out = join(mkdtempSync(join(tmpdir(), 'su-')), 'su.mjs');
  const r = await esbuild.build({ entryPoints: [join(here, '../src/events/suspend.ts')], bundle: true, format: 'esm', write: false });
  writeFileSync(out, r.outputFiles[0].text);
  return import(pathToFileURL(out));
}

function fakeSteam() {
  const s = { suspend: null, resume: null, unregistered: [] };
  s.client = {
    System: {
      RegisterForOnSuspendRequest: (cb) => {
        s.suspend = cb;
        return { unregister: () => s.unregistered.push('suspend') };
      },
      RegisterForOnResumeFromSuspend: (cb) => {
        s.resume = cb;
        return { unregister: () => s.unregistered.push('resume') };
      },
    },
  };
  return s;
}

test('suspender y reanudar avisan con su tipo', { skip }, async () => {
  const { startSuspendWatch } = await load();
  const s = fakeSteam();
  const got = [];
  startSuspendWatch(s.client, (k) => got.push(k), () => assert.fail('sin problemas'));
  s.suspend();
  s.resume();
  assert.deepEqual(got, ['suspend', 'resume']);
});

test('desregistrar quita los dos y es idempotente', { skip }, async () => {
  const { startSuspendWatch } = await load();
  const s = fakeSteam();
  const stop = startSuspendWatch(s.client, () => undefined, () => assert.fail('sin problemas'));
  stop();
  stop();
  assert.deepEqual(s.unregistered.sort(), ['resume', 'suspend']);
});

test('API ausente: avisa una vez como unavailable y no lanza', { skip }, async () => {
  const { startSuspendWatch } = await load();
  for (const steam of [undefined, {}, { System: {} }, { System: { RegisterForOnSuspendRequest: () => ({}) } }]) {
    const got = [];
    const stop = startSuspendWatch(steam, (k) => got.push(k), () => assert.fail('sin problemas'));
    assert.deepEqual(got, ['unavailable']);
    stop();
  }
});

test('el registro que lanza avisa unavailable y desregistra lo ya registrado', { skip }, async () => {
  const { startSuspendWatch } = await load();
  const s = fakeSteam();
  s.client.System.RegisterForOnResumeFromSuspend = () => {
    throw new Error('boom');
  };
  const got = [];
  const stop = startSuspendWatch(s.client, (k) => got.push(k), () => undefined);
  assert.deepEqual(got, ['unavailable']);
  assert.deepEqual(s.unregistered, ['suspend']);
  stop();
});

test('un callback que lanza va a onError y no rompe a Steam', { skip }, async () => {
  const { startSuspendWatch } = await load();
  const s = fakeSteam();
  const errs = [];
  startSuspendWatch(s.client, () => {
    throw new Error('x');
  }, (e) => errs.push(e.message));
  s.suspend();
  s.resume();
  assert.deepEqual(errs, ['x', 'x']);
});

test('un unregister que lanza no rompe la parada', { skip }, async () => {
  const { startSuspendWatch } = await load();
  const s = fakeSteam();
  s.client.System.RegisterForOnSuspendRequest = () => ({
    unregister: () => {
      throw new Error('boom');
    },
  });
  const stop = startSuspendWatch(s.client, () => undefined, () => undefined);
  stop();
});
