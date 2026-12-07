import { useCallback, useEffect, useRef, useState } from 'react';
import { ui } from '#src/shared/lib/errors.js';
import { getInstallStatus, getUpdates, installUpdate } from '#src/shared/api/updates.js';
import { phaseFromStatus, reachedVersion, restartTimedOut, restartWaitMs, shouldReloadOnError } from '#src/shared/lib/updates.js';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const reload = () => globalThis.location.reload();

// Actualización con un clic: arranca la instalación, sigue su progreso y, cuando el hub se reinicia, recarga la página.
// `phase`: idle | confirm | checking | downloading | installing | restarting | done | error. `error` es {code, params}
// (o un error de la API) y se traduce al pintar. Un fallo de red durante el reinicio es normal: el hub está parado.
// Si pasa la espera (`restartWaitMs(updateInfo)`: `espera_reinicio` del backend, 120 s por defecto) sin que vuelva con la versión nueva, se muestra el error `updates.install.timeout`.
export default function useUpdateInstall(target, updateInfo) {
  const [phase, setPhase] = useState('idle');
  const [error, setError] = useState(null);
  const alive = useRef(true);
  useEffect(
    () => () => {
      alive.current = false;
    },
    [],
  );

  const fail = (e) => {
    setError(e);
    setPhase('error');
  };

  // Espera a que el hub vuelva (una respuesta HTTP sin 5xx = ya está arriba; un 401 es solo la sesión, perdida al reiniciar; un 5xx es el proxy sin hub).
  const waitRestart = useCallback(async () => {
    setPhase('restarting');
    const startedMs = Date.now();
    const waitMs = restartWaitMs(updateInfo);
    while (alive.current) {
      await sleep(2000);
      if (restartTimedOut(startedMs, Date.now(), waitMs)) return fail(ui('updates.install.timeout'));
      try {
        const info = await getUpdates();
        if (reachedVersion(info, target)) {
          setPhase('done');
          await sleep(1500);
          return reload();
        }
      } catch (e) {
        if (shouldReloadOnError(e)) return reload();
      }
    }
  }, [target, updateInfo]);

  const follow = useCallback(async () => {
    while (alive.current) {
      await sleep(1000);
      let st;
      try {
        st = await getInstallStatus();
      } catch {
        return waitRestart(); // sin respuesta: el hub ya se cerró para actualizarse (o la sesión se perdió: recarga)
      }
      if (st.state === 'error') return fail(st.error ? ui(st.error.code, st.error.params) : null);
      if (st.state === 'restarting') return waitRestart();
      setPhase((p) => phaseFromStatus(p, st));
    }
  }, [waitRestart]);

  const start = useCallback(async () => {
    setError(null);
    setPhase('checking');
    try {
      const st = await installUpdate();
      setPhase((p) => phaseFromStatus(p, st));
    } catch (e) {
      return fail(e);
    }
    return follow();
  }, [follow]);

  return { phase, error, ask: () => setPhase('confirm'), cancel: () => setPhase('idle'), start };
}
