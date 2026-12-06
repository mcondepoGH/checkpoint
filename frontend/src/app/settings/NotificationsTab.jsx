import React from 'react';
import { NotificationsPanel } from '#src/modules/notifications/index.js';

// Subpestaña «Notificaciones» de Configuración: notificaciones push cuando una sincronización falla. Solo se monta al abrirla (el contenedor la
// pinta únicamente cuando está activa), así que su petición de carga no se hace antes. Se guarda por su cuenta, sin el borrador de config.yaml.
export default function Notifications() {
  return <NotificationsPanel />;
}
