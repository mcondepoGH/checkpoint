import React from 'react';
import SshConnection from '#src/components/keyhelp/SshConnection.jsx';
import { DeckPlugin, LaunchersPanel } from '#src/modules/launchers/index.js';

// Subpestaña «Lanzadores» de Configuración: conexión SSH (clave y pasos), comandos listos para copiar y plugin de la Deck. Solo se monta al abrirla (el contenedor la pinta
// únicamente cuando está activa), así que sus peticiones (API key, estado) no se hacen antes.
export default function Launchers(props) {
  return (
    <>
      <SshConnection />
      <LaunchersPanel {...props} />
      <DeckPlugin />
    </>
  );
}
