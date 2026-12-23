// Qué mostrar del estado del hub: sin dato, espera o fallo; con dato, un refresco fallido conserva lo pintado.
export const statusView = (status, error) => ({ loading: status === null && !error, error: status === null ? error : null });
