import { errorText } from '#src/shared/lib/errors.js';

// Lógica pura de los avisos Web Push (sin React): se prueba sin navegador.
export const EVENTS = ['error', 'conflict', 'aborted', 'partial', 'recovery']; // mismo orden que el backend

const ordered = (events) => EVENTS.filter((e) => events.includes(e));

export const toggleEvent = (events, ev, on) => ordered(on ? [...events, ev] : events.filter((e) => e !== ev));

// ¿Difieren los eventos del formulario de los guardados (sin importar el orden)?
export const eventsDirty = (events, saved) => !!saved && ordered(events).join() !== ordered(saved.events || []).join();

// Clave de `localStorage` con el id que devolvió el backend al suscribir este navegador.
export const DEVICE_KEY = 'checkpoint.pushDeviceId';

// Este dispositivo = el id guardado existe en la lista del backend Y el navegador conserva su suscripción.
export const isThisDevice = (device, storedId, hasSubscription) => !!hasSubscription && !!storedId && device.id === storedId;

// Causa breve de un envío con fallos: `error` es {status} (respuesta del servicio push), {type} (red, claves…),
// {type:'no_devices'} o {type:'gone'} (todos los dispositivos habían caducado); estos dos usan su texto del catálogo.
export function resultErrorText(r, t) {
  const e = r?.error;
  if (e?.status != null) return `HTTP ${e.status}`;
  if (e?.type === 'no_devices') return errorText({ code: 'err.notify.no_devices' }, t);
  if (e?.type === 'gone') return errorText({ code: 'err.notify.device_missing' }, t);
  return e?.type || '?';
}

// Mensaje de error de una acción del panel. Un permiso denegado no lleva mensaje propio: el panel ya muestra el motivo
// («denied») en el bloque del dispositivo, y repetirlo en la región de estado lo duplicaría.
export const actionError = (e) => (e?.message === 'permission_denied' ? null : { kind: 'error', body: e });

// Eventos a mostrar al llegar `next`: si lo marcado difiere de lo guardado antes (`prev`), se está editando y se respeta.
export const mergeEvents = (events, prev, next) => (prev && eventsDirty(events, prev) ? events : [...(next.events || [])]);
