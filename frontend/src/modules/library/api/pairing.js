// Vinculación de dispositivos (solicitudes pendientes) y API key de cada dispositivo http. Todo con sesión.
import { api } from '#src/shared/lib/api.js';

export const listPending = () => api('/api/pairing/pending');
// El backend exige el código; la interfaz envía el de la fila (el usuario ya lo comprobó contra su dispositivo).
export const acceptPending = (id, code) => api(`/api/pairing/pending/${encodeURIComponent(id)}/accept`, { method: 'POST', body: { code } });
export const rejectPending = (id) => api(`/api/pairing/pending/${encodeURIComponent(id)}/reject`, { method: 'POST' });

const keyPath = (id) => `/api/devices/${encodeURIComponent(id)}/apikey`;
export const getDeviceKey = (id) => api(keyPath(id)); // {exists, key}
export const createDeviceKey = (id) => api(keyPath(id), { method: 'POST' }); // genera o regenera
export const revokeDeviceKey = (id) => api(keyPath(id), { method: 'DELETE' });

// Vinculación con token de un solo uso (el equipo con el cliente lo canjea con `checkpoint-client link <URL> --token <t>`).
const tokenPath = (id) => `/api/pairing/pending/tokens/${encodeURIComponent(id)}`;
export const createToken = (name) => api('/api/pairing/pending/tokens', { method: 'POST', body: { name } }); // {id, token, expires_in}
export const tokenStatus = (id) => api(tokenPath(id)); // {status: pending|linked|expired, name, expires_in}
export const revokeToken = (id) => api(tokenPath(id), { method: 'DELETE' });
