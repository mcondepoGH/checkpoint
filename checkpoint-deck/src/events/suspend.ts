// Diagnóstico de suspender y reanudar la Deck. Pieza sin dependencias de Decky ni React, para probarla con Node.
// Escucha `SteamClient.System.RegisterForOnSuspendRequest` y `RegisterForOnResumeFromSuspend` (API INTERNA sin contrato estable: puede no existir)
// y solo avisa del tipo de evento; no cambia cómo se detectan abrir y cerrar juegos.
interface Registration {
  unregister?: () => void;
}
type Register = (cb: () => void) => Registration | undefined;
interface SteamLike {
  System?: {
    RegisterForOnSuspendRequest?: Register;
    RegisterForOnResumeFromSuspend?: Register;
  };
}
export type PowerKind = "suspend" | "resume" | "unavailable";

/** Registra los dos escuchadores. Devuelve la función que los quita (idempotente). Nunca lanza: si falta la API avisa una vez con `unavailable`. */
export function startSuspendWatch(
  steam: SteamLike | undefined,
  onEvent: (kind: PowerKind) => void,
  onError: (e: Error) => void,
): () => void {
  const safe = (f: () => void) => {
    try {
      f();
    } catch (e) {
      try {
        onError(e instanceof Error ? e : new Error(String(e)));
      } catch {
        /* el diagnóstico no puede romper nada */
      }
    }
  };
  const sys = steam?.System;
  const onSuspend = sys?.RegisterForOnSuspendRequest;
  const onResume = sys?.RegisterForOnResumeFromSuspend;
  const regs: Registration[] = [];
  const stopAll = () => {
    for (const r of regs.splice(0)) {
      try {
        r?.unregister?.();
      } catch {
        /* al descargar el plugin no hay nada más que hacer */
      }
    }
  };
  if (typeof onSuspend !== "function" || typeof onResume !== "function") {
    safe(() => onEvent("unavailable"));
    return () => undefined;
  }
  try {
    const a = onSuspend.call(sys, () => safe(() => onEvent("suspend")));
    if (a) regs.push(a);
    const b = onResume.call(sys, () => safe(() => onEvent("resume")));
    if (b) regs.push(b);
  } catch {
    stopAll();
    safe(() => onEvent("unavailable"));
    return () => undefined;
  }
  let stopped = false;
  return () => {
    if (stopped) return;
    stopped = true;
    stopAll();
  };
}
