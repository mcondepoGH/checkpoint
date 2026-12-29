# Desarrollo

Mapa del código y reglas de dependencia: [`structure.md`](structure.md). Aquí: arranque local, pruebas, lint, auditorías, publicación de versiones y guía de UI.

```bash
cd backend && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt -e ../checkpoint-core && pytest
cd ../frontend && npm install && npm run dev     # desarrollo
npm test                                         # pruebas de node (borrador, formato, i18n es/en, tarjeta de dispositivo, avisos de versión y arquitectura)
npm run build                                    # producción
```

## Pruebas

`pytest` a secas ya usa lo seguro por defecto (`addopts` en `backend/pytest.ini` y `checkpoint-deck/pytest.ini`): `-p no:cacheprovider -n 2`. Necesita `pytest-xdist` (en `requirements-dev.txt`; en el plugin, `pip install pytest pytest-xdist`).

```bash
cd backend
python -m pytest -q                                                       # por defecto: todo, -n 2, sin caché
python -m pytest -q -m "not slow" --basetemp=/dev/shm/ck-pytest           # ciclo rápido (más rápido aún)
python -m pytest -q -n 0                                                  # en serie
python -m pytest -n 0 --cov=app --cov-fail-under=90                       # cobertura, como CI
```

- `-m "not slow"` NO es por defecto: omite los pocos tests marcados `slow` (esperas reales de los temporizadores del vigilante, análisis de todo el código) y CI debe correr todos.
- `--basetemp=/dev/shm/ck-pytest` NO es por defecto: `/dev/shm` suele ser de solo 64 MB, de sobra para el backend pero no para compartirlo con el plugin; pásalo a mano solo en el backend.
- `-n 2` usa `pytest-xdist` con dos procesos: no uses `-n auto` en el NAS (4 núcleos sin AVX2, comparte CPU con el resto del stack). Cada test escribe solo en su `tmp_path`, así que el paralelo da los mismos aprobados que el serie; si un fallo aparece solo en paralelo, repite con `-n 0` antes de darlo por bueno.
- CI no cambia de comportamiento: `pytest -n 0 --cov=app --cov-fail-under=90` en serie, con todos los tests y con cobertura (`-n 0` anula el `-n 2` de `addopts`).
- Los jobs `client` y `core` de `ci.yml` (Ubuntu) corren `ruff check`, `ruff format --check` y `pytest` en `checkpoint-client/` (Python de `.python-version`) y en `checkpoint-core/` (Python 3.8 y el de `.python-version`, porque el plugin de la Deck corre en el Python de Decky). En local, desde cada carpeta: `pip install -e ".[dev]"` y esos tres comandos (en `checkpoint-core/`, además, `pyright`; ver «Formato, lint y auditorías»).
- El job `client-windows` de `ci.yml` (`windows-latest`) corre `pytest` de `checkpoint-client/` (con `pywin32-ctypes`; las pruebas de Windows se ejecutan de verdad) y, en pull requests, `main`, a mano y en la semanal, congela el cliente con `checkpoint-client.spec` (PyInstaller fijado como en el instalador) y le pasa `packaging/windows/smoke-client.ps1` (`version` y `status` sin vincular, sin traza; no toca Tareas Programadas ni claves). No comprueba que el backend de keyring del bundle sea `WinVaultKeyring`: ningún comando lo ejercita sin escribir una clave.
- El job `backend-windows` de `ci.yml` (`windows-latest`) corre solo las pruebas del motor de sincronización (bloqueo `msvcrt`, «Este equipo» y detección con `tasklist`), sin ruff ni umbral de cobertura; lista los ficheros a mano, así que añade ahí cualquier prueba nueva del motor. Las pruebas de permisos POSIX (`chmod`) y de `fcntl`/`flock` se omiten en Windows con `skipif`.
- En `checkpoint-deck/` no uses `--basetemp=/dev/shm/...`: el plugin rechaza rutas bajo `/dev` y fallan unos 125 tests; deja el directorio temporal por defecto (`pytest -q`: 44 s a 28 s en el NAS con `-n 2`, mismos aprobados; en serie, `-n 0`).
- Cada carpeta con código tiene su propio `pytest`: `backend/`, `checkpoint-deck/`, `checkpoint-client/` y `checkpoint-core/` (el código puro común al plugin y al cliente; sus reglas se prueban allí una sola vez, ver `structure.md`). En `checkpoint-core/` y `checkpoint-client/`: `pip install -e '.[dev]'` y `pytest`; `ruff check . && ruff format --check .`.

