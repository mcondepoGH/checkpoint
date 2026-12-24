// Acciones de la tarjeta «Conexión», sin React. Cada una marca la petición en curso (`onBusy`) y deja su aviso (`setMsg`).
import { ui } from '#src/shared/lib/errors.js';
import { cachedAction } from '#src/shared/lib/viewCache.js';
import { putConnection, testCloud } from '../api/cloud.js';
import { bodyOf, formOf } from './cloud.js';

export async function run(kind, { onBusy, setMsg }, fn) {
  onBusy(kind);
  setMsg(null);
  try {
    await fn();
  } catch (e) {
    setMsg({ kind: 'error', body: e });
  } finally {
    onBusy('');
  }
}

export const testConnection = ({ form, saved, probe = testCloud, ...deps }) =>
  run('test', deps, async () => {
    await probe(bodyOf(form, saved));
    deps.setMsg({ kind: 'ok', body: ui('cloud.ok'), sent: form }); // solo vale mientras el formulario sea el probado
  });

export const saveConnection = ({ form, saved, put = putConnection, setForm, onSaved, ...deps }) =>
  run('save', deps, async () => {
    const next = await cachedAction('cloud', () => put(bodyOf(form, saved)));
    setForm(formOf(next)); // los campos estaban desactivados: nada que conservar, y las claves no se quedan
    onSaved(next);
    deps.setMsg({ kind: 'ok', body: ui('cloud.ok') });
  });

// «Cambiar» deja apuntada la clave pedida (`pending`, un ref); su campo, al aparecer, toma el foco una vez.
export const focusPending = (pending, k) => (el) => {
  if (!el || pending.current !== k) return;
  pending.current = null;
  el.focus();
};

// El botón con el foco (`held`, un ref) desaparece: el foco va a su tarjeta y no al body, salvo que ya esté en otro sitio.
export const rescueFocus = (held, card, doc) => {
  if (!held.current) return;
  held.current = false;
  if (!doc.activeElement || doc.activeElement === doc.body) card?.focus({ preventScroll: true });
};
