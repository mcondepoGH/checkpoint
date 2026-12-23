// Datos que se adelantan con la app ya pintada: [clave de caché, petición].
export function aheadRequests(games, { loadVersions, loadLaunchers, getScheduler, getNotifications }) {
  const game = Object.keys(games)[0]; // solo el que Versiones abre por defecto: listar recorre ficheros
  const versions = game
    ? [
        [`versions:${game}`, () => loadVersions().then((m) => m.listVersions(game))],
        [`limit:${game}`, () => loadVersions().then((m) => m.getVersionsLimit(game))],
      ]
    : [];
  return [
    ...versions,
    ['scheduler', getScheduler],
    ['notifications', getNotifications],
    ['deckPlugin', () => loadLaunchers().then((m) => m.fetchDeckPlugin())],
  ];
}