### Banco visual del panel de la Deck

Solo desarrollo (`.dockerignore` excluye `checkpoint-deck/dev`; no va en el ZIP). Monta `checkpoint-deck/src/Content.tsx` (nunca `index.tsx`) en un marco de 310 px con imitaciones de `@decky/ui` y `@decky/api` y datos inventados. Sirve para ver el panel sin Deck; no sustituye la prueba en la Deck.

Requisitos: Node y las dependencias instaladas en `frontend/` (`npm ci`: de ahí salen esbuild, react y react-dom) y en `checkpoint-deck/` (`pnpm install`: de ahí sale react-icons).

Levantarlo para probar, desde la raíz del repositorio:

```bash
node --no-liftoff checkpoint-deck/dev/preview/serve.mjs     # http://localhost:5180 (PORT=5181 cambia el puerto)
```

1. Abre en el navegador la URL que imprime (`http://localhost:5180/?estado=vinculado`).
2. Cambia `?estado=` en la dirección para ver cada situación: `sin-vincular`, `vinculado` (por defecto), `sincronizando`, `error`, `conflicto`. Los pendientes de Inicio cambian cada pocos segundos; los botones responden con datos inventados (no tocan disco ni red).
3. Tras cambiar código de `checkpoint-deck/src/`, recarga la página: recompila en cada carga.
4. Para pararlo, Ctrl+C.

Solo escucha en `127.0.0.1`. Si corre en otra máquina o en un contenedor, ábrelo con un túnel: `ssh -L 5180:localhost:5180 <usuario>@<máquina>` y luego `http://localhost:5180` en tu navegador. `--no-liftoff` evita el `SIGILL` de Node en CPUs sin AVX2 (ver más abajo); en otras CPUs no hace falta.

Capturas con el MCP de Playwright: `browser_navigate` a la URL (p. ej. `http://localhost:5180/?estado=conflicto`), `browser_resize` a unos 340 x 800, `browser_take_screenshot` y `browser_console_messages` (debe salir sin errores). Es una imitación: no reproduce el foco de mando ni el aspecto exacto de Decky. Test: `node --no-liftoff --test checkpoint-deck/tests/preview.test.mjs`.

### Hook contra el ZIP del plugin de la Deck

`.claude/hooks/deck-zip-guard.js` (hook `PreToolUse` de Bash, sin dependencias) bloquea con exit 2 construir el ZIP de `checkpoint-deck`: `package.sh`, `npm|pnpm|yarn run zip` y `npm run package` (también con `cd checkpoint-deck &&`, `--prefix` o `-C`). El ZIP lo genera solo la etapa `deck` del Dockerfile. No bloquea `rollup -c`, `npm run build`, `pytest` ni leer `package.sh`. Pruebas: `node --test .claude/hooks/deck-zip-guard.test.mjs`.

`.claude/settings.json` no está versionado; en otra máquina, regístralo ahí:

```json
"hooks": { "PreToolUse": [ { "matcher": "Bash", "hooks": [ { "type": "command", "command": "node \"$CLAUDE_PROJECT_DIR/.claude/hooks/deck-zip-guard.js\"" } ] } ] }
```

### Hook del líder sin código

`.claude/hooks/leader-no-code.js` (hook `PreToolUse` de Edit, Write, MultiEdit y NotebookEdit, sin dependencias) deniega (salida JSON `permissionDecision: deny`, exit 0) que la sesión principal edite ficheros que no sean `.md`, ni estén bajo `.claude/` (del proyecto o de `$HOME`, mismo directorio montado), ni fuera del proyecto, salvo un `Edit` (o un `MultiEdit` con todas sus entradas) cuyo `old_string` y `new_string` tengan cada uno 3 líneas o menos (`s.split('\n').length`); `Write` y `NotebookEdit` siguen denegados. Con `agent_id` en el JSON (llamada de un subagente) no decide nada, y un JSON inválido o sin ruta tampoco bloquea. La skill `.claude/skills/orchestrator/` describe el reparto líder/agentes. Pruebas: `node --test .claude/hooks/leader-no-code.test.mjs`. Registro en `.claude/settings.json`:

