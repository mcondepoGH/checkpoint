import React, { useCallback, useEffect, useRef, useState } from 'react';
import './_notifications.scss';
import { errText, t as i18nT, useI18n } from '#src/shared/hooks/useI18n.js';
import { fmtDateTime } from '#src/shared/lib/format.js';
import { ui } from '#src/shared/lib/errors.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Badge from '#src/shared/ui/Badge/Badge.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Checkbox from '#src/shared/ui/Checkbox/Checkbox.jsx';
import { cachedAction, cachedRequest, patchCached, peekCached } from '#src/shared/lib/viewCache.js';
import { getNotifications, putEvents, removeDevice, testNotification } from '#src/shared/api/notifications.js';
import {
  actionError,
  EVENTS,
  eventsDirty,
  isThisDevice,
  mergeEvents,
  resultErrorText,
  toggleEvent,
} from '#src/modules/notifications/lib/notifications.js';
import { activateThisDevice, storeDeviceId, storedDeviceId } from '#src/modules/notifications/lib/device.js';
import { currentSubscription, supportStatus, unsubscribe } from '#src/modules/notifications/lib/push.js';

// Texto de «último envío»: correcto o fallido (con su causa) y la fecha; sin registro, «Sin envíos todavía».
function lastText(r, t, locale) {
  if (!r) return t('notifications.last.none');
  const date = fmtDateTime(r.at, locale);
  return r.ok ? t('notifications.last.ok', { date }) : t('notifications.last.failed', { error: resultErrorText(r, t), date });
}

// Bloque «este dispositivo»: el motivo por el que no se puede, o el botón de activar/desactivar.
function ThisDevice({ status, active, busy, onToggle }) {
  const { t } = useI18n();
  if (status !== 'ok') return <p className="notify-status muted">{t(`notifications.${status}`)}</p>;
  return (
    <div className="row">
      <Button variant={active ? undefined : 'primary'} disabled={busy} onClick={onToggle}>
        {active ? t('notifications.disable') : t('notifications.enable')}
      </Button>
    </div>
  );
}

// Formulario de avisos (presentacional): el estado, el navegador y las llamadas viven en NotificationsPanel.
// `msg` es {kind:'ok'|'error', body}: `body` es un error o mensaje {code} (se traduce al pintar).
export function NotificationsForm({ saved, events, onEvents, status, hasSub, thisId, busy, msg, onSave, onToggle, onRemove, onTest }) {
  const { t, locale } = useI18n();
  const devices = saved.devices || [];
  const active = devices.some((d) => isThisDevice(d, thisId, hasSub));
  const dirty = eventsDirty(events, saved);
  return (
    <section className="card notifications" aria-labelledby="notifications-title">
      <h3 id="notifications-title">{t('notifications.title')}</h3>
      <p className="muted">{t('notifications.intro')}</p>

      <ThisDevice status={status} active={active} busy={busy} onToggle={onToggle} />

      <fieldset className="notify-events">
        <legend>{t('notifications.events')}</legend>
        {EVENTS.map((ev) => (
          <Checkbox
            key={ev}
            checked={events.includes(ev)}
            onChange={(e) => onEvents(toggleEvent(events, ev, e.target.checked))}
            label={t(`notifications.event.${ev}`)}
          />
        ))}
      </fieldset>
      <div className="row">
        <Button variant="primary" disabled={busy || !dirty} onClick={onSave}>
          {t('common.save')}
        </Button>
      </div>

      <h4 className="notify-devices-title">{t('notifications.devices')}</h4>
      {devices.length === 0 ? (
        <p className="muted">{t('notifications.devicesEmpty')}</p>
      ) : (
        <ul className="notify-devices">
          {devices.map((d) => (
            <li key={d.id} className="notify-device">
              <div className="notify-device-info">
                <strong className="notify-device-label">{d.label}</strong>
                {isThisDevice(d, thisId, hasSub) && <Badge status="ok">{t('notifications.thisDevice')}</Badge>}
                <small className="muted">{t('notifications.added', { date: fmtDateTime(d.created, locale) })}</small>
              </div>
              <Button
                variant="danger"
                disabled={busy}
                aria-label={t('notifications.removeLabel', { label: d.label })}
                onClick={() => onRemove(d)}
              >
                {t('notifications.remove')}
              </Button>
            </li>
          ))}
        </ul>
      )}

      <div className="row">
        <Button disabled={busy || devices.length === 0} onClick={onTest}>
          {t('notifications.test')}
        </Button>
      </div>

      <div role="status" aria-live="polite">
        {msg && (
          <Alert as="span" variant={msg.kind} inline>
            {errText(msg.body)}
          </Alert>
        )}
      </div>

      <p className="notify-last muted">{lastText(saved.last_result, t, locale)}</p>
    </section>
  );
}

