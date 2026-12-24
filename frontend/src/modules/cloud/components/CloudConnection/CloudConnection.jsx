import React, { useRef, useState } from 'react';
import './_cloud-connection.scss';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Field from '#src/shared/ui/Field/Field.jsx';
import Input from '#src/shared/ui/Input/Input.jsx';
import { blockable } from '#src/modules/cloud/lib/blockable.js';
import { asksKeys, cancelChange, formOf, isComplete, isDirty, rebase } from '#src/modules/cloud/lib/cloud.js';
import { focusPending, saveConnection, testConnection } from '#src/modules/cloud/lib/connection.js';

// Formulario (presentacional). `busy`: '' | 'test' | 'save' | 'toggle'. `msg`: {kind:'ok'|'error', body}.
export function ConnectionForm({ saved, form, onForm, busy, msg, onTest, onSave }) {
  const { t } = useI18n();
  const asks = asksKeys(form, saved);
  const ready = !busy && isComplete(form, saved);
  const set = (k, v) => onForm({ ...form, [k]: v });
  const saving = busy === 'save';
  const pending = useRef(null); // a dónde va el foco: la clave pedida con «Cambiar» o, si su campo desaparece, ese botón
  const text = (k, label) => (
    <Field label={t(label)}>{(p) => <Input {...p} readOnly={saving} value={form[k]} onChange={(e) => set(k, e.target.value)} />}</Field>
  );
  const key = (k, label, props) => {
    const chosen = !asks && form[`change_${k}`]; // escribe porque pulsó «Cambiar», no porque la dirección lo obligue
    if (asks || chosen)
      return (
        <Field label={t(label)}>
          {(p) => (
            /* Con el foco aquí, si el campo se va (cancelar o guardado), pasa a «Cambiar». */
            <div
              className="row"
              onFocus={() => (pending.current = `change_${k}`)}
              onBlur={(e) => {
                if (e.target.ownerDocument.activeElement !== e.target) pending.current = null;
              }}
            >
              <Input
                {...p}
                {...props}
                ref={focusPending(pending, k)}
                readOnly={saving}
                value={form[k]}
                onChange={(e) => set(k, e.target.value)}
              />
              {chosen && (
                <Button
                  aria-describedby={p.id}
                  {...blockable(saving, {
                    onClick: () => {
                      pending.current = `change_${k}`;
                      onForm(cancelChange(form, k));
                    },
                  })}
                >
                  {t('common.cancel')}
                </Button>
              )}
            </div>
          )}
        </Field>
      );
    return (
      <div className="field">
        <span id={`cloud-${k}`} className="cloud-label">
          {t(label)}
        </span>
        <div className="row">
          {t('cloud.saved')}
          <Button
            ref={focusPending(pending, `change_${k}`)}
            aria-describedby={`cloud-${k}`}
            {...blockable(saving, {
              onClick: () => {
                pending.current = k;
                set(`change_${k}`, true);
              },
            })}
          >
            {t('cloud.change')}
          </Button>
        </div>
      </div>
    );
  };
  return (
    <section className="card cloud-connection" aria-labelledby="cloud-connection-title">
      <h3 id="cloud-connection-title">{t('cloud.connection')}</h3>
      {text('endpoint', 'cloud.endpoint')}
      <div className="cloud-pair">
        {text('region', 'cloud.region')}
        {text('bucket', 'cloud.bucket')}
      </div>
      <div className="cloud-pair">
        {key('access_key', 'cloud.accessKey')}
        {key('secret_key', 'cloud.secretKey', { type: 'password', autoComplete: 'new-password' })}
      </div>
      <small className="muted">{t('cloud.keysStored')}</small>
      <Alert variant="warn">{t('cloud.noEncryption')}</Alert>
      <div role="status" aria-live="polite">
        {msg && <Alert variant={msg.kind}>{errText(msg.body)}</Alert>}
      </div>
      <div className="row end">
        <Button {...blockable(!ready, { onClick: onTest })}>{busy === 'test' ? t('device.testing') : t('cloud.test')}</Button>
        <Button variant="primary" {...blockable(!ready || !isDirty(form, saved), { onClick: onSave })}>
          {busy === 'save' ? t('save.saving') : t('common.save')}
        </Button>
      </div>
    </section>
  );
}

// Tarjeta «Conexión». `busy` lo lleva la pestaña: con una petición en curso tampoco se puede activar o desactivar.
export default function CloudConnection({ saved, onSaved, busy, onBusy }) {
  const [form, setForm] = useState(() => formOf(saved));
  const [seen, setSeen] = useState(saved);
  const [msg, setMsg] = useState(null); // {kind, body, sent?}: el éxito solo vale mientras el formulario sea el probado

  // Un estado nuevo (la carga de fondo) sustituye lo que no se ha tocado.
  if (seen !== saved) {
    setSeen(saved);
    setForm(rebase(form, seen, saved));
    // El éxito de antes ya no vale cuando la subida pasa a fallar; uno probado estando ya en error, sí.
    if (msg?.kind === 'ok' && saved.status?.state === 'error' && seen.status?.state !== 'error') setMsg(null);
  }

  const deps = { form, saved, onBusy, setMsg };
  const test = () => testConnection(deps);
  const save = () =>
    saveConnection({
      ...deps,
      setForm,
      onSaved: (next) => {
        setSeen(next);
        onSaved(next);
      },
    });

  return (
    <ConnectionForm
      saved={saved}
      form={form}
      onForm={setForm}
      busy={busy}
      msg={msg?.sent && msg.sent !== form ? null : msg}
      onTest={test}
      onSave={save}
    />
  );
}