```json
{ "matcher": "Edit|Write|MultiEdit|NotebookEdit", "hooks": [ { "type": "command", "command": "node \"$CLAUDE_PROJECT_DIR/.claude/hooks/leader-no-code.js\"" } ] }
```

(añádelo como entrada nueva de `hooks.PreToolUse`, junto a la de Bash).

### Hook de TDD del implementer

`.claude/hooks/tdd-gate.js` (hook `PreToolUse` de Edit, Write y MultiEdit, sin dependencias) obliga al agente implementer a escribir primero el test: deniega (salida JSON `permissionDecision: deny`, exit 0) editar un fichero de código (`.py .js .jsx .ts .tsx .mjs .cjs .mts .cts`) mientras ese `agent_id` no haya tocado antes un fichero de test (ruta con segmento `tests`, `test` o `__tests__`, o nombre `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`); al tocarlo crea la marca `$TMPDIR/tdd-gate/<agent_id>`. Otros ficheros (md, json, yml, css, html, toml, sh, Dockerfile...), llamadas sin `agent_id` o sin ruta y cualquier error del hook no bloquean. Se registra en el frontmatter de `.claude/agents/implementer.md` (`hooks:`), no en `.claude/settings.json`, para que corra solo dentro de ese subagente. Pruebas: `node --test .claude/hooks/tdd-gate.test.mjs`.

### Barreras de git y CI (plugin repo-warden)

Ya no hay hooks locales para evitar añadir a git la caché y las credenciales de Claude (`.claude/cache`, `.claude/.credentials.json`, `.claude/.claude.json`, `.claude/settings.json`, `.claude/projects`, `.claude/file-history`, `.env`) ni para bloquear pushes a `main` con workflows sin validar: las da el plugin repo-warden (>= 0.12.0) con sus hooks `secret-guard` y `ci-push-guard`. Sus pruebas viven en el repositorio del plugin.

### Hook de formato al editar

`.claude/hooks/format-on-edit.js` (hook `PostToolUse` de Edit, Write y MultiEdit, sin dependencias) formatea el fichero editado: `ruff format` para los `.py` de `backend/`, `checkpoint-client/` y `checkpoint-core/` (usa el `ruff` del `PATH`; sin él no hace nada) y `node_modules/.bin/prettier --write` para `frontend/**/*.{js,jsx,mjs,scss,css,json}` (excepto `src/shared/locales`, que Prettier excluye; sin Prettier instalado no hace nada). Nunca bloquea: siempre sale con 0, con tiempo límite de 15 s y errores en silencio. Pruebas: `node --test .claude/hooks/format-on-edit.test.mjs`.

### Hook de aviso ante fallos de CI

`.claude/hooks/ci-nudge.js` (hook `UserPromptSubmit`, sin dependencias) añade contexto al prompt cuando menciona CI, GitHub Actions, un workflow, «ha fallado»/«falla» junto a CI, test o job, o un zip de logs: recuerda delegar la investigación en el agente `ci-investigator` y probar el arreglo en rama antes de `main`. Nunca bloquea: siempre sale con 0 y sin salida si el prompt no trata de CI. Pruebas: `node --test .claude/hooks/ci-nudge.test.mjs`.

Registro completo de los tres hooks locales en `.claude/settings.json` (sustituye al bloque anterior):

```json
"hooks": {
  "PreToolUse": [
    {
      "matcher": "Bash",
      "hooks": [
        { "type": "command", "command": "node \"$CLAUDE_PROJECT_DIR/.claude/hooks/deck-zip-guard.js\"" }
      ]
    }
  ],
  "UserPromptSubmit": [
    {
      "hooks": [
        { "type": "command", "command": "node \"$CLAUDE_PROJECT_DIR/.claude/hooks/ci-nudge.js\"" }
      ]
    }
  ],
  "PostToolUse": [
    {
      "matcher": "Edit|Write|MultiEdit",
      "hooks": [
        { "type": "command", "command": "node \"$CLAUDE_PROJECT_DIR/.claude/hooks/format-on-edit.js\"" }
      ]
    }
  ]
}
```

Pruebas de todos: `node --test .claude/hooks/*.test.mjs`.

### Agentes y skills de proyecto

