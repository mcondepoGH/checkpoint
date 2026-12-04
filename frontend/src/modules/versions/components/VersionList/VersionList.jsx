import React from 'react';
import Icon from '#src/shared/ui/Icon/Icon.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Pill from '#src/shared/ui/Pill/Pill.jsx';
import { useI18n } from '#src/shared/hooks/useI18n.js';

// Tarjetas de Versiones (cada versión guardada lleva arriba a la derecha una X roja que pide moverla a la papelera). «Actual» (`current`, estado del hub que da /limit) va siempre primero, con insignia de texto
// (icono + «Actual», no solo color) y sin Restaurar: ya es lo que hay en el hub. Después, las versiones guardadas.
// `current` null/ausente (hub vacío o hub antiguo): no hay tarjeta «Actual».
export default function VersionList({ current, list, onRestore, onDelete }) {
  const { t } = useI18n();
  return (
    <div className="grid">
      {current && (
        <div className="card version-current" key="current">
          <h3>
            {t('versions.current.title')}{' '}
            <Pill tone="info" title={t('versions.current.help')}>
              <Icon name="history" />
              {t('versions.current.label')}
            </Pill>
          </h3>
          <div className="row between version-src">
            <span className="version-info">
              <b>{t('versions.current.hub')}</b> · {t('files', { count: current.files })} · {current.mtime}
            </span>
          </div>
        </div>
      )}
      {list.map((v) => (
        <div className="card" key={v.version}>
          <div className="row between version-head">
            <h3>{v.version}</h3>
            <Button
              variant="danger"
              iconOnly
              title={t('versions.deleteAria', { version: v.version })}
              aria-label={t('versions.deleteAria', { version: v.version })}
              data-version-delete
              onClick={() => onDelete(v)}
            >
              <Icon name="x" strokeWidth={3} />
            </Button>
          </div>
          {v.sources.map((s) => {
            // Origen que ya no es un dispositivo de la config (borrado o con el nombre antiguo): se muestra su id y se
            // puede restaurar igual (siempre al hub).
            const label = s.unknown ? t('versions.unknown', { id: s.source }) : s.name || s.source;
            return (
              <div className="row between version-src" key={s.source}>
                <span className="version-info">
                  <b>{label}</b> · {t('files', { count: s.files })} · {s.mtime}
                </span>
                <Button onClick={() => onRestore(v.version, s.source, label)}>{t('versions.restore')}</Button>
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}
