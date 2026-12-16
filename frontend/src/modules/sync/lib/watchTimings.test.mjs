import test from 'node:test';
import assert from 'node:assert/strict';
import { WATCH_FIELDS, fieldText, watchBody, saveWatchTimings } from '#src/modules/sync/lib/watchTimings.js';

const rangeErr = (min, max) => ({ code: 'err.config.watch_range', params: { min, max } });

test('fieldText: first_seen guardado en segundos se muestra en minutos; null = vacío', () => {
  assert.equal(fieldText('first_seen', 300), '5');
  assert.equal(fieldText('poll', 15), '15');
  assert.equal(fieldText('misses', null), '');
  assert.equal(fieldText('settle', undefined), '');
  assert.equal(fieldText('settle', 0), '0');
});

test('watchBody: vacío = null, minutos x 60, sin errores', () => {
  const r = watchBody({ poll: '', settle: ' 0 ', first_seen: '5', misses: '3' });
  assert.deepEqual(r.errors, {});
  assert.deepEqual(r.body, { watch_poll: null, watch_settle: 0, watch_first_seen: 300, watch_misses: 3 });
});

test('watchBody: límites de rango', () => {
  const bad = (f, v) => watchBody({ [f]: v }).errors[f];
  assert.deepEqual(bad('poll', '4'), rangeErr(5, 300));
  assert.deepEqual(bad('poll', '301'), rangeErr(5, 300));
  assert.equal(bad('poll', '5'), undefined);
  assert.equal(bad('poll', '300'), undefined);
  assert.deepEqual(bad('first_seen', '0'), rangeErr(1, 30));
  assert.deepEqual(bad('first_seen', '31'), rangeErr(1, 30));
  assert.equal(bad('first_seen', '1'), undefined);
  assert.equal(bad('first_seen', '30'), undefined);
  assert.deepEqual(bad('misses', '11'), rangeErr(1, 10));
  assert.deepEqual(bad('settle', '-1'), rangeErr(0, 300));
  for (const v of ['1.5', 'abc', '1e2']) assert.ok(bad('poll', v), v);
});

test('WATCH_FIELDS: los cuatro campos del backend', () => {
  assert.deepEqual(
    WATCH_FIELDS.map((f) => f.cfg),
    ['watch_poll', 'watch_settle', 'watch_first_seen', 'watch_misses'],
  );
});

test('saveWatchTimings: solo cambia los 4 campos sobre la config base, con su versión', async () => {
  const cfg = { max_versions: 5, watch_poll: 20, devices: {}, games: {} };
  const calls = [];
  const save = async (config, base) => (calls.push([config, base]), { version: 'v2', config });
  const body = { watch_poll: null, watch_settle: 2, watch_first_seen: 300, watch_misses: null };
  const r = await saveWatchTimings({ version: 'v1', config: cfg }, body, save);
  assert.deepEqual(calls[0], [{ max_versions: 5, devices: {}, games: {}, ...body }, 'v1']);
  assert.equal(r.version, 'v2');
});
