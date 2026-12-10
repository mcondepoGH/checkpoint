// Lógica del diálogo «Añadir dispositivo» sin React (se prueba sin navegador).
export const TOKEN_POLL_MS = 2000;
// Sección de instalación del README del cliente (no hay otro enlace parecido en la app).
export const INSTALL_URL = 'https://github.com/mcondepoGH/checkpoint/blob/main/checkpoint-client/README.md#instalación';

export const linkCommand = (hub, token) => `checkpoint-client link ${String(hub).replace(/\/+$/, '')} --token ${token}`;

export const formatMmSs = (s) => {
  const n = Math.max(0, Math.floor(s));
  return `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`;
};

// Fase tras consultar el estado del token: `status` del hub (pending|linked|expired) y segundos que quedan en el reloj local.
export function phaseOf(status, left) {
  if (status === 'linked') return 'linked';
  if (status === 'expired' || left <= 0) return 'expired';
  return 'waiting';
}

// Cerrar o cancelar revoca el token solo si sigue pendiente.
export const revokeNeeded = (phase, id) => phase === 'waiting' && Boolean(id);

// Al llegar la cuenta atrás local a 0, una última consulta antes de dar el token por caducado: puede haberse vinculado en el último segundo.
export async function finalCheck(fetchStatus) {
  try {
    const r = await fetchStatus();
    return { phase: phaseOf(r?.status, 0), name: r?.name };
  } catch {
    return { phase: 'expired' };
  }
}
