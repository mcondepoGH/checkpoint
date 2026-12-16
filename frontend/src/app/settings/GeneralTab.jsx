import React from 'react';
import { VersionsLimit } from '#src/modules/versions/index.js';
import { WatchTimings } from '#src/modules/sync/index.js';
import { AutoSync } from '#src/modules/autosync/index.js';
import { UpdateCheck, Autostart } from '#src/modules/updates/index.js';
import { Orphans } from '#src/modules/library/index.js';
import { useI18n } from '#src/shared/hooks/useI18n.js';
import { updatesApplicable } from '#src/shared/lib/updates.js';

// Subpestaña «General» de Configuración: versiones guardadas (con su propio Guardar), sincronización automática (con su registro de ejecuciones), actualizaciones y
// arranque al iniciar sesión (solo Windows), datos sin dispositivo ni juego (solo se pinta si los hay).
// Con el hub sin login (`noLogin`) muestra su aviso en una tarjeta (antes era un banner global).
// `active`: esta subpestaña está a la vista (la papelera se recarga al mostrarse).
// No usa el borrador de configuración: sus ajustes se guardan por su cuenta (las versiones guardadas, sobre la config ya guardada).
export default function General({ loaded, onVersionsSaved, onReload, updates, onUpdates, noLogin = false, active = true }) {
  const { t } = useI18n();
  return (
    <>
      <VersionsLimit loaded={loaded} onApplied={onVersionsSaved} onReload={onReload} />
      <AutoSync />
      <WatchTimings loaded={loaded} onApplied={onVersionsSaved} onReload={onReload} />
      <Autostart />
      {noLogin && (
        <section className="card" aria-label={t('app.noLogin')}>
          <p role="note">{t('app.noLogin')}</p>
        </section>
      )}
      {updatesApplicable(updates) && <UpdateCheck info={updates} onInfo={onUpdates} />}
      <Orphans active={active} />
    </>
  );
}
