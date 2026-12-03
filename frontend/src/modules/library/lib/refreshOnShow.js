// ¿Hay que recargar al cambiar la visibilidad? Solo al pasar de oculto a visible.
export const shouldRefresh = (wasActive, active) => !wasActive && Boolean(active);
