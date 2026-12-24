// Presupuesto de tamaño del bundle: suma los bytes de dist/<carpeta> y falla si pasa del umbral.
// El umbral de la app se midió en v2.10.0-rc.1 + ~10 %; el de docs-assets, en v1.10.0 + ~10 %. Si crece a propósito, súbelos aquí en el mismo cambio.
// swagger-ui-dist (docs-assets) pesa mucho más que la app: se mide aparte para que no tape el crecimiento de la app.
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

export const BUDGETS = [
  { dir: 'assets', label: 'app (JS + CSS propios y React)', max: 472_000 }, // medido con las cargas sin vacíos falsos: 467 191 B (+4-5 KB de margen)
  { dir: 'docs-assets', label: 'swagger-ui-dist (docs de la API)', max: 2_080_000 }, // medido: 1 888 467 B
];

// Suma recursiva del tamaño en bytes de los ficheros de una carpeta.
export function dirSize(dir) {
  let total = 0;
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    total += entry.isDirectory() ? dirSize(p) : statSync(p).size;
  }
  return total;
}

// Carga inicial: lo que index.html pide directamente (script src, link stylesheet/modulepreload href).
// Los chunks que se cargan después (import() dinámico) no cuentan.
export const INITIAL_BUDGET = { label: 'carga inicial (lo que referencia index.html)', max: 392_000 }; // medido en v2.14.3-rc.2: 356 508 B (+~10 %)

// Rutas (relativas a dist) de los ficheros que index.html referencia directamente; ignora URLs externas.
export function initialFiles(distDir) {
  const indexPath = path.join(distDir, 'index.html');
  if (!existsSync(indexPath)) throw new Error(`No existe ${indexPath}: ejecuta antes "npm run build".`);
  const html = readFileSync(indexPath, 'utf8');
  const refs = [];
  for (const [tag] of html.matchAll(/<(?:script|link)\b[^>]*>/gi)) {
    const isLink = /^<link/i.test(tag);
    if (isLink && !/\brel=["']?(stylesheet|modulepreload)\b/i.test(tag)) continue;
    const ref = tag.match(new RegExp(`\\b${isLink ? 'href' : 'src'}=["']([^"']+)["']`, 'i'))?.[1];
    if (!ref || /^([a-z][a-z0-9+.-]*:|\/\/)/i.test(ref)) continue;
    refs.push(ref.split(/[?#]/)[0].replace(/^\//, ''));
  }
  return [...new Set(refs)];
}

// Suma en bytes de la carga inicial; falla si un fichero referenciado no existe en dist.
export function initialSize(distDir) {
  return initialFiles(distDir).reduce((total, rel) => {
    const p = path.join(distDir, rel);
    if (!existsSync(p)) throw new Error(`index.html referencia ${rel} pero no existe en dist.`);
    return total + statSync(p).size;
  }, 0);
}

function main() {
  const dist = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'dist');
  let ok = true;
  for (const b of BUDGETS) {
    let size;
    try {
      size = dirSize(path.join(dist, b.dir));
    } catch {
      console.error(`No existe dist/${b.dir}: ejecuta antes "npm run build".`);
      process.exit(1);
    }
    const pass = size <= b.max;
    ok &&= pass;
    console.log(`${pass ? 'OK ' : 'FALLA'} dist/${b.dir}: ${size} B de ${b.max} B (${((100 * size) / b.max).toFixed(1)} %) - ${b.label}`);
  }
  let initial;
  try {
    initial = initialSize(dist);
  } catch (e) {
    console.error(e.message);
    process.exit(1);
  }
  const pass = initial <= INITIAL_BUDGET.max;
  ok &&= pass;
  console.log(
    `${pass ? 'OK ' : 'FALLA'} dist/index.html: ${initial} B de ${INITIAL_BUDGET.max} B (${((100 * initial) / INITIAL_BUDGET.max).toFixed(1)} %) - ${INITIAL_BUDGET.label}`,
  );
  if (!ok) {
    console.error('El bundle supera el presupuesto de tamaño.');
    process.exit(1);
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
