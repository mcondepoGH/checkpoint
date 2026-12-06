import React, { useCallback, useEffect, useState } from 'react';
import './_notifications.scss';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import { fmtDateTime } from '#src/shared/lib/format.js';
import { ui } from '#src/shared/lib/errors.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Checkbox from '#src/shared/ui/Checkbox/Checkbox.jsx';
import Field from '#src/shared/ui/Field/Field.jsx';
import Input from '#src/shared/ui/Input/Input.jsx';
import Select from '#src/shared/ui/Select/Select.jsx';
import Switch from '#src/shared/ui/Switch/Switch.jsx';
import { getNotifications, putNotifications, testNotification } from '#src/shared/api/notifications.js';
import {
  EVENTS,
  FORMATS,
  buildPayload,
  formFromSaved,
  isDirty,
  resultBody,
  resultErrorText,
  toggleEvent,
} from '#src/modules/notifications/lib/notifications.js';

// Texto de «último envío»: correcto o fallido (con su causa) y la fecha; sin registro, «Sin envíos todavía».
function lastText(r, t, locale) {
  if (!r) return t('notifications.last.none');
  const date = fmtDateTime(r.at, locale);
  return r.ok ? t('notifications.last.ok', { date }) : t('notifications.last.failed', { error: resultErrorText(r, t), date });
}

// Formulario de avisos (presentacional): el estado y las llamadas viven en NotificationsPanel.
// `msg` y `testMsg` son {kind:'ok'|'error', body}: `body` es un error o mensaje {code} (se traduce al pintar).
export function NotificationsForm({ saved, form, onForm, busy, msg, testMsg, serverErr, onSave, onTest, onClear }) {
  const { t, locale } = useI18n();
  const dirty = isDirty(form, saved);
  const set = (patch) => onForm({ ...form, ...patch });
  return (
    <section className="card notifications" aria-labelledby="notifications-title">
      <h3 id="notifications-title">{t('notifications.title')}</h3>
      <p className="muted">{t('notifications.intro')}</p>

      <Switch checked={form.enabled} onChange={(e) => set({ enabled: e.target.checked })} label={t('notifications.enable')} />

      <Field
        label={t('notifications.url')}
        error={serverErr}
        hint={saved.url_set ? t('notifications.urlSaved', { url: saved.url_masked }) : undefined}
      >
        {(p) => (
          <Input
            {...p}
            type="url"
            autoComplete="off"
            spellCheck={false}
            inputMode="url"
            value={form.url}
            onChange={(e) => set({ url: e.target.value })}
          />
        )}
      </Field>

      <Field label={t('notifications.format')}>
        {(p) => (
          <Select
            {...p}
            value={form.format}
            onChange={(e) => set({ format: e.target.value })}
            options={FORMATS.map((f) => ({ value: f, label: t(`notifications.formats.${f}`) }))}
          />
        )}
      </Field>

      <fieldset className="notify-events">
        <legend>{t('notifications.events')}</legend>
        {EVENTS.map((ev) => (
          <Checkbox
            key={ev}
            checked={form.events.includes(ev)}
            onChange={(e) => set({ events: toggleEvent(form.events, ev, e.target.checked) })}
            label={t(`notifications.event.${ev}`)}
          />
        ))}
      </fieldset>

      <div className="row">
        <Button variant="primary" disabled={busy || !dirty} onClick={onSave}>
          {t('common.save')}
        </Button>
        <Button disabled={busy || !saved.url_set || dirty} onClick={onTest}>
          {t('notifications.test')}
        </Button>
        {saved.url_set && (
          <Button variant="danger" disabled={busy} onClick={onClear}>
            {t('notifications.clearUrl')}
          </Button>
        )}
      </div>
      {saved.url_set && dirty && <small className="muted">{t('notifications.testNeedsSave')}</small>}

      <div role="status" aria-live="polite">
        {msg && (
          <Alert as="span" variant={msg.kind} inline>
            {errText(msg.body)}
          </Alert>
        )}
        {testMsg && (
          <Alert as="span" variant={testMsg.kind} inline>
            {errText(testMsg.body)}
          </Alert>
        )}
      </div>

      <p className="notify-last muted">{lastText(saved.last_result, t, locale)}</p>
    </section>
  );
}

// Tarjeta «Avisos por webhook» de Configuración: se guarda por su cuenta (endpoint /api/notifications), sin pasar por config.yaml.
// Solo se monta al abrir su subpestaña, así que la petición de carga no se hace antes.
export default function NotificationsPanel() {
  const [saved, setSaved] = useState(null);
  const [form, setForm] = useState(formFromSaved(null));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const [testMsg, setTestMsg] = useState(null);
  const [serverErr, setServerErr] = useState('');

  const apply = (s) => {
    setSaved(s);
    setForm(formFromSaved(s));
  };

  const load = useCallback(async () => {
    try {
      apply(await getNotifications());
    } catch (e) {
      setMsg({ kind: 'error', body: e });
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const send = async (body, okMsg) => {
    setBusy(true);
    setMsg(null);
    setTestMsg(null);
    setServerErr('');
    try {
      apply(await putNotifications(body));
      setMsg({ kind: 'ok', body: ui(okMsg) });
    } catch (e) {
      if (e.code === 'err.notify.url_invalid') setServerErr({ code: e.code, params: e.params });
      setMsg({ kind: 'error', body: e });
    } finally {
      setBusy(false);
    }
  };

  const test = async () => {
    setBusy(true);
    setMsg(null);
    setTestMsg(null);
    try {
      const r = await testNotification();
      setSaved((s) => ({ ...s, last_result: r.last_result }));
      setTestMsg(r.ok ? { kind: 'ok', body: ui('notifications.testOk') } : { kind: 'error', body: resultBody(r.last_result) });
    } catch (e) {
      setTestMsg({ kind: 'error', body: e });
    } finally {
      setBusy(false);
    }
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
  return (
    <NotificationsForm
      saved={saved}
      form={form}
      onForm={setForm}
      busy={busy}
      msg={msg}
      testMsg={testMsg}
      serverErr={serverErr}
      onSave={() => send(buildPayload(form), 'notifications.saved')}
      onTest={test}
      onClear={() => send(buildPayload(form, { clearUrl: true }), 'notifications.cleared')}
    />
  );
}
