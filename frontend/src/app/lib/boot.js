// Arranque de una sola vez: no se pinta nada hasta saber si hay sesión y, con sesión, hasta tener config y estado.
import { ApiError } from '#src/shared/lib/api.js';
import { after } from '#src/shared/lib/delay.js';
import { readItem, writeItem } from '#src/shared/lib/storage.js';

export const STATUS_WAIT_MS = 2500; // margen que se le da a /api/status después de la config
export const PROMPT_WAIT_MS = 300; // margen de la invitación a notificar después de config y estado
export const BOOT_LOADING_MS = 3000; // red de seguridad: solo entonces el arranque dice que está cargando

export const BOOT_TIMEOUT_MS = 20000; // tope de las lecturas del arranque y la entrada; el resto de la API no lo tiene

export function bounded(promise) {
  let cancel;
  const late = new Promise((_, ko) => {
    const code = 'err.transport.timeout';
    cancel = after(BOOT_TIMEOUT_MS, () => ko(new ApiError(0, code, null, code)));
  });
  return Promise.race([promise, late]).finally(cancel);
}

// 'blank' | 'login' | 'app'. `authed` null = aún sin respuesta; `entering` = se viene del formulario, que sigue en pantalla.
export function screenOf({ authed, ready, error, entering }) {
  if (authed === false) return 'login';
  if (authed && (ready || error)) return 'app';
  return entering ? 'login' : 'blank';
}

// ¿La versión anunciada por el servidor difiere de la cargada? Sin config cargada no hay nada caducado.
export const isStale = (latest, loaded) => latest !== null && loaded !== null && latest !== loaded.version;

// Lo que resuelva `promise` en `ms` como mucho; pasado el plazo, `undefined` y se ignora lo que llegue.
async function within(promise, ms) {
  let cancel;
  const value = await Promise.race([promise, new Promise((ok) => (cancel = after(ms, ok)))]);
  cancel();
  return value;
}

// Config, estado e invitación a notificar a la vez. Devuelve la config; lo demás solo se espera un rato y su fallo no cuenta.
export async function bootData({ getConfig, getStatus, getPrompt = async () => false, onPrompt = () => {} }) {
  const status = getStatus().catch(() => {});
  const prompt = getPrompt().catch(() => false);
  const config = await getConfig();
  await within(status, STATUS_WAIT_MS);
  onPrompt((await within(prompt, PROMPT_WAIT_MS)) === true);
  return config;
}

// Marca sin datos: «en este navegador hubo sesión», para pedir los datos a la vez que la sesión.
const MARK = 'checkpoint.session';
export const hadSession = (storage) => readItem(storage, MARK) === '1';
export const markSession = (storage, on) => writeItem(storage, MARK, on ? '1' : '');
