import React, { useState } from 'react';
import './_cloud-connection.scss';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import { ui } from '#src/shared/lib/errors.js';
import { cachedAction } from '#src/shared/lib/viewCache.js';
import { putConnection, testCloud } from '#src/shared/api/cloud.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Field from '#src/shared/ui/Field/Field.jsx';
import Input from '#src/shared/ui/Input/Input.jsx';
import { afterSave, asksKeys, bodyOf, formOf, isComplete, isDirty, rebase } from '#src/modules/cloud/lib/cloud.js';

// Formulario (presentacional). `busy`: '' | 'test' | 'save' | 'toggle'. `msg`: {kind:'ok'|'error', body}.
export function ConnectionForm({ saved, form, onForm, busy, msg, onTest, onSave }) {
  const { t } = useI18n();
  const asks = asksKeys(form, saved);
  const ready = !busy && isComplete(form, saved);
  const set = (k, v) => onForm({ ...form, [k]: v });
  const text = (k, label) => (
    <Field label={t(label)}>{(p) => <Input {...p} value={form[k]} onChange={(e) => set(k, e.target.value)} />}</Field>
  );
  const key = (k, label, props) =>
    asks || form[`change_${k}`] ? (
      <Field label={t(label)}>{(p) => <Input {...p} {...props} value={form[k]} onChange={(e) => set(k, e.target.value)} />}</Field>
    ) : (
      <div className="field">
        <span id={`cloud-${k}`} className="cloud-label">
          {t(label)}
        </span>
        <div className="row">
          {t('cloud.saved')}
          <Button aria-describedby={`cloud-${k}`} onClick={() => set(`change_${k}`, true)}>
            {t('cloud.change')}
          </Button>
        </div>
      </div>
    );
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
        <Button disabled={!ready} onClick={onTest}>
          {busy === 'test' ? t('device.testing') : t('cloud.test')}
        </Button>
        <Button variant="primary" disabled={!ready || !isDirty(form, saved)} onClick={onSave}>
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
  }

  const run = async (kind, fn) => {
    onBusy(kind);
    setMsg(null);
    try {
      await fn();
    } catch (e) {
      setMsg({ kind: 'error', body: e });
    } finally {
      onBusy('');
    }
  };
  const worked = (sent) => setMsg({ kind: 'ok', body: ui('cloud.ok'), sent });

  const test = () =>
    run('test', async () => {
      const sent = form;
      await testCloud(bodyOf(sent, saved));
      worked(sent);
    });

  const save = () =>
    run('save', async () => {
      const sent = form;
      const next = await cachedAction('cloud', () => putConnection(bodyOf(sent, saved)));
      setForm((cur) => afterSave(cur, sent, next));
      setSeen(next);
      onSaved(next);
      worked(); // guardado: el aviso vale aunque se siga escribiendo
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