// Tarjeta «Notificaciones» de Configuración: se guarda por su cuenta (endpoint /api/notifications), sin pasar por config.yaml.
// Solo se monta al abrir su subpestaña, así que la petición de carga no se hace antes.
export default function NotificationsPanel() {
  const [saved, setSaved] = useState(() => peekCached('notifications')); // null = aún sin respuesta
  const [events, setEvents] = useState(() => [...(saved?.events || [])]);
  const savedRef = useRef(saved);
  savedRef.current = saved;
  const [status, setStatus] = useState(() => (typeof window === 'undefined' ? 'unsupported' : supportStatus(window)));
  const [hasSub, setHasSub] = useState(false);
  const [thisId, setThisId] = useState(() => (typeof window === 'undefined' ? '' : storedDeviceId(window)));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  const apply = (s) => {
    setSaved(s);
    setEvents([...(s.events || [])]);
  };

  // Toda respuesta con los ajustes completos pasa por la caché (carga y cambios).
  const keep = (change) => cachedAction('notifications', change);

  const load = useCallback(async () => {
    try {
      const s = await cachedRequest('notifications', getNotifications);
      const prev = savedRef.current;
      setSaved(s);
      setEvents((cur) => mergeEvents(cur, prev, s));
    } catch (e) {
      setMsg({ kind: 'error', body: e });
    }
  }, []);
  useEffect(() => {
    load();
    if (supportStatus(window) === 'ok') {
      currentSubscription(window)
        .then((s) => setHasSub(!!s))
        .catch(() => {});
    }
  }, [load]);

  // Ejecuta una acción con `busy` y el mensaje de resultado (un error se guarda tal cual y se traduce al pintar).
  const run = async (fn) => {
    setBusy(true);
    setMsg(null);
    try {
      await fn();
    } catch (e) {
      if (e?.message === 'permission_denied') setStatus(supportStatus(window));
      setMsg(actionError(e));
    } finally {
      setBusy(false);
    }
  };

  const enable = async () => {
    const r = await keep(() => activateThisDevice(window, saved.vapid_public_key));
    setThisId(r.id);
    setHasSub(true);
    apply(r);
  };

  const drop = async (device) => {
    const mine = isThisDevice(device, thisId, hasSub);
    try {
      apply(await keep(() => removeDevice(device.id)));
    } catch (e) {
      if (e?.code !== 'err.notify.device_missing') throw e;
      await load();
    }
    if (mine || device.id === thisId) {
      await unsubscribe(window).catch(() => {});
      storeDeviceId(window, '');
      setThisId('');
      setHasSub(false);
    }
  };

  const test = async () => {
    const r = await testNotification();
    setSaved((s) => ({ ...s, last_result: r.last_result }));
    patchCached('notifications', (s) => ({ ...s, last_result: r.last_result }));
    setMsg(
      r.ok
        ? { kind: 'ok', body: ui('notifications.testOk', { count: r.last_result.sent }) }
        : { kind: 'error', body: ui('notifications.testFail', { error: resultErrorText(r.last_result, i18nT) }) },
    );
    if (r.last_result.removed) await load(); // los dispositivos caducados ya no están
  };

  if (!saved) {
    return msg ? (
      <section className="card notifications">
        <Alert variant="error" role="alert">
          {errText(msg.body)}
        </Alert>
      </section>
    ) : null;
  }
  const mine = saved.devices.find((d) => isThisDevice(d, thisId, hasSub));
  return (
    <NotificationsForm
      saved={saved}
      events={events}
      onEvents={setEvents}
      status={status}
      hasSub={hasSub}
      thisId={thisId}
      busy={busy}
      msg={msg}
      onSave={() =>
        run(async () => {
          apply(await keep(() => putEvents(events)));
          setMsg({ kind: 'ok', body: ui('notifications.saved') });
        })
      }
      onToggle={() => run(() => (mine ? drop(mine) : enable()))}
      onRemove={(d) => run(() => drop(d))}
      onTest={() => run(test)}
    />
  );
}
