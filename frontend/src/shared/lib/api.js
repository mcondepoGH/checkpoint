// `code`/`params`: contrato de error del backend (detail = {code, params}); sin ellos, `message` es el texto recibido.
export class ApiError extends Error {
  constructor(status, message, data, code, params) {
    super(message);
    this.status = status;
    this.data = data;
    if (code) {
      this.code = code;
      this.params = params ?? {};
    }
  }
}

function msg(detail) {
  if (typeof detail === 'string') return detail;
  if (detail && typeof detail.code === 'string') return detail.code;
  return JSON.stringify(detail);
}

// Aviso de sesión caducada. Solo ese 401: un login fallido o una API key mala tienen otro `code`.
const lost = new Set();
export function onSessionLost(fn) {
  lost.add(fn);
  return () => lost.delete(fn);
}

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch(path, {
    method,
    credentials: 'same-origin',
    // Un Blob (p. ej. la foto de perfil) se envía en bruto con su tipo; el resto, como JSON.
    headers: body !== undefined ? { 'Content-Type': body instanceof Blob ? body.type : 'application/json' } : undefined,
    body: body !== undefined ? (body instanceof Blob ? body : JSON.stringify(body)) : undefined,
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* sin cuerpo */
  }
  if (!res.ok) {
    const d = data?.detail;
    const coded = d && typeof d === 'object' && typeof d.code === 'string';
    if (res.status === 401 && d?.code === 'err.main.session_required') lost.forEach((fn) => fn());
    throw new ApiError(res.status, msg(d ?? res.statusText), data, coded ? d.code : undefined, coded ? d.params : undefined);
  }
  return data;
}
