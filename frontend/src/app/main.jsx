import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import '#src/app/styles/main.scss';
import { registerServiceWorker } from '#src/app/lib/pwa.js';
import ErrorBoundary from '#src/shared/ui/ErrorBoundary/ErrorBoundary.jsx';
import CrashToasts from '#src/shared/ui/CrashToasts/CrashToasts.jsx';

registerServiceWorker();

// Último recurso: cubre la cabecera y todo lo que no esté dentro de una zona envuelta. El manejador global de
// fallos va en su propio límite silencioso: si fallara, no tira la aplicación.
createRoot(document.getElementById('root')).render(
  <ErrorBoundary standalone>
    <App />
    <ErrorBoundary silent>
      <CrashToasts />
    </ErrorBoundary>
  </ErrorBoundary>,
);
