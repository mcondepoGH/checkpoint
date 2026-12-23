// Últimos datos conocidos de cada vista (memoria del módulo, clave -> valor): al volver se pintan al instante y se
// refrescan por detrás. `null` = aún sin respuesta del servidor. Se vacía entera al quedarse sin sesión; nunca guardar
// secretos (API key, claves).
const values = new Map();
const latest = new Map(); // clave -> turno de la última petición o invalidación: lo anterior ya no se guarda
let turn = 0;
const pending = new Map(); // key -> promesa de la última petición
const early = new Map(); // key -> petición adelantada aún en vuelo, que nadie ha recogido

export const peekCached = (key) => (values.has(key) ? values.get(key) : null);

const stamp = (key) => {
  latest.set(key, ++turn);
  return turn;
};

// Una petición superada (otra posterior o `dropCached`) no vale: quien la pidió recibe lo guardado, o la posterior (con su
// fallo), o una lectura nueva con `reread`. Las acciones pasan `reread` para no repetirse, y su propio fallo se propaga.
export function cachedRequest(key, request, reread = request) {
  const ahead = early.get(key);
  if (ahead) {
    early.delete(key);
    return ahead;
  }
  const mine = stamp(key);
  const newer = () => (values.has(key) ? values.get(key) : (pending.get(key) ?? cachedRequest(key, reread)));
  const promise = request().then(
    (value) => {
      if (!latest.has(key)) return value; // caché vaciada: se salió
      if (latest.get(key) !== mine) return newer();
      values.set(key, value);
      return value;
    },
    (error) => {
      if (reread !== request || !latest.has(key) || latest.get(key) === mine) throw error;
      if (values.has(key)) return values.get(key);
      if (pending.has(key)) return pending.get(key);
      throw error;
    },
  );
  pending.set(key, promise);
  return promise;
}

// Adelanta una petición que nadie ha hecho aún: la primera lectura que llegue con ella en vuelo la reutiliza. Su fallo
// solo lo ve quien la reutilice.
export function prefetch(key, request) {
  if (pending.has(key)) return pending.get(key);
  const run = cachedRequest(key, request);
  early.set(key, run);
  const done = () => early.get(key) === run && early.delete(key);
  run.then(done, done);
  return run;
}
export function dropCached(key) {
  stamp(key);
  values.delete(key);
  pending.delete(key);
  early.delete(key);
}
export function patchCached(key, fn) {
  if (!values.has(key)) return;
  stamp(key);
  values.set(key, fn(values.get(key)));
}

export function clearViewCache() {
  values.clear();
  latest.clear();
  pending.clear();
  early.clear();
}
