// Sondeo: si aún no hay dato (falló la carga), rellena los campos; después solo refresca el estado, sin pisar la edición.
export const applyPoll = (filled, data, fill, refresh) => (filled ? refresh : fill)(data);
