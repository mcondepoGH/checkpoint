import { errorText } from '#src/shared/lib/errors.js';

// Lógica pura de los avisos por webhook (sin React): se prueba sin navegador.
export const EVENTS = ['error', 'conflict', 'aborted', 'partial', 'recovery']; // mismo orden que el backend
export const FORMATS = ['generic', 'ntfy'];

const ordered = (events) => EVENTS.filter((e) => events.includes(e));

// Formulario inicial desde lo guardado. La URL nunca vuelve del backend (solo enmascarada): empieza vacía = «conservar».
export const formFromSaved = (s) => ({
  enabled: s?.enabled === true,
  format: s?.format || 'generic',
  events: [...(s?.events || [])],
  url: '',
});

export const toggleEvent = (events, ev, on) => ordered(on ? [...events, ev] : events.filter((e) => e !== ev));

export function isDirty(form, saved) {
  if (!saved) return false;
  const a = ordered(form.events).join();
  const b = ordered(saved.events || []).join();
  return form.enabled !== (saved.enabled === true) || form.format !== (saved.format || 'generic') || a !== b || form.url.trim() !== '';
}

// Cuerpo del PUT: `url` ausente conserva la guardada, `null` la borra (y se desactiva: sin URL no puede estar activo).
export function buildPayload(form, { clearUrl = false } = {}) {
  const body = { enabled: clearUrl ? false : form.enabled, format: form.format, events: ordered(form.events) };
  if (clearUrl) body.url = null;
  else if (form.url.trim()) body.url = form.url.trim();
  return body;
}

// send_failed lleva `status` (HTTP) o `type` (fallo de red); el resto de errores usa su clave `err.notify.*`.
export function resultErrorKey(r) {
  if (r?.code !== 'err.notify.send_failed') return null;
  if (r.params?.status != null) return 'notifications.fail.status';
  if (r.params?.type) return 'notifications.fail.type';
  return null;
}

export function resultErrorText(r, t) {
  const key = resultErrorKey(r);
  return key ? t(key, r.params) : errorText(r, t);
}

// Cuerpo {code, params} traducible de un resultado fallido (con la clave específica de send_failed si procede).
export const resultBody = (r) => ({ code: resultErrorKey(r) || r.code, params: r.params ?? {} });
