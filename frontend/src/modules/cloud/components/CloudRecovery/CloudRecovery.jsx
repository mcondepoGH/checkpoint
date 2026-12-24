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

// Progreso o resultado de la última recuperación, según el servidor. `preparing`: se está lanzando otra.
function Outcome({ recovery, preparing, nothing }) {
  const { t } = useI18n();
  const { state, done, total, damaged, error } = preparing ? {} : recovery;
  const ended = state === 'done' || state === 'error';
  return (
    <>
      <div role="status" aria-live="polite">
        {preparing && <p>{t('cloud.recoverPreparing')}</p>}
        {state === 'running' && <p>{t('cloud.recovering', { done, count: total })}</p>}
        {ended && done > 0 && <p>{t('cloud.recoverDone', { count: done })}</p>}
        {state === 'done' && !done && !damaged && !nothing && <p>{t('cloud.recoverNothing')}</p>}
      </div>
      {ended && error && error.code !== DAMAGED && (
        <Alert variant="error" role="alert">
          {errText(error)}
        </Alert>
      )}
      {ended && damaged > 0 && (
        <Alert variant="warn" role="alert">
          {errText({ code: DAMAGED })}
        </Alert>
      )}
    </>
  );
}

// Tarjeta (presentacional). `blocked`: no se puede pedir el plan ahora. `nothing`: el último plan no tenía nada.
export function RecoveryCard({ recovery, preparing, blocked, nothing, error, onStart }) {
  const { t } = useI18n();
  return (
    <section className="card cloud-recovery" aria-labelledby="cloud-recovery-title">
      <h3 id="cloud-recovery-title">{t('cloud.recoverTitle')}</h3>
      <p className="muted">{t('cloud.recoverIntro')}</p>
      <Outcome recovery={recovery ?? {}} preparing={preparing} nothing={nothing} />
      <div role="status" aria-live="polite">
        {nothing && <p>{t('cloud.recoverNothing')}</p>}
      </div>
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

// Ventana (presentacional): qué se va a descargar, de qué hub y con qué juego va lo que no encaja solo.
export function RecoveryWindow({ plan, games, choice, pending, error, blocked, onHub, onPick, onClose, onRecover }) {
  const { t, locale } = useI18n();
  const total = totalOf(plan, choice);
  const hubLabel = (h) =>
    h.current ? t('cloud.recoverThisHub') : t('cloud.recoverOtherHub', { id: h.id, date: fmtDateTime(h.last_upload, locale) });
  const loading = pending !== null;
  return (
    <Modal title={t('cloud.recoverTitle')} onClose={onClose}>
      <div className="cloud-recovery-window">
        {plan.hubs.length > 1 && (
          <label>
            {t('cloud.recoverHub')}
            <Select
              value={pending || plan.hub}
              aria-busy={loading || undefined}
              {...blockable(loading || blocked, { onChange: (e) => onHub(e.target.value) })}
              options={plan.hubs.map((h) => ({ value: h.id, label: hubLabel(h) }))}
            />
          </label>
        )}
        <div role="status" aria-live="polite">
          <p>
            {total.count || plan.unmatched.length
              ? t('cloud.recoverSummary', { count: total.count, size: fmtSize(total.size, locale) })
              : t('cloud.recoverNothing')}
          </p>
        </div>
        {plan.unmatched.length > 0 && (
          <>
            <p>{t('cloud.recoverUnmatched', { count: plan.unmatched.length })}</p>
            {plan.unmatched.map((row) => (
              <label key={row.id}>
                <span>{t('cloud.recoverGame', { game: row.name, count: row.count })}</span>
                <Select
                  value={choice[row.id] ?? ''}
                  placeholder={t('cloud.recoverSkip')}
                  {...blockable(loading || blocked, { onChange: (e) => onPick(row.id, e.target.value) })}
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
        blocked={!!busy || s.pending !== null}
        nothing={s.nothing}
        error={s.open ? undefined : (s.error ?? error)}
        onStart={flow.start}
      />
      {s.open && (
        <RecoveryWindow
          {...s}
          blocked={!!busy || running}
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
