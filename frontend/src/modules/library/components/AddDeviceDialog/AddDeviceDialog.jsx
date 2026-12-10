import React, { useEffect, useRef, useState } from 'react';
import { createToken, revokeToken, tokenStatus } from '#src/modules/library/api/pairing.js';
import {
  INSTALL_URL,
  TOKEN_POLL_MS,
  finalCheck,
  formatMmSs,
  linkCommand,
  phaseOf,
  revokeNeeded,
} from '#src/modules/library/lib/addDevice.js';
import { afterAccept } from '#src/modules/library/lib/pairing.js';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import { startPolling } from '#src/shared/lib/poll.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import CopyBox from '#src/shared/ui/CopyBox/CopyBox.jsx';
import Field from '#src/shared/ui/Field/Field.jsx';
import Input from '#src/shared/ui/Input/Input.jsx';
import Modal from '#src/shared/ui/Modal/Modal.jsx';
import './_add-device-dialog.scss';

const defaultHub = () => (typeof window !== 'undefined' ? window.location.origin : '');

// Diálogo «Añadir dispositivo»: «Equipo con el cliente» genera un token de un solo uso y muestra el comando de `checkpoint-client link`;
// «SSH o carpeta local» llama a `onManual` (tarjeta en blanco en el borrador) y cierra. El token solo vive en el estado de este componente.
// `dirty`/`onReload`: como en las solicitudes de vinculación, al vincular se recarga la lista solo con el borrador limpio.
// `hub`: URL del hub para el comando (por defecto, el origen de la página). `initial`: estado inicial, solo para pruebas.
export default function AddDeviceDialog({ onClose, onManual, dirty = false, onReload = () => {}, hub = defaultHub(), initial = {} }) {
  const { t } = useI18n();
  const [phase, setPhase] = useState(initial.phase ?? 'choose'); // choose | form | waiting | linked | expired
  const [kind, setKind] = useState('client');
  const [name, setName] = useState(initial.name ?? '');
  const [id, setId] = useState(initial.id ?? null);
  const [token, setToken] = useState(initial.token ?? '');
  const [left, setLeft] = useState(initial.left ?? 0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const anchor = useRef(null);
  const dirtyRef = useRef(dirty);
  dirtyRef.current = dirty;
  const waiting = phase === 'waiting';

  // Al cambiar de fase el botón enfocado se desmonta y el foco cae a BODY (Escape dejaría de cerrar): se devuelve al diálogo.
  useEffect(() => {
    anchor.current?.closest('[role="dialog"]')?.focus();
  }, [phase]);

  // Cuenta atrás local (1 s) y consulta del estado cada 2 s, solo mientras se espera.
  useEffect(() => {
    if (!waiting || !id) return undefined;
    const end = Date.now() + left * 1000;
    let alive = true;
    let settled = false;
    const settle = (next, linkedName) => {
      if (!alive || settled || next === 'waiting') return;
      settled = true;
      if (next === 'linked') {
        setName(linkedName || name);
        if (afterAccept(dirtyRef.current) === 'reload') onReload();
      }
      setPhase(next);
    };
    const tick = setInterval(() => {
      const rest = Math.max(0, Math.ceil((end - Date.now()) / 1000));
      setLeft(rest);
      if (rest <= 0) {
        clearInterval(tick);
        finalCheck(() => tokenStatus(id)).then((r) => settle(r.phase, r.name));
      }
    }, 1000);
    const stop = startPolling(() => {
      tokenStatus(id)
        .then((r) => settle(phaseOf(r?.status, Math.ceil((end - Date.now()) / 1000)), r?.name))
        .catch((e) => {
          if (e?.status === 404) settle('expired'); // revocado o purgado
        });
    }, TOKEN_POLL_MS);
    return () => {
      alive = false;
      clearInterval(tick);
      stop();
    };
    // `left` solo fija el instante de caducidad al empezar a esperar.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waiting, id]);

  const close = () => {
    if (revokeNeeded(phase, id)) revokeToken(id).catch(() => {});
    onClose();
  };

  const generate = async (e) => {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await createToken(name.trim());
      setId(r.id);
      setToken(r.token);
      setLeft(Number(r.expires_in) || 0);
      setPhase('waiting');
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const next = () => {
    if (kind === 'manual') {
      onManual();
      onClose();
    } else setPhase('form');
  };

  return (
    <Modal title={t('addDevice.title')} onClose={close}>
      {phase === 'choose' && (
        <>
          <fieldset className="add-device-options">
            <legend className="sr-only">{t('addDevice.choose')}</legend>
            {[
              ['client', 'optClient'],
              ['manual', 'optManual'],
            ].map(([k, key]) => (
              <label key={k} className={kind === k ? 'add-device-option on' : 'add-device-option'}>
                <input type="radio" name="add-device-kind" value={k} checked={kind === k} onChange={() => setKind(k)} />
                <span>
                  <strong>{t(`addDevice.${key}`)}</strong>
                  <small className="muted">{t(`addDevice.${key}Hint`)}</small>
                </span>
              </label>
            ))}
          </fieldset>
          <div className="row end">
            <Button onClick={close}>{t('common.cancel')}</Button>
            <Button variant="primary" onClick={next}>
              {t('addDevice.next')}
            </Button>
          </div>
        </>
      )}
      <span hidden ref={anchor} />
      {(phase === 'form' || phase === 'expired') && (
        <form className="add-device-form" onSubmit={generate} noValidate>
          {phase === 'expired' && (
            <div role="status" aria-live="polite">
              <Alert variant="warn" compact>
                {t('addDevice.expired')}
              </Alert>
            </div>
          )}
          <Field label={t('addDevice.name')}>
            {(p) => <Input {...p} value={name} maxLength={64} onChange={(e) => setName(e.target.value)} />}
          </Field>
          {error && (
            <Alert variant="error" compact role="alert">
              {errText(error)}
            </Alert>
          )}
          <div className="row end">
            <Button onClick={close}>{t('common.cancel')}</Button>
            <Button type="submit" variant="primary" disabled={busy || !name.trim()}>
              {busy ? t('addDevice.generating') : t('addDevice.generate')}
            </Button>
          </div>
        </form>
      )}
      {waiting && (
        <>
          <p>{t('addDevice.run')}</p>
          <CopyBox value={linkCommand(hub, token)} label={t('addDevice.commandLabel')} what={t('addDevice.copyWhat')} />
          <p className="muted add-device-foot">{t('addDevice.footer', { time: formatMmSs(left) })}</p>
          <p className="add-device-foot">
            <a href={INSTALL_URL} target="_blank" rel="noopener noreferrer">
              {t('addDevice.install')}
            </a>
          </p>
        </>
      )}
      {(waiting || phase === 'linked') && (
        <div role="status" aria-live="polite" className="add-device-status">
          {waiting ? (
            t('addDevice.waiting')
          ) : (
            <Alert variant={dirty ? 'warn' : 'ok'} compact>
              {t(dirty ? 'addDevice.linkedDirty' : 'addDevice.linked', { name })}
            </Alert>
          )}
        </div>
      )}
      {(waiting || phase === 'linked') && (
        <div className="row end">
          <Button variant={phase === 'linked' ? 'primary' : undefined} onClick={close}>
            {phase === 'linked' ? t('common.close') : t('common.cancel')}
          </Button>
        </div>
      )}
    </Modal>
  );
}
