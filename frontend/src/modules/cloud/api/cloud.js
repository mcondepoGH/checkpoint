// Copias en la nube: estado, prueba, guardado de la conexión, activación, qué hacer al borrar y recuperar (las claves nunca vuelven de la API).
import { api } from '#src/shared/lib/api.js';

export const getCloud = () => api('/api/cloud');
export const testCloud = (body) => api('/api/cloud/test', { method: 'POST', body });
export const putConnection = (body) => api('/api/cloud/connection', { method: 'PUT', body });
export const putEnabled = (enabled) => api('/api/cloud/enabled', { method: 'PUT', body: { enabled } });
export const retryCloud = () => api('/api/cloud/retry', { method: 'POST' });
export const putOnDelete = (on_delete) => api('/api/cloud/on-delete', { method: 'PUT', body: { on_delete } });
// Plan de «Recuperar de la nube» (puede tardar) y arranque de la recuperación.
export const getRecovery = (hub) => api(`/api/cloud/recovery${hub ? `?hub=${encodeURIComponent(hub)}` : ''}`);
export const postRecovery = (body) => api('/api/cloud/recovery', { method: 'POST', body });
