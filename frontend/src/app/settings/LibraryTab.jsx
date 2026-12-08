import React from 'react';
import Icon from '#src/shared/ui/Icon/Icon.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import { LibraryPanel } from '#src/modules/library/index.js';
import { useI18n } from '#src/shared/hooks/useI18n.js';

// Subpestaña «Biblioteca» de Configuración: dispositivos y juegos (módulo library), con la barra de guardar.
// Es la única que edita el borrador de config.yaml: la barra vive aquí. `bar` agrupa el estado y las acciones de la barra.
export default function Library({
  draft,
  setDraft,
  patch,
  local,
  devErrs,
  gameErrs,
  runtime,
  platform,
  tests,
  onTest,
  onDelDevice,
  onTrashMark,
  listVersions,
  bar,
  active = true,
  onReload = () => {},
}) {
  const { t } = useI18n();
  return (
    <>
      <LibraryPanel
        draft={draft}
        setDraft={setDraft}
        patch={patch}
        local={local}
        devErrs={devErrs}
        gameErrs={gameErrs}
        runtime={runtime}
        platform={platform}
        tests={tests}
        onTest={onTest}
        onDelDevice={onDelDevice}
        onTrashMark={onTrashMark}
        listVersions={listVersions}
        dirty={bar.dirty}
        active={active}
        onReload={onReload}
      />

      <div className="actionbar" role="group" aria-label={t('settings.bar.aria')}>
        {bar.hasErrors && !bar.validating ? (
          <button
            type="button"
            className="ab-chip error"
            onClick={bar.jumpToError}
            aria-label={t('settings.bar.errorsAria', { count: bar.errorCount || 1 })}
          >
            <Icon name="alert" />
            <b>{bar.errorCount || 1}</b>
            <span className="ab-long">{t('settings.bar.errors')}</span>
          </button>
        ) : (
          <span className={`ab-chip${bar.dirty ? ' dirty' : ''}`} aria-live="polite">
            {bar.validating ? (
              t('settings.bar.validating')
            ) : bar.dirty ? (
              <>
                <span className="ab-long">{t('settings.bar.dirty')}</span>
                <span className="ab-short">{t('settings.bar.dirtyShort')}</span>
              </>
            ) : (
              t('settings.bar.clean')
            )}
          </span>
        )}
        <span className="spacer" />
        <Button
          variant="ghost"
          className="ab-tool"
          title={t('settings.bar.backups')}
          aria-label={t('settings.bar.backups')}
          onClick={bar.onBackups}
        >
          <Icon name="history" />
          <span className="lbl">{t('settings.bar.backups')}</span>
        </Button>
        <Button
          variant="ghost"
          className="ab-tool"
          title={t('settings.bar.yaml')}
          aria-label={t('settings.bar.yaml')}
          onClick={bar.onYaml}
          disabled={bar.hasErrors}
        >
          <Icon name="code" />
          <span className="lbl">{t('settings.bar.yaml')}</span>
        </Button>
        <Button
          className="ab-tool"
          title={t('settings.bar.discardTitle')}
          aria-label={t('settings.bar.discardTitle')}
          disabled={!bar.dirty}
          onClick={bar.onDiscard}
        >
          <Icon name="undo" />
          <span className="lbl">{t('settings.bar.discard')}</span>
        </Button>
        <Button variant="primary" disabled={!bar.canSave} onClick={bar.onSave}>
          {t('settings.bar.save')}
        </Button>
      </div>
    </>
  );
}
