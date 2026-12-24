import React from 'react';
import './_cloud-status.scss';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Badge from '#src/shared/ui/Badge/Badge.jsx';
import Switch from '#src/shared/ui/Switch/Switch.jsx';
import { statusOf } from '#src/modules/cloud/lib/cloud.js';

// Tarjeta de estado: descripción, interruptor (solo con conexión guardada) y qué pasa al apagarla.
export default function CloudStatus({ state, busy, error, onToggle }) {
  const { t } = useI18n();
  const status = statusOf(state);
  return (
    <section className="card cloud-status" aria-labelledby="cloud-status-title">
      <div className="row">
        <h3 id="cloud-status-title">{t('cloud.title')}</h3>
        <Badge status={status === 'on' ? 'ok' : undefined}>{t(`cloud.${status}`)}</Badge>
      </div>
      <p className="muted">{t('cloud.intro')}</p>
      <Switch
        label={t(state.enabled ? 'cloud.on' : 'cloud.off')}
        checked={state.enabled}
        disabled={busy || !state.configured}
        onChange={(e) => onToggle(e.target.checked)}
      />
      <p className="muted">{t('cloud.offNote')}</p>
      <div role="status" aria-live="polite">
        {error && <Alert variant="error">{errText(error)}</Alert>}
      </div>
    </section>
  );
}
