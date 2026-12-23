import React from 'react';
import Icon from '#src/shared/ui/Icon/Icon.jsx';
import './_launchers-panel.scss';
import LauncherBlock from '#src/modules/launchers/components/LauncherBlock/LauncherBlock.jsx';
import { useI18n } from '#src/shared/hooks/useI18n.js';

// Tarjeta «Lanzadores»: comandos listos para copiar por juego y plataforma. Solo se monta al abrir la subpestaña, así que sus
// peticiones (API key, estado) no se hacen antes. `active`: a la vista (al volver se pide la key otra vez).
export default function LaunchersPanel({ active = true, ...props }) {
  const { t } = useI18n();
  return (
    <section className="card launchers-panel" aria-labelledby="launchers-title">
      <h3 id="launchers-title" className="launcher-title">
        <Icon name="code" />
        {t('launcher.title')}
      </h3>
      <LauncherBlock {...props} active={active} />
    </section>
  );
}
