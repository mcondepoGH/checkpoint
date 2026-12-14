// Un solo reloj de 1 s para todo el plugin (panel y seguimiento de «Sincronizar todo»): existe solo mientras haya suscriptores.
const subs = new Set<() => void>();
let timer: ReturnType<typeof setInterval> | null = null;

/** Llama a `fn` cada segundo; devuelve la baja. Un fallo de un suscriptor no impide llamar a los demás. */
export function subscribe(fn: () => void): () => void {
  // Envoltorio propio: la misma `fn` suscrita dos veces cuenta como dos suscriptores.
  const s = () => fn();
  subs.add(s);
  if (!timer)
    timer = setInterval(() => {
      for (const f of [...subs])
        try {
          if (subs.has(f)) f(); // uno dado de baja durante esta vuelta no se llama
        } catch {
          /* un suscriptor roto no para a los demás */
        }
    }, 1000);
  return () => {
    subs.delete(s);
    if (!subs.size && timer) {
      clearInterval(timer);
      timer = null;
    }
  };
}
