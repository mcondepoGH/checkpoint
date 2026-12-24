// Guardado de la tarjeta «Al borrar», sin React. Si falla, relee el estado. Con éxito o sin él se suelta la elección y se ve el valor real.
import { cachedAction } from '#src/shared/lib/viewCache.js';
import { putOnDelete } from '../api/cloud.js';
import { run } from './connection.js';

export const savePolicy = ({ choice, put = putOnDelete, onSaved, setChoice, reload, ...deps }) =>
  run('policy', deps, async () => {
    try {
      onSaved(await cachedAction('cloud', () => put(choice)));
    } catch (e) {
      await reload();
      throw e;
    }
  }).finally(() => setChoice(null));
