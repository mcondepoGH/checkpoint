import React from 'react';
import { SshConnection } from '#src/modules/sshkey/index.js';
import { DeckPlugin, LaunchersPanel } from '#src/modules/launchers/index.js';

// Subpestaña «Lanzadores» de Configuración: conexión SSH (clave y pasos), comandos listos para copiar y plugin de la Deck. Se monta al abrirla por primera vez y sigue montada,
// así que sus peticiones (API key, estado) no se hacen antes.
export default function Launchers(props) {
  return (
    <>
      <SshConnection />
      <LaunchersPanel {...props} />
      <DeckPlugin />
    </>
  );
}
