import React, { useEffect, useState, useSyncExternalStore } from 'react';
import {
  CloudConnection,
  CloudDeletePolicy,
  CloudRecovery,
  CloudStatus,
  createCloudStore,
  pollMs,
  showsConnection,
  watchCloud,
} from '#src/modules/cloud/index.js';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Loading from '#src/shared/ui/Loading/Loading.jsx';

// Subpestaña «Copias en la nube». Se monta al abrirla y sigue montada (no se pierde lo escrito); se guarda por su cuenta.
export default function Cloud({ active, store: given }) {
  const { t } = useI18n(); // los errores se traducen al pintar
  const [store] = useState(() => given ?? createCloudStore());
  const { state, loadError, actionError, policyError, recoverError, busy, settingUp, retrying } = useSyncExternalStore(
    store.subscribe,
    store.get,
    store.get,
  );

  const ms = pollMs(state, retrying);
  useEffect(() => watchCloud(store, active, ms), [store, active, ms]);

  const failed = loadError && (
    <Alert variant="error" role="alert">
      {errText(loadError)}
      <div className="row">
        <Button onClick={() => store.load()}>{t('cloud.retry')}</Button>
      </div>
    </Alert>
  );
  if (!state) return failed || <Loading />;
  return (
    <>
      {failed}
      <CloudStatus state={state} busy={!!busy} retrying={retrying} error={actionError} onToggle={store.toggle} onRetry={store.retry} />
      {showsConnection(state, settingUp) && (
        <>
          <CloudConnection saved={state} onSaved={store.saved} busy={busy} onBusy={store.setBusy} />
          {state.configured && (
            <CloudDeletePolicy
              saved={state.on_delete}
              onSaved={store.saved}
              busy={busy}
              onBusy={store.setBusy}
              error={policyError}
              onError={store.setPolicyError}
              onFail={() => store.load(true)}
            />
          )}
        </>
      )}
      {state.configured && <CloudRecovery state={state} busy={busy} error={recoverError} active={active} store={store} />}
    </>
  );
}
