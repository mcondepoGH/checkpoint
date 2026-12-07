// localStorage sin sobresaltos: el acceso o las operaciones pueden lanzar (modo privado, cuota, política del navegador).

// `win.localStorage` o null si el acceso lanza (también con `win` indefinido: pasar `globalThis.window` fuera del navegador).
export const storeOf = (win) => {
  try {
    return win.localStorage;
  } catch {
    return null;
  }
};
// Sobre un almacén ya obtenido (inyectable en pruebas): '' si no hay valor, no hay almacén o falla.
export const readItem = (storage, key) => {
  try {
    return storage?.getItem(key) || '';
  } catch {
    return '';
  }
};
// Valor vacío = borra la clave. Sin almacén o con fallo, no hace nada.
export const writeItem = (storage, key, value) => {
  try {
    if (value) storage?.setItem(key, value);
    else storage?.removeItem(key);
  } catch {
    /* sin almacenamiento: no se recuerda */
  }
};
export const readKey = (win, key) => readItem(storeOf(win), key);
export const writeKey = (win, key, value) => writeItem(storeOf(win), key, value);
