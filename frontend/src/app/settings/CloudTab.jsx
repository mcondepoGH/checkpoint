import React, { useEffect, useState } from 'react';
import { CloudConnection, CloudStatus, showsConnection } from '#src/modules/cloud/index.js';
import { getCloud, putEnabled } from '#src/shared/api/cloud.js';
import { cachedAction, cachedRequest, peekCached } from '#src/shared/lib/viewCache.js';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Loading from '#src/shared/ui/Loading/Loading.jsx';

// Subpestaña «Copias en la nube». Se monta al abrirla y sigue montada (no se pierde lo escrito); se guarda por su cuenta.
export default function Cloud({ active }) {
  useI18n(); // los errores se traducen al pintar
  const [state, setState] = useState(() => peekCached('cloud')); // null = aún sin respuesta
  const [loadError, setLoadError] = useState(null);
  const [toggleError, setToggleError] = useState(null);
  const [busy, setBusy] = useState('');
  const [settingUp, setSettingUp] = useState(false);
  // Sin configurar al llegar: la tarjeta de conexión sigue a la vista tras guardar, hasta que se use el interruptor.
  if (state && !state.configured && !settingUp) setSettingUp(true);

  useEffect(() => {
    if (!active) return;
    cachedRequest('cloud', getCloud).then(
      (s) => {
        setState(s);
        setLoadError(null);
      },
      (e) => setLoadError(e),
    );
  }, [active]);

  const toggle = async (enabled) => {
    setBusy('toggle');
    setToggleError(null);
    try {
      setState(await cachedAction('cloud', () => putEnabled(enabled)));
      setSettingUp(false);
    } catch (e) {
      setToggleError(e);
    } finally {
      setBusy('');
    }
  };

  const failed = loadError && (
    <Alert variant="error" role="alert">
      {errText(loadError)}
    </Alert>
  );
  if (!state) return failed || <Loading />;
  return (
    <>
      {failed}
      <CloudStatus state={state} busy={!!busy} error={toggleError} onToggle={toggle} />
      {showsConnection(state, settingUp) && <CloudConnection saved={state} onSaved={setState} busy={busy} onBusy={setBusy} />}
    </>
  );
}
