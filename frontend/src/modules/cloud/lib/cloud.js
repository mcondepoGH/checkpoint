// Lógica pura de «Copias en la nube». `saved` es el estado de la API (sin claves).
const TEXT = ['endpoint', 'region', 'bucket'];
const KEYS = ['access_key', 'secret_key'];

export const statusOf = (s) => (!s.configured ? 'unset' : s.enabled ? 'on' : 'off');

// Apagada y con conexión guardada solo queda el estado, salvo que se esté configurando ahora (`settingUp`).
export const showsConnection = (s, settingUp = false) => settingUp || s.enabled || !s.configured;

export const formOf = (s) => ({
  endpoint: s.endpoint,
  region: s.region,
  bucket: s.bucket,
  access_key: '',
  secret_key: '',
  change_access_key: false,
  change_secret_key: false,
});

// La misma dirección para el backend: sin mayúsculas, barra final ni puerto 443.
const address = (v) => v.trim().toLowerCase().replace(/\/$/, '').replace(/:443$/, '');

// Sin claves guardadas o con otra dirección hay que escribir las dos.
export const asksKeys = (form, saved) => !saved.has_keys || address(form.endpoint) !== address(saved.endpoint);

const sends = (form, saved, k) => asksKeys(form, saved) || form[`change_${k}`];

export function bodyOf(form, saved) {
  const body = Object.fromEntries(TEXT.map((k) => [k, form[k].trim()]));
  for (const k of KEYS) if (sends(form, saved, k)) body[k] = form[k].trim();
  return body;
}

export const isComplete = (form, saved) =>
  !!form.endpoint.trim() && !!form.bucket.trim() && KEYS.every((k) => !sends(form, saved, k) || !!form[k].trim());

export const isDirty = (form, saved) => TEXT.some((k) => form[k] !== saved[k]) || KEYS.some((k) => sends(form, saved, k) && !!form[k]);

// «Cancelar» de «Cambiar»: vuelve a «Guardada» sin lo escrito.
export const cancelChange = (form, k) => ({ ...form, [k]: '', [`change_${k}`]: false });

// Un valor nuevo del servidor solo sustituye los campos que siguen como estaban en `base`.
export function rebase(form, base, next) {
  const changed = TEXT.filter((k) => form[k] === base[k] && form[k] !== next[k]);
  return changed.length ? { ...form, ...Object.fromEntries(changed.map((k) => [k, next[k]])) } : form;
}
