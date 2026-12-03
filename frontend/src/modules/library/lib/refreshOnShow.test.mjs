// La papelera de Ajustes generales se recarga al mostrarse la pestaña (la pestaña oculta sigue montada).
import test from 'node:test';
import assert from 'node:assert/strict';
import { shouldRefresh } from './refreshOnShow.js';

test('recarga al pasar de oculta a visible, no al seguir igual ni al ocultarse', () => {
  assert.equal(shouldRefresh(false, true), true);
  assert.equal(shouldRefresh(true, true), false);
  assert.equal(shouldRefresh(true, false), false);
  assert.equal(shouldRefresh(false, false), false);
});
