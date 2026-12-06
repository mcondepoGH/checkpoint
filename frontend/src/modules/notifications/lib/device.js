import { addSubscription as apiAdd, getNotifications as apiGet } from '#src/shared/api/notifications.js';
import { DEVICE_KEY, isThisDevice } from '#src/modules/notifications/lib/notifications.js';
import { currentSubscription, deviceLabel, subscribe, supportStatus, unsubscribe } from '#src/modules/notifications/lib/push.js';

// Lógica compartida por el panel de Configuración y la barra de invitación: «¿es este dispositivo uno de los suscritos?»
// y el flujo de activación. Todo recibe sus dependencias (con las reales por defecto) para probarlo sin navegador.
export const DISMISS_KEY = 'checkpoint.pushPromptDismissed';

const store = (win) => {
  try {
    return win.localStorage;
  } catch {
    return null;
  }
};
export const readKey = (win, key) => {
  try {
    return store(win)?.getItem(key) || '';
  } catch {
    return '';
  }
};
export const writeKey = (win, key, value) => {
  try {
    if (value) store(win)?.setItem(key, value);
    else store(win)?.removeItem(key);
  } catch {
    /* sin almacenamiento: este dispositivo no se reconocerá tras recargar */
  }
};
export const storedDeviceId = (win) => readKey(win, DEVICE_KEY);
export const storeDeviceId = (win, id) => writeKey(win, DEVICE_KEY, id);

// Este dispositivo está activo = hay suscripción del navegador Y su id guardado figura entre los dispositivos del hub.
export const deviceActive = (devices, id, hasSub) => (devices || []).some((d) => isThisDevice(d, id, hasSub));

// ¿Mostrar la barra? Solo con soporte completo, permiso no denegado, dispositivo sin activar y sin haberla descartado.
export const shouldShow = ({ status, permission, active, dismissed }) =>
  status === 'ok' && permission !== 'denied' && !active && !dismissed;

// Decide si hay que invitar. Orden pensado para no hacer ninguna petición de más: sin soporte o descartada, nada;
// sin suscripción del navegador, seguro que no está activo (no hace falta preguntar al hub); con ella, se consulta.
export async function evaluatePrompt(win, { get = apiGet, current = currentSubscription } = {}) {
  const base = {
    status: supportStatus(win),
    permission: win.Notification?.permission,
    dismissed: readKey(win, DISMISS_KEY) === '1',
    active: false,
  };
  if (!shouldShow(base)) return false;
  const sub = await current(win);
  if (!sub) return true;
  const saved = await get();
  return shouldShow({ ...base, active: deviceActive(saved.devices, storedDeviceId(win), true) });
}

// Activa este dispositivo: permiso -> suscripción -> alta en el hub (con su etiqueta) -> id guardado. Devuelve la
// respuesta del alta. Si el hub rechaza el alta, anula la suscripción del navegador (no tiene sentido mantenerla).
export async function activateThisDevice(win, vapidKey, { sub = subscribe, add = apiAdd, unsub = unsubscribe } = {}) {
  const subscription = await sub(win, vapidKey);
  try {
    const r = await add({ subscription, label: deviceLabel(win.navigator.userAgent) });
    storeDeviceId(win, r.id);
    return r;
  } catch (e) {
    await unsub(win).catch(() => {});
    throw e;
  }
}
