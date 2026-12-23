import React, { useEffect, useState } from 'react';
import './_push-prompt.scss';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import { getNotifications } from '#src/shared/api/notifications.js';
import { DISMISS_KEY, activateThisDevice, evaluatePrompt } from '#src/modules/notifications/lib/device.js';
import { writeKey } from '#src/shared/lib/storage.js';
import { dropCached } from '#src/shared/lib/viewCache.js';

// Barra presentacional: texto, «Activar» y «Ahora no»; `error` es un error de la API (se traduce al pintar).
export function PushPromptBar({ busy, error, onEnable, onLater }) {
  const { t } = useI18n();
  return (
    <section className="push-prompt" aria-label={t('notifications.prompt.text')}>
      <p className="push-prompt-text">{t('notifications.prompt.text')}</p>
      <div className="push-prompt-actions">
        <Button variant="primary" disabled={busy} onClick={onEnable}>
          {t('notifications.prompt.enable')}
        </Button>
        <Button disabled={busy} onClick={onLater}>
          {t('notifications.prompt.later')}
        </Button>
      </div>
      {error && (
        <Alert variant="error" role="alert" className="push-prompt-error">
          {errText(error)}
        </Alert>
      )}
    </section>
  );
}

// Invitación a activar las notificaciones al abrir la app (solo en la app con sesión). Con soporte, sin permiso denegado,
// sin este dispositivo activo y sin haberla descartado. El permiso exige un gesto del usuario, de ahí el botón.
export default function PushPrompt() {
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let live = true;
    evaluatePrompt(window)
      .then((s) => live && setShow(s))
      .catch(() => {}); // un fallo aquí nunca molesta
    return () => {
      live = false;
    };
  }, []);

  const enable = async () => {
    setBusy(true);
    setError(null);
    try {
      const saved = await getNotifications();
      await activateThisDevice(window, saved.vapid_public_key);
      dropCached('notifications'); // este dispositivo ya está en la lista
      setShow(false);
    } catch (e) {
      if (e?.message === 'permission_denied')
        setShow(false); // el panel mostrará el texto de «bloqueadas»
      else setError(e);
    } finally {
      setBusy(false);
    }
  };
  const later = () => {
    writeKey(window, DISMISS_KEY, '1');
    setShow(false);
  };

  return show ? <PushPromptBar busy={busy} error={error} onEnable={enable} onLater={later} /> : null;
}
