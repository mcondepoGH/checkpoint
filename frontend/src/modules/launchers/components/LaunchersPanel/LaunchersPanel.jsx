import React from 'react';
import Icon from '#src/shared/ui/Icon/Icon.jsx';
import './_launchers-panel.scss';
import LauncherBlock from '#src/modules/launchers/components/LauncherBlock/LauncherBlock.jsx';
import { useI18n } from '#src/shared/hooks/useI18n.js';

// Tarjeta «Lanzadores»: comandos listos para copiar por juego y plataforma. Solo se monta con la subpestaña abierta, así que sus
// peticiones (API key, estado) no se hacen antes.
export default function LaunchersPanel(props) {
  const { t } = useI18n();
  return (
    <section className="card launchers-panel" aria-labelledby="launchers-title">
      <h3 id="launchers-title" className="launcher-title">
        <Icon name="code" />
        {t('launcher.title')}
      </h3>
      <LauncherBlock {...props} active />
    </section>
  );
}
