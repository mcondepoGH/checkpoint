// Últimos datos conocidos de cada vista (memoria del módulo, clave -> valor): al volver se pintan al instante y se
// refrescan por detrás. `null` = aún sin respuesta del servidor. Se vacía entera al quedarse sin sesión; nunca guardar
// secretos (API key, claves).
const values = new Map();
const latest = new Map(); // clave -> turno de la última petición o invalidación: lo anterior ya no se guarda
let turn = 0;
const pending = new Map(); // key -> promesa de la última petición
const early = new Map(); // key -> petición adelantada aún en vuelo, que nadie ha recogido
const acted = new Map(); // key -> turno de la última acción aplicada
let cleared = 0; // veces que se ha vaciado

export const peekCached = (key) => (values.has(key) ? values.get(key) : null);

const stamp = (key) => {
  latest.set(key, ++turn);
  return turn;
};

// Una lectura superada (otra posterior, una acción o `dropCached`) no vale: quien la pidió recibe lo guardado, o la
// posterior (con su fallo), o una lectura nueva. Solo para lecturas; los cambios van por `cachedAction`.
export function cachedRequest(key, request) {
  const ahead = early.get(key);
  if (ahead) {
    early.delete(key);
    return ahead;
  }
  const mine = stamp(key);
  const newer = () => (values.has(key) ? values.get(key) : (pending.get(key) ?? cachedRequest(key, request)));
  const promise = request().then(
    (value) => {
      if (!latest.has(key)) return value; // caché vaciada: se salió
      if (latest.get(key) !== mine) return newer();
      values.set(key, value);
      return value;
    },
    (error) => {
      if (!latest.has(key) || latest.get(key) === mine) throw error;
      if (values.has(key)) return values.get(key);
      if (pending.has(key)) return pending.get(key);
      throw error;
    },
  );
  pending.set(key, promise);
  return promise;
}

// Un cambio: su respuesta se guarda y deja superadas las lecturas en vuelo. Una acción anterior no pisa a una posterior ya
// aplicada, su fallo no toca nada y, si entre tanto se vació la caché, no se guarda.
export function cachedAction(key, request) {
  const mine = ++turn;
  const session = cleared;
  return request().then((value) => {
    if (session !== cleared) return value;
    if (acted.get(key) > mine) return values.has(key) ? values.get(key) : value;
    acted.set(key, mine);
    stamp(key);
    values.set(key, value);
    pending.delete(key);
    early.delete(key);
    return value;
  });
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
  acted.clear();
  cleared++;
}