- `Explore` (Haiku, solo lectura): tools exactamente Read, Grep, Glob y Bash (sin herramientas de escritura ni `mcp__`). Consulta el grafo de graphify con Bash (`graphify def`, `callers`, `callees`, `outline`, `query`…) y tiene prohibido `graphify update`, `install`, `hook`, `watch`, `add` y `clone`. El grafo vive en `graphify-out/` (ignorado vía `.git/info/exclude`) y se actualiza con los git hooks de graphify (post-commit, post-checkout, post-merge, post-rewrite) o a mano con `GRAPHIFY_BACKEND=none graphify update .`; los hooks de Claude `graphify hook-guard` están en `.claude/settings.json`. `backend/tests/test_dev_agents.py` lo comprueba.
- `ci-investigator` (Sonnet, sin delegar): reproduce en un worktree limpio los fallos de CI con la versión de Python o Node de `ci.yml`, los repite para detectar intermitencia, busca la causa raíz y propone el arreglo en la capa responsable; sin push, tag ni merge.
- Comando `/next-task` (`.claude/commands/next-task.md`): ciclo del líder (tarjeta del tablero, plan con aprobación, `implementer` por subtarea, rc y publicación) con tres paradas por popup.
- Comando `/next-refinement` (`.claude/commands/next-refinement.md`): refinado de la primera tarjeta de To refine (preguntas una a una, estructura, textos, maqueta, seis secciones) hasta dejarla en To do.
- Skill `checkpoint-release`: lo propio de las versiones de Checkpoint; incluye `scripts/tag-check.sh <tag>`, que valida el formato del tag y que `VERSION` y `frontend/package*.json` coincidan antes de `git tag`.
- Skill `checkpoint-dev-env` (`.claude/skills/checkpoint-dev-env/`): levantar el backend nativo con datos temporales, compilar el frontend sin AVX2, crear datos de prueba con sincronizaciones reales y comandos de test sin SIGILL.

### Compilar y probar la web en CPUs sin AVX

Síntoma: en una CPU sin AVX/AVX2 (p. ej. el Celeron N5095 del NAS) `npm run build` y `node --test test/swagger-assets.test.mjs` mueren con `SIGILL` (exit 132).

Causa: `vite` 8 carga `rolldown`, y su binario nativo (`@rolldown/binding-linux-x64-gnu`) usa instrucciones que esa CPU no tiene. `esbuild` y `lightningcss` sí funcionan. Solución local: usar el binding WASI de rolldown, sin tocar `package.json`.

Receta, sobre una copia del repo en un directorio temporal (así `frontend/` no se ensucia; las pruebas leen `VERSION`, `README.md` y `backend/`, por eso se copia todo el repo y no solo `frontend/`):

```bash
mkdir /tmp/ck && git archive HEAD | tar -x -C /tmp/ck && cd /tmp/ck/frontend
npm ci
npm i --no-save --cpu=wasm32 @rolldown/binding-wasm32-wasi@1.2.18 @napi-rs/wasm-runtime
export NAPI_RS_FORCE_WASI=true
node --no-liftoff node_modules/vite/bin/vite.js build      # en lugar de npm run build
node scripts/check-bundle-size.mjs
node --no-liftoff --test "src/**/*.test.mjs" "test/**/*.test.mjs"   # en lugar de npm test
```

- La versión del binding debe ser la de `rolldown` que instala `npm ci` (`npm ls rolldown`); `1.2.18` es la de `vite` 8.3.7.
- `--no-liftoff` es obligatorio: con el compilador base de V8 el módulo WASM falla por SIMD. Node no lo admite en `NODE_OPTIONS`, así que `npm test` no sirve; se pasa a `node` directamente (los subprocesos de `--test` lo heredan).
- No se añade nada a `package.json` ni al lock a propósito: CI y Docker usan el binario nativo. Esta receta es solo para trabajar en local; la referencia sigue siendo el CI.

## Formato, lint y auditorías

