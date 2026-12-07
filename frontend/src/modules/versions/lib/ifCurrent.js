// Descarta respuestas tardías: `fn` solo se aplica si `g` sigue siendo el juego elegido (`current()`).
export const ifCurrent = (current, g, fn) => (v) => {
  if (current() === g) fn(v);
};
