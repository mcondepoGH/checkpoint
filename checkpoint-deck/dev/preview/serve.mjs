// Banco de pruebas visual del panel de la Deck (solo desarrollo; no va en el ZIP ni en la imagen Docker).
// Uso: node checkpoint-deck/dev/preview/serve.mjs   (PORT cambia el puerto, 5180 por defecto)
// Página: http://localhost:5180/?estado=sin-vincular|vinculado|sincronizando|error|conflicto
import { createRequire } from 'node:module';
import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const deck = join(here, '../..');
const modules = join(deck, '../frontend/node_modules');

/** Opciones de esbuild: @decky/* -> imitaciones; react y react-icons, de node_modules. */
export function bundleOptions(esbuild) {
  return {
    entryPoints: [join(here, 'main.tsx')],
    bundle: true,
    format: 'iife',
    jsx: 'automatic',
    define: { 'process.env.NODE_ENV': '"development"' },
    // react y react-dom fijados: react-icons (enlace de pnpm) resuelve su propio react 19 y, junto al react 18 del hub, rompe al pintar
    alias: { '@decky/ui': join(here, 'fakes/decky-ui.tsx'), '@decky/api': join(here, 'fakes/decky-api.ts'), react: join(modules, 'react'), 'react-dom': join(modules, 'react-dom') },
    nodePaths: [modules, join(deck, 'node_modules')],
    sourcemap: 'inline',
    write: false,
    outfile: 'main.js',
  };
}

async function main() {
  const esbuild = createRequire(import.meta.url)(join(modules, 'esbuild'));
  const build = async () => {
    const r = await esbuild.build(bundleOptions(esbuild));
    return r.outputFiles[0].text;
  };
  await build(); // falla pronto (imports sin resolver) en vez de en la primera petición
  const port = Number(process.env.PORT) || 5180;
  createServer(async (req, res) => {
    const path = new URL(req.url, 'http://x').pathname;
    try {
      if (path === '/main.js') {
        res.writeHead(200, { 'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'no-store' }).end(await build()); // recompila en cada petición: recargar la página recoge los cambios
      } else if (path === '/') {
        res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }).end(readFileSync(join(here, 'index.html')));
      } else if (path === '/favicon.ico') res.writeHead(204).end();
      else res.writeHead(404).end('no encontrado');
    } catch (e) {
      res.writeHead(500, { 'content-type': 'text/plain; charset=utf-8' }).end(String(e?.message ?? e));
    }
  }).listen(port, '127.0.0.1', () => console.log(`Banco del panel: http://localhost:${port}/?estado=vinculado`));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main();
