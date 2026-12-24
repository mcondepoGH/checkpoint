import React, { useEffect, useState, useSyncExternalStore } from 'react';
import './_cloud-recovery.scss';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Modal from '#src/shared/ui/Modal/Modal.jsx';
import Select from '#src/shared/ui/Select/Select.jsx';
import { fmtDateTime, fmtSize } from '#src/shared/lib/format.js';
import { blockable } from '#src/modules/cloud/lib/blockable.js';
import { createRecoveryFlow, requestOf, totalOf } from '#src/modules/cloud/lib/recovery.js';

const DAMAGED = 'err.cloud.recover_damaged';

// Tarjeta (presentacional). `preparing`: se está lanzando una recuperación; `searching`: se pide el primer plan;
// `nothing`: el último plan no tenía nada; `blocked`: no se puede pedir el plan ahora.
export function RecoveryCard({ recovery, preparing, searching, blocked, nothing, error, onStart }) {
  const { t } = useI18n();
  // Mientras se busca o se lanza, el resultado anterior no se enseña.
  const { state, done, total, damaged, error: failure } = preparing || searching ? {} : (recovery ?? {});
  const ended = state === 'done' || state === 'error';
  return (
    <section className="card cloud-recovery" aria-labelledby="cloud-recovery-title">
      <h3 id="cloud-recovery-title">{t('cloud.recoverTitle')}</h3>
      <p className="muted">{t('cloud.recoverIntro')}</p>
      <div role="status" aria-live="polite">
        {preparing && <p>{t('cloud.recoverPreparing')}</p>}
        {searching && <p>{t('cloud.recoverSearching')}</p>}
        {state === 'running' && <p>{t('cloud.recovering', { done, count: total })}</p>}
        {ended && done > 0 && <p>{t('cloud.recoverDone', { count: done })}</p>}
        {(nothing || (state === 'done' && !done && !damaged)) && <p>{t('cloud.recoverNothing')}</p>}
      </div>
      {ended && failure && failure.code !== DAMAGED && (
        <Alert variant="error" role="alert">
          {errText(failure)}
        </Alert>
      )}
      {ended && damaged > 0 && (
        <Alert variant="warn" role="alert">
          {errText({ code: DAMAGED })}
        </Alert>
      )}
      {error && (
        <Alert variant="error" role="alert">
          {errText(error)}
        </Alert>
      )}
      <div className="row end">
        <Button {...blockable(blocked || recovery?.state === 'running', { onClick: onStart })}>{t('cloud.recoverTitle')}</Button>
      </div>
    </section>
  );
}

// Sin segundos: con ellos la opción no cabe en el desplegable de un móvil.
const HUB_DATE = { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' };

// Ventana (presentacional): qué se va a descargar, de qué hub y con qué juego va lo que no encaja solo.
export function RecoveryWindow({ plan, games, choice, pending, error, blocked, onDelete, onHub, onPick, onClose, onRecover }) {
  const { t, locale } = useI18n();
  const total = totalOf(plan, choice);
  const hubLabel = (h) =>
    h.current
      ? t('cloud.recoverThisHub')
      : t('cloud.recoverOtherHub', { id: h.id.slice(0, 8), date: fmtDateTime(h.last_upload, locale, HUB_DATE) });
  const loading = pending !== null;
  return (
    <Modal title={t('cloud.recoverTitle')} onClose={onClose}>
      <div className="cloud-recovery-window">
        {plan.hubs.length > 1 && (
          <label className="cloud-recovery-hub">
            {t('cloud.recoverHub')}
            <Select
              value={pending || plan.hub}
              aria-busy={loading || undefined}
              {...blockable(blocked, { onChange: (e) => onHub(e.target.value) })}
              options={plan.hubs.map((h) => ({ value: h.id, label: hubLabel(h) }))}
            />
          </label>
        )}
        <div role="status" aria-live="polite">
          <p>
            {loading
              ? t('cloud.recoverSearching')
              : total.count || plan.unmatched.length
                ? t('cloud.recoverSummary', { count: total.count, size: fmtSize(total.size, locale) })
                : t('cloud.recoverNothing')}
          </p>
        </div>
        {!loading && total.count > 0 && (
          <p className="muted">{t(onDelete === 'keep' ? 'cloud.recoverLimit' : 'cloud.recoverLimitCloud')}</p>
        )}
        {!loading && plan.unmatched.length > 0 && (
          <>
            <p>{t('cloud.recoverUnmatched', { count: plan.unmatched.length })}</p>
            {plan.unmatched.map((row) => (
              <label key={row.id}>
                <span>{t('cloud.recoverGame', { game: row.name, count: row.count })}</span>
                <Select
                  value={choice[row.id] ?? ''}
                  placeholder={t('cloud.recoverSkip')}
                  {...blockable(blocked, { onChange: (e) => onPick(row.id, e.target.value) })}
                  options={games}
                />
              </label>
            ))}
          </>
        )}
        {error && (
          <Alert variant="error" role="alert">
            {errText(error)}
          </Alert>
        )}
      </div>
      <div className="row end">
        <Button onClick={onClose}>{t('common.cancel')}</Button>
        <Button variant="primary" {...blockable(loading || blocked || !total.count, { onClick: onRecover })}>
          {t('cloud.recoverAction')}
        </Button>
      </div>
    </Modal>
  );
}

// «Recuperar de la nube». `error`: fallo al lanzar; `busy`: petición en curso de la pestaña.
export default function CloudRecovery({ state, busy, error, active, store, flow: given }) {
  const [flow] = useState(() => given ?? createRecoveryFlow());
  const s = useSyncExternalStore(flow.subscribe, flow.get, flow.get);
  // Al dejar la pestaña, lo pedido ya no vale y la ventana se cierra.
  useEffect(() => {
    if (!active) flow.close();
  }, [flow, active]);
  // Otra acción de la pestaña deja atrás los avisos; la ventana y lo elegido siguen.
  useEffect(() => {
    if (busy) flow.dismiss();
  }, [flow, busy]);
  const running = state.recovery?.state === 'running';
  return (
    <>
      <RecoveryCard
        recovery={state.recovery}
        preparing={busy === 'recover'}
        searching={s.pending !== null && !s.open}
        blocked={!!busy || s.pending !== null}
        nothing={s.nothing}
        error={s.open ? undefined : (s.error ?? error)}
        onStart={flow.start}
      />
      {s.open && (
        <RecoveryWindow
          {...s}
          blocked={!!busy || running}
          onDelete={state.on_delete}
          onHub={flow.pickHub}
          onPick={flow.pick}
          onClose={flow.close}
          onRecover={() => {
            const body = requestOf(s.plan, s.choice);
            flow.close();
            store.recover(body);
          }}
        />
      )}
    </>
  );
}
