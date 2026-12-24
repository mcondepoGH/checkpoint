import React, { useEffect, useRef } from 'react';
import './_cloud-status.scss';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Badge from '#src/shared/ui/Badge/Badge.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Switch from '#src/shared/ui/Switch/Switch.jsx';
import { fmtDateTime, fmtSize } from '#src/shared/lib/format.js';
import { blockable } from '#src/modules/cloud/lib/blockable.js';
import { rescueFocus } from '#src/modules/cloud/lib/connection.js';
import { statusOf } from '#src/modules/cloud/lib/cloud.js';

const BADGE = { idle: 'ok', uploading: 'running', error: 'error' };

// Tarjeta de estado: descripción, interruptor (solo con conexión guardada), qué hay en la nube y cómo va la subida.
export default function CloudStatus({ state, busy, retrying, error, onToggle, onRetry }) {
  const { t, locale } = useI18n();
  const on = statusOf(state) === 'on';
  const { state: phase, count, size, last_upload, done, total, pending, error: failure } = state.status;
  const failing = on && phase === 'error';
  const card = useRef(null);
  const retryFocused = useRef(false);
  useEffect(() => {
    if (!failing) rescueFocus(retryFocused, card.current, document);
  }, [failing]);
  return (
    <section ref={card} tabIndex={-1} className="card cloud-status" aria-labelledby="cloud-status-title">
      <div className="row">
        <h3 id="cloud-status-title">{t('cloud.title')}</h3>
        <div role="status">
          <Badge status={on ? BADGE[phase] : undefined}>{t(`cloud.${on ? phase : statusOf(state)}`)}</Badge>
        </div>
      </div>
      <p className="muted">{t('cloud.intro')}</p>
      <Switch
        label={t(state.enabled ? 'cloud.on' : 'cloud.off')}
        checked={state.enabled}
        disabled={!state.configured}
        {...blockable(busy, { onChange: (e) => onToggle(e.target.checked) })}
      />
      {(count > 0 || last_upload) && (
        <p>{t('cloud.summary', { count, size: fmtSize(size, locale), date: fmtDateTime(last_upload, locale) })}</p>
      )}
      {on && phase === 'uploading' && total > 0 && <p>{t('cloud.progress', { done, count: total })}</p>}
      {failing && (
        <>
          {pending > 0 && <p>{t('cloud.pending', { count: pending })}</p>}
          {failure && <p>{t('cloud.reason', { reason: errText(failure) })}</p>}
          <div className="row">
            <Button
              {...blockable(busy || retrying, { onClick: onRetry })}
              onFocus={() => (retryFocused.current = true)}
              // Al perder el foco solo la ventana, el botón sigue siendo activeElement y el rescate vale.
              onBlur={(e) => (retryFocused.current = e.target.ownerDocument.activeElement === e.target)}
            >
              {t(retrying ? 'cloud.retrying' : 'cloud.retry')}
            </Button>
          </div>
        </>
      )}
      <p className="muted">{t('cloud.offNote')}</p>
      <div role="status" aria-live="polite">
        {error && <Alert variant="error">{errText(error)}</Alert>}
      </div>
    </section>
  );
}
