// Avisos Web Push: ajustes, dispositivos suscritos y envío de prueba (los endpoints y claves nunca vuelven de la API).
import { api } from '#src/shared/lib/api.js';

export const getNotifications = () => api('/api/notifications');
export const putEvents = (events) => api('/api/notifications', { method: 'PUT', body: { events } });
export const addSubscription = ({ subscription, label }) =>
  api('/api/notifications/subscriptions', { method: 'POST', body: { subscription, label } });
export const removeDevice = (id) => api(`/api/notifications/subscriptions/${encodeURIComponent(id)}`, { method: 'DELETE' });
export const testNotification = () => api('/api/notifications/test', { method: 'POST' });
