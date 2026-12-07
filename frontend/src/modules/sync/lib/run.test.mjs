// Fallo al lanzar una sincronización: el error se muestra y el diálogo de conflicto no se queda bloqueado.
import test from 'node:test';
import assert from 'node:assert/strict';
import { onRunError } from './run.js';

test('onRunError: guarda el error y libera `resolving`', () => {
  const log = [];
  const e = new Error('x');
  onRunError({ setError: (v) => log.push(['error', v]), setResolving: (v) => log.push(['resolving', v]) })(e);
  assert.deepEqual(log, [
    ['error', e],
    ['resolving', false],
  ]);
});
