import React from 'react';
import Icon from '#src/shared/ui/Icon/Icon.jsx';
import SshConnection from '#src/components/keyhelp/SshConnection.jsx';
import DeckPlugin from '#src/components/config/DeckPlugin.jsx';
import LauncherBlock from '#src/components/launchers/LauncherBlock.jsx';
import { useI18n } from '#src/shared/hooks/useI18n.js';

// Subpestaña «Lanzadores» de Configuración: conexión SSH (clave y pasos), comandos listos para copiar y plugin de la Deck. Solo se monta al abrirla (el contenedor la pinta
// únicamente cuando está activa), así que sus peticiones (API key, estado) no se hacen antes.
export default function Launchers(props) {
  const { t } = useI18n();
  return (
    <>
      <SshConnection />
      <section className="card launchers-panel" aria-labelledby="launchers-title">
        <h3 id="launchers-title" className="launcher-title">
          <Icon name="code" />
          {t('launcher.title')}
        </h3>
        <LauncherBlock {...props} active />
      </section>
      <DeckPlugin />
    </>
  );
}
