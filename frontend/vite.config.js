import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Swagger UI empaquetada (documentación de la API en /api/docs): se copia de `swagger-ui-dist` (versión fijada en
// package.json) a `dist/docs-assets/`, que el Dockerfile deja en `static/`. El backend la sirve en
// `/api/docs-assets/<fichero>` (solo con sesión): no se usa ningún CDN y funciona sin internet.
export const SWAGGER_FILES = ['swagger-ui-bundle.js', 'swagger-ui.css', 'favicon-32x32.png'];
// Licencia Apache-2.0: va junto al código redistribuido (no se sirve por HTTP, solo queda en la imagen).
export const SWAGGER_LEGAL = ['LICENSE', 'NOTICE', 'swagger-ui-bundle.js.LICENSE.txt'];
const swaggerAssets = () => ({
  name: 'swagger-ui-assets',
  generateBundle() {
    const dir = path.dirname(createRequire(import.meta.url).resolve('swagger-ui-dist/package.json'));
    for (const f of [...SWAGGER_FILES, ...SWAGGER_LEGAL])
      this.emitFile({ type: 'asset', fileName: `docs-assets/${f}`, source: readFileSync(path.join(dir, f)) });
  },
});

// iOS descarga el icono de «Añadir a pantalla de inicio» en un proceso aparte que no confía en la CA interna
// (p. ej. `tls internal` de Caddy) y pone una letra. Se incrusta como data URI en el index.html del build para que
// no haga falta otra descarga. `public/apple-touch-icon.png` se mantiene: iOS también consulta esa ruta en la raíz.
export const inlineAppleTouchIcon = () => ({
  name: 'inline-apple-touch-icon',
  apply: 'build',
  transformIndexHtml(html) {
    const link = '<link rel="apple-touch-icon" href="/apple-touch-icon.png"';
    if (!html.includes(link)) throw new Error('index.html no tiene el <link rel="apple-touch-icon" href="/apple-touch-icon.png">');
    const png = readFileSync(new URL('./public/apple-touch-icon.png', import.meta.url));
    return html.replace(link, `<link rel="apple-touch-icon" href="data:image/png;base64,${png.toString('base64')}"`);
  },
});

export default defineConfig({
  plugins: [react(), swaggerAssets(), inlineAppleTouchIcon()],
  server: { proxy: { '/api': 'http://localhost:8088' } },
});
