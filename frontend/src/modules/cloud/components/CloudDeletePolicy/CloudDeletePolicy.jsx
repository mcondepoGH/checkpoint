import React, { useState } from 'react';
import './_cloud-delete-policy.scss';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Select from '#src/shared/ui/Select/Select.jsx';
import { blockable } from '#src/modules/cloud/lib/blockable.js';
import { savePolicy } from '#src/modules/cloud/lib/policy.js';

// Formulario (presentacional). `saved`: lo guardado; `value`: lo elegido; `busy`: petición en curso de la pestaña.
export function DeletePolicyForm({ saved, value, onChange, onSave, busy, error }) {
  const { t } = useI18n();
  const saving = busy === 'policy';
  return (
    <section className="card cloud-delete-policy" aria-labelledby="cloud-delete-title">
      <h3 id="cloud-delete-title">{t('cloud.deleteTitle')}</h3>
      <Select
        aria-labelledby="cloud-delete-title"
        aria-describedby="cloud-delete-note"
        value={value}
        {...blockable(!!busy, { onChange: (e) => onChange(e.target.value) })}
        options={[
          { value: 'delete', label: t('cloud.deleteToo') },
          { value: 'keep', label: t('cloud.deleteKeep') },
        ]}
      />
      <small id="cloud-delete-note" className="muted">
        {t('cloud.deleteTrash')}
      </small>
      <div role="status" aria-live="polite">
        {saving && <span className="sr-only">{t('save.saving')}</span>}
        {error && <Alert variant="error">{errText(error)}</Alert>}
      </div>
      <div className="row end">
        <Button variant="primary" {...blockable(!!busy || value === saved, { onClick: onSave })}>
          {saving ? t('save.saving') : t('common.save')}
        </Button>
      </div>
    </section>
  );
}

// Tarjeta «Al borrar una copia del hub».
export default function CloudDeletePolicy({ saved, onSaved, busy, onBusy, error, onError, onFail }) {
  const [choice, setChoice] = useState(null); // sin elegir nada, manda lo guardado
  return (
    <DeletePolicyForm
      saved={saved}
      value={choice ?? saved}
      busy={busy}
      error={error}
      onChange={(v) => {
        onError(null);
        setChoice(v);
      }}
      onSave={() => savePolicy({ choice, onBusy, onSaved, setMsg: (m) => onError(m?.body ?? null), setChoice, reload: onFail })}
    />
  );
}
