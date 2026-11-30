// Tipo de un dispositivo para mostrarlo: 'client' (checkpoint-client), 'deck' (plugin de la Deck), 'unknown' (http sin `agent`: vinculado
// antes de que el hub lo guardara), 'local' o 'ssh'. Acepta el dispositivo del borrador o el de los lanzadores ({ http, agent, local }).
export function deviceKind(d) {
  if (d?.http) return d.agent === 'client' || d.agent === 'deck' ? d.agent : 'unknown';
  return d?.local ? 'local' : 'ssh';
}

// Clave del catálogo con la etiqueta (insignia) de cada tipo.
export const DEVICE_BADGE_KEY = {
  client: 'device.agent.client',
  deck: 'device.agent.deck',
  unknown: 'device.http.badge',
  local: 'device.local.badge',
  ssh: 'device.ssh.badge',
};
