// Avisos por webhook: ajustes, guardado y envío de prueba (la URL guardada nunca vuelve completa, solo enmascarada).
import { api } from '#src/shared/lib/api.js';

export const getNotifications = () => api('/api/notifications');
export const putNotifications = (body) => api('/api/notifications', { method: 'PUT', body });
export const testNotification = () => api('/api/notifications/test', { method: 'POST' });
