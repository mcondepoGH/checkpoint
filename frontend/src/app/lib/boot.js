// Arranque de una sola vez: no se pinta nada hasta saber si hay sesión y, con sesión, hasta tener config y estado.
import { ApiError } from '#src/shared/lib/api.js';
import { after } from '#src/shared/lib/delay.js';
import { readItem, writeItem } from '#src/shared/lib/storage.js';

export const STATUS_WAIT_MS = 1000; // margen que se le da a /api/status después de la config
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

// Config y estado a la vez. Devuelve la config; el estado solo se espera un rato y su fallo no cuenta.
export async function bootData({ getConfig, getStatus }) {
  const status = getStatus().catch(() => {});
  const config = await getConfig();
  let cancel;
  await Promise.race([status, new Promise((ok) => (cancel = after(STATUS_WAIT_MS, ok)))]);
  cancel();
  return config;
}

// Marca sin datos: «en este navegador hubo sesión», para pedir los datos a la vez que la sesión.
const MARK = 'checkpoint.session';
export const hadSession = (storage) => readItem(storage, MARK) === '1';
export const markSession = (storage, on) => writeItem(storage, MARK, on ? '1' : '');
