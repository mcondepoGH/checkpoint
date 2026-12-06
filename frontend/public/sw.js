// Service worker mínimo: existe para cumplir los criterios de instalación de la PWA y para mostrar las notificaciones push
// de los avisos (fallos de sincronización). NO cachea nada.
// La app solo funciona con el servidor (API autenticada, SSE) y el HTML nunca se cachea (ver backend), así que
// no hay modo sin conexión que ofrecer y no puede quedarse una interfaz vieja ni datos sensibles en caché.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
// Sin respondWith: todas las peticiones (incluida /api) van directas a la red.
self.addEventListener('fetch', () => {});

// Notificación push: carga `{title, body, tag}` en JSON (si no lo es, el texto en bruto es el cuerpo).
// Con `tag`, una alerta nueva del mismo juego sustituye a la anterior y vuelve a avisar (renotify).
self.addEventListener('push', (event) => {
  let data = {};
  if (event.data) {
    try {
      data = event.data.json();
    } catch {
      data = { body: event.data.text() };
    }
  }
  const options = {
    body: data.body || '',
    icon: 'icon-192.png',
    badge: 'icon-192.png',
    data: { url: self.registration.scope },
  };
  if (data.tag) {
    options.tag = data.tag;
    options.renotify = true;
  }
  event.waitUntil(self.registration.showNotification(data.title || 'Checkpoint', options));
});

// Al pulsar: cierra la notificación y enfoca una ventana abierta de la app, o abre una nueva.
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const scope = self.registration.scope;
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
      const open = list.find((c) => c.url.startsWith(scope));
      return open ? open.focus() : self.clients.openWindow(scope);
    }),
  );
});
