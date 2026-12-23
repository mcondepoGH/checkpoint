// Temporizador con su cancelación, para usarlo tal cual en un efecto.
export const after = (ms, fn) => {
  const timer = setTimeout(fn, ms);
  return () => clearTimeout(timer);
};
