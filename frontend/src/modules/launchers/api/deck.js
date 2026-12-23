// Información del plugin de Steam Deck (público: no necesita sesión). La descarga es un enlace directo, no pasa por aquí.
import { api } from '#src/shared/lib/api.js';
import { normalizeInfo } from '#src/modules/launchers/lib/deck.js';

export const getDeckPluginInfo = () => api('/api/deck/plugin/info');
export const fetchDeckPlugin = () => getDeckPluginInfo().then(normalizeInfo);