- Frontend: `npm run lint` (ESLint), `npm run format` y `npm run format:check` (Prettier, incluye los SCSS; los JSON de `src/shared/locales` quedan fuera).
- Backend: `ruff check .` y `ruff format .` (o `--check`) desde `backend/`; configuración en `backend/ruff.toml`.
- Backend, imports: `lint-imports` desde `backend/` (import-linter, en `requirements-dev.txt`; contratos en `backend/pyproject.toml`). Comprueba capas e independencia entre módulos. Reglas en `structure.md`.
- Tipos: `pyright` (modo básico) desde `backend/` (solo `app/shared/sync`, la sincronización del hub; `pyrightconfig.json`) y desde `checkpoint-core/` (`src/`, analizado como Python 3.8; `[tool.pyright]` en `pyproject.toml`). Va en `requirements-dev.txt` y en el extra `dev` del core: la versión se sube en los dos sitios a la vez. CI lo ejecuta en los jobs `backend` y `core`.
- Cobertura: `pytest --cov=app --cov-fail-under=90` (backend) y `npm run test:coverage` (frontend: líneas ≥ 90 %, ramas ≥ 88 % sobre `src/**`). Tamaño del bundle: `npm run build && npm run check:size` (umbrales en `frontend/scripts/check-bundle-size.mjs`).
- Las auditorías ya no están en `ci.yml`: las hacen workflows propios (gitleaks y CodeQL, además de `audit.yml`). El workflow `audit.yml` ejecuta `npm audit` y `pip-audit` (los `requirements.txt` y, además, las dependencias de ejecución de cada `pyproject.toml` sin `requirements.txt`, como el cliente de Linux) (`--audit-level=high` en producción, también cada semana, más un lote mensual de desarrollo) y deja informes JSON; `security-issues.yml` los convierte, junto con los de gitleaks, en un issue con plazo por hallazgo (los de Trivy y de paquetes, agrupados por paquete y versión, máximo 10 nuevos por ejecución; 48 h crítico y alto, siguiente versión moderado, mensual bajo; un secreto, inmediato; ajustable con las variables `SLA_CRITICAL_HIGH_HOURS`, `SLA_MODERATE` y `SLA_LOW`). Gitleaks usa el binario oficial con versión y SHA-256 fijados: al actualizarlo cambia `GITLEAKS_VERSION` y `GITLEAKS_SHA256` a la vez (Dependabot no lo mantiene). Dependabot abre PRs que se revisan a mano: mensuales en npm y pip (backend, `checkpoint-client` y `checkpoint-core`; un PR con las minor y patch agrupadas y uno aparte por cada major, salvo `react` con `react-dom` y `vite` con `@vitejs/*`, que llegan agrupados como majors porque son dependencias de pares acopladas y un PR suelto rompe `npm ci`; hay que probar cada major a mano) y semanales y agrupados en docker y github-actions (en github-actions, con 7 días de espera tras publicarse cada versión, `upload-artifact` y `download-artifact` en su propio grupo y sus majors, igual que los majors y minors de `codeql-action`, subidos a mano). Los majors de `eslint` y `@eslint/js` se ignoran porque `eslint-plugin-jsx-a11y` y `eslint-plugin-react` solo admiten eslint hasta la 9; hay que revisarlo cuando admitan la 10 (ver el comentario de `.github/dependabot.yml`). Los majors de `react` y `react-dom` también se ignoran por ahora: React 19 añade ~80 KB al bundle propio y hace fallar el presupuesto de `check:size`; al levantar la regla hay que subir ese presupuesto (ver el comentario de `.github/dependabot.yml`).
- Excepciones de `pip-audit`: solo para una vulnerabilidad sin parche en código que no usamos, con `--ignore-vuln <CVE>` en `audit.yml` y, al lado, el motivo, el issue y la fecha de revisión. Se quita en cuanto haya parche. Hoy hay una: `CVE-2026-137940` (`pillow`, issue #78), a revisar el 2027-01-22.
- Los commits de formato masivo están listados en `.git-blame-ignore-revs`. GitHub lo respeta solo; para que `git blame` también los ignore en local:

```bash
git config blame.ignoreRevsFile .git-blame-ignore-revs
```

## Depuración de errores del frontend

Si algo falla al pintar una pantalla, o hay un error no capturado, la app lo avisa en lugar de quedarse en blanco: un aviso de zona (o de toda la app, como último recurso) con «Recargar la página», o una banda discreta abajo que no tapa nada. Ambos traen **Ver detalles** (plegado) con el error, el navegador y la versión, y **Copiar detalles** para pegarlo al reportar el fallo (útil en iPad, sin consola). Los detalles ocultan claves (`ck_…`, `ckd_…`), tokens y parámetros de URL; el mismo error repetido no vuelve a avisar durante unos segundos y el ruido sin importancia (p. ej. `ResizeObserver`, cancelaciones) se ignora.

## Publicación de versiones

Al subir un tag `vX.Y.Z` el workflow `.github/workflows/release.yml` publica la imagen en GHCR y crea la GitHub Release (la que consulta la comprobación de nuevas versiones).

1. Edita `VERSION` con la versión nueva (sin `v`), por ejemplo `1.0.0` o `1.0.0-rc.1`, y pon la misma en `frontend/package.json` y `frontend/package-lock.json` (`npm test` lo comprueba). Haz commit en `main`.
2. Crea un tag anotado con el mismo número: `git tag -a v1.0.0 -m "v1.0.0"`.
3. Sube el commit y el tag: `git push origin main v1.0.0`.

Además, el job `client` de `release.yml` construye el wheel del cliente de Linux (`python -m build --wheel` en `checkpoint-client/`, nunca un sdist), comprueba su contenido y lo sube a la misma Release (`gh release upload --clobber`) junto con su `<wheel>.sha256` (`<hash>  <nombre>`; `checkpoint-client update` lo exige y no instala sin él); también a las pre-releases, aunque `checkpoint-client check-update` solo mira la última Release estable. La versión del wheel es la de `checkpoint-client/pyproject.toml` (propia, no cambia con el tag del hub): súbela a mano, junto con `CHANGELOG.md` del cliente, solo cuando el cliente cambie. Si un tag sale con la misma versión de cliente que el anterior, el wheel simplemente se vuelve a adjuntar.

El job `linux` de `release.yml` (tras `release`, como `windows`) comprueba que `VERSION` coincide con el tag, construye el tarball con `bash packaging/linux/build.sh --tag "$TAG"` (web compilada, backend y plugin de Steam Deck; reproducible), le pasa el smoke test `packaging/linux/smoke.sh` (instala con `install.sh --no-login --no-start` en un HOME temporal, arranca el hub y consulta `/api/session`, la web y el plugin; sin systemd real) y sube `checkpoint-<versión>-linux.tar.gz` y su `.sha256` a la Release (`gh release upload --clobber`). La actualización con un clic de Linux solo se ofrece si la Release lleva los dos ficheros. El mismo build y smoke corren en el job `linux-package` de `ci.yml`. Prueba manual con systemd real: [`testing-linux.md`](testing-linux.md).

La etapa `runtime` de la imagen se reconstruye sin caché en cada release para que `apk upgrade` traiga los parches. Tras publicar, el job `trivy` escanea la imagen (informativo, no bloquea ni deshace la Release) y deja el informe JSON como artefacto; si hay vulnerabilidades altas o críticas, `security-issues` abre un issue por paquete y versión (con la lista de CVE y la solución) con plazo. Si `VERSION` no coincide con el tag, el workflow falla antes de construir nada. Un tag con sufijo (`-rc.1`, `-beta.2`) se publica como pre-release. La imagen no lleva `pip` ni `setuptools` (se desinstalan tras instalar `requirements.txt`); el job `docker` de `ci.yml` comprueba su ausencia y que las dependencias de ejecución se importan.

Etiquetas de imagen (`ghcr.io/<owner>/checkpoint`, con `<owner>` en minúsculas):

| Tag | Etiquetas de imagen | Release |
|---|---|---|
| `v1.0.0` (estable) | `v1.0.0`, `1.0.0`, `latest` | normal |
| `v1.0.0-rc.1` (pre-release) | `v1.0.0-rc.1`, `1.0.0-rc.1`, `beta` | pre-release |

La imagen se construye solo para `linux/amd64`; para añadir `arm64` hay instrucciones en un comentario del workflow.

Uso en compose:

```yaml
services:
  checkpoint:
    image: ghcr.io/<owner>/checkpoint:latest   # o una versión fija, p. ej. :1.0.0, o :beta
```

Tras la primera publicación, el paquete de GHCR es privado por defecto: cámbialo a público en la página del paquete (Package settings > Danger Zone > Change visibility) si quieres bajarlo sin autenticarte.

## Escala tipográfica

Los tamaños de texto viven como tokens en `frontend/src/app/styles/_variables.scss` (`$fs-*`, en rem con html a 16 px), junto a los dos grosores (`$fw-*`). Regla: ningún tamaño ni grosor escrito a mano en las hojas de estilo (`inherit` sí está permitido); `frontend/test/typography.test.mjs` lo comprueba y el hook `typography-guard` de repo-warden lo bloquea al escribir (clave `typography` de `.repo-warden.conf`).

| Token | px | Uso |
|---|---|---|
| `$fs-label` | 12 | badges, etiquetas en mayúsculas, pie |
| `$fs-hint` | 13 | ayudas, texto secundario, código, logs |
| `$fs-body` | 15 | texto normal, botones, campos |
| `$fs-subtitle` | 17 | h3, título de tarjeta |
| `$fs-title` | 20 | h2, estado vacío |
| `$fs-page` | 28 | h1 |
| `$fs-code` | 24 | código de emparejamiento |
| `$fs-mono` | 0,85em | código dentro del texto (relativo) |

| Grosor | Valor | Uso |
|---|---|---|
| `$fw-normal` | 400 | texto normal |
| `$fw-bold` | 700 | negrita |

Excepciones explícitas: `$fs-input-mobile` (1rem = 16 px, evita el zoom de iOS), `$fs-tab-mobile` y `$fs-tab-narrow` (pestañas móviles compactas), `$fs-icon` y `$fs-hero` (iconos).

`esbuild` no está declarado en `frontend/package.json`: llega como dependencia transitiva de `vite`.

## Componentes de UI

Los elementos que se repiten viven en `frontend/src/shared/ui/<Nombre>/` (importa cada uno desde su fichero, p. ej. `#src/shared/ui/Button/Button.jsx`), cada uno con su partial SCSS en su carpeta (`frontend/src/shared/ui/<Nombre>/_<componente>.scss`). Para cambiar el aspecto de todos los usos, edita el partial; para cambiar el marcado, el componente. No escribas a mano `className="btn"`, `badge`, `alert`, etc.

| Componente | Props | Estilos |
|---|---|---|
| `Button` | `variant` (`primary`, `danger`, `ghost`), `className`, `type` (`button` por defecto) | `_button.scss` |
| `Badge` | `status` (`ok`, `error`, `conflict`, `partial`, `aborted`, `dry-run`, `running`) | `_badge.scss` |
| `Alert` | `variant` (`error`, `ok`, `warn`, `info`), `inline`, `compact` (sin márgenes, icono + texto en fila), `as` | `_alert.scss` |
| `Pill` | `highlight`, `tone` (`info`, y `manual`, `scheduled`, `launcher` = origen en el registro) | `_pill.scss` |
| `Select` | `options` (`[{ value, label }]`), `placeholder` | `_control.scss` |
| `Checkbox` | `label` + props del input | `_control.scss` |
| `Switch` | `label` + props del input | `_switch.scss` |
| `Tabs` | `tabs` (`[{ id, label, short?, dot? }]`), `value`, `onChange`, `label`; los hijos son el panel activo. `variant="subnav"`: subnavegación subrayada (Configuración), distinta del filtro normal; `keepMounted` + `panels` (`{ id: nodo }`): todos los paneles, los inactivos con `hidden` sin desmontar (un valor null no se pinta); `short`: etiqueta corta en ≤640 px; `dot`: punto de aviso con ese texto para lectores de pantalla. Roles `tablist`/`tab`/`tabpanel`, flechas, Inicio y Fin | `_tabs.scss` |
| `CopyBox` | `value`, `label`, `what` (qué se copia: el botón dice «Copiar {what}», p. ej. «Copiar comando de Steam» o «Copiar clave API»), `describedBy`; caja de código monoespaciada que ajusta líneas + botón copiar (`copy` → `check` 2 s, `clipboard.js` con fallback) | `_copybox.scss` |
| `WatchBar` (en `modules/sync/components/`) | `state` (`waiting`, `running`, `settling`, `stale`), `since` (opcional), hijos = texto; franja inferior de la tarjeta con icono decorativo + texto, color por estado (el icono se dibuja sin glifos de fuente: punto y anillo por CSS, `spinner` y `alert` de `Icon`; alineado con la primera línea del texto); la tarjeta lleva el borde con `watchCardClass(estado)` de `src/components/watch/watch.js` | `_watch.scss` |
| `WatchStatus` (en `modules/sync/components/`) | `state` (igual), hijos = texto; punto decorativo + texto en línea (filas de la lista de la cabecera), `running` pulsa | `_watch.scss` |
| `WatchSummary` (componente de la app, no genérico) | `watch` (`{now, watches}` de `useWatches`), `config`; chip «● Vigilando · N ▾» en la barra superior con lista desplegable (juego, dispositivo, estado con `WatchStatus`); oculto sin vigilancia; Esc, clic fuera y salir del foco lo cierran. En móvil (<=640 px) es punto + número («99+»; el texto completo va en `aria-label`) y la lista ocupa el ancho de la barra con 8 px de margen y scroll propio; chip y filas de 44 px (`$touch-watch`, local) | `_watch.scss` |
| `Input` | props del input (texto sin autocompletar ni corrector por defecto); acepta `ref` | `_control.scss` |

Registro de ejecuciones (`AutoSyncLog`): cada entrada es un `<li class="run">` con cabecera en rejilla (fecha y hora, origen —etiqueta `Pill` de color con texto: Manual, Programado o Launcher; `startup` cuenta como Programado y `hook`/`hook_closed` como Launcher, el valor guardado no cambia—, duración —«—» si es 0 o falta— y una única `Badge` de estado) y, debajo, una línea por juego (nombre y dispositivo si consta) con su mensaje; solo se repite la `Badge` en una fila de juego si hay resultados distintos. Todo lo que no es correcto lleva icono además de texto, y el motivo sale una sola vez (el resumen de una entrada con `code` no se repite si su juego dice lo mismo). Con más de 3 juegos, los correctos van plegados tras un botón-resumen con `aria-expanded` («N juegos: 12 correctos, 1 error») y los omitidos, con error o abortados se ven siempre. Encima de la lista, un filtro por origen (`Tabs`: Todos, Manual, Programado, Launcher; estado local, sin llamar al servidor; los orígenes desconocidos solo salen en «Todos»). Tipos y resultados desconocidos se muestran tal cual. El estilo vive en `_autosync.scss` (la etiqueta de origen, en `_pill.scss`); las columnas de la cabecera usan `minmax(..., max-content)` y en <=640 px pasa a dos líneas.

La consulta de `/api/watches` (cada 5 s, solo con la pestaña visible) vive en un único hook, `useWatches` (`src/modules/sync/hooks/useWatches.js`), llamado desde `App`: el contador de la barra y las tarjetas de Sincronizar reciben los mismos datos, sin peticiones duplicadas.

Aviso de actualización: en pantallas anchas (>=480 px) es el botón de la barra; por debajo sale de la barra y pasa al menú del perfil como entrada «Actualizar a vX.Y.Z» (abre el mismo diálogo), y el avatar muestra un punto con texto accesible mientras haya actualización aplicable.

Menú del perfil (`ProfileMenu`), de arriba abajo, con separador fino y rótulo discreto por grupo (`role="group"` + `aria-labelledby`): identidad (foto, nombre, Cambiar/Quitar foto), entrada «Actualizar a vX.Y.Z» (solo <480 px y con actualización), **Preferencias** (Idioma y Tema con el mismo patrón de fila `.profile-row`: icono + etiqueta + valor actual a la derecha, 44 px; el idioma es el `Select` nativo como valor, `LanguageSelect row`), **Integración** (API key plegable, cerrada por defecto, `aria-expanded`/`aria-controls`; el contenido sigue montado y solo `hidden`) con, justo debajo, el enlace «Documentación de la API» (`/api/docs`, pestaña nueva con `rel="noopener"`; fila `.profile-row`) y **Cuenta** (Salir; la versión instalada solo se muestra en el pie de la app). Esc y clic fuera cierran; no es modal.

El perfil usa estos componentes: la sección «API key» es un bloque con fondo `--surface-2` (encabezado con icono `key`), la key completa en un cuadro monoespaciado que ajusta en varias líneas, `CopyBox` para la key y para los comandos de la subpestaña Lanzadores (copia con icono `copy` → `check` 2 s), `Button` y `Button variant="danger"` (Regenerar / Revocar, mismo ancho) y `Alert compact` para el aviso de HTTP.

Los tests `frontend/test/ui-components.test.mjs` fijan las clases y atributos que producen.
