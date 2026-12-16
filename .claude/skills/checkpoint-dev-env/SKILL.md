---
name: checkpoint-dev-env
description: Específico de Checkpoint para levantar la app en local y probarla. Úsala con «levantar la app», «arrancar Checkpoint en local», «prueba visual», «captura», «Playwright», «prueba e2e», «e2e», «levanta el servidor de pruebas», «datos de prueba», «SIGILL» o «tests del frontend», y también al usar `repo-warden:warden-visual-testing`. Cubre backend nativo, build del frontend sin AVX2, datos de prueba con sincronizaciones reales y los comandos de test sin SIGILL.
---

# Entorno de desarrollo de Checkpoint

Referencia: `docs/development.md` (pruebas, lint, «Compilar y probar la web en CPUs sin AVX»). Aquí solo el flujo para levantar la app y probarla de punta a punta.

## Reglas

- Los datos de prueba van SIEMPRE en un directorio temporal NUEVO (`mktemp -d` bajo el scratchpad de la sesión). Nunca uses `/workspace/config` ni `/workspace/data`.
- La CPU no tiene AVX2: el build y los tests del frontend necesitan el binding WASM de rolldown (ver más abajo).
- Al acabar: para uvicorn (ver «Backend nativo») y no dejes nada fuera del directorio temporal.
- Versión de Python: la de `.python-version` en la raíz (la de la imagen y CI). Antes de dar una suite por buena, compara `backend/.venv/bin/python -V` con ella; si no coincide, recrea el venv con `uv venv -p "$(cat ../.python-version)" .venv` desde `backend/` o dilo en el informe (un venv más antiguo puede pasar en local y fallar en CI por cambios de la stdlib).

## Backend nativo

Desde `backend/`, con el venv del proyecto (`pip install -r requirements.txt -r requirements-dev.txt`):

```bash
export CK=$(mktemp -d)                      # carpeta nueva, p. ej. bajo el scratchpad
export CHECKPOINT_RUNTIME=native            # fuerza nativo aunque haya /.dockerenv
export CHECKPOINT_HOME_DIR=$CK/home         # config en $CK/home/config/config.yaml, datos en $CK/home/data
export CHECKPOINT_USER=test CHECKPOINT_PASSWORD=test-pass-1234
python -m uvicorn app.main:app_factory --factory --host 127.0.0.1 --port 8088
```

Lánzalo con `run_in_background` de Bash y sondea `GET /api/session` antes de seguir. Para pararlo: TaskStop con el id de esa tarea, y comprueba que ya no responde (`curl -sf -m 2 http://127.0.0.1:8088/api/session` debe fallar). No hay `pkill` ni `pgrep`, y un `grep` o `case` sobre la línea de órdenes de los procesos casa también con el propio shell que lo ejecuta: matarías tu shell. El login es `POST /api/login` con `{"user", "password"}` (cookie de sesión).

## Frontend

El propio backend sirve la web: el router catch-all `app/spa.py` usa `settings.STATIC_DIR`, que en modo nativo es `backend/static/` si existe o, si no, `frontend/dist/`. Compila ahí:

```bash
cd frontend
npm ci && npm i --no-save --cpu=wasm32 @rolldown/binding-wasm32-wasi@1.2.18 @napi-rs/wasm-runtime
NAPI_RS_FORCE_WASI=true node --no-liftoff node_modules/vite/bin/vite.js build
```

NO uses `vite dev` para probar escrituras: su proxy (`vite.config.js`, `/api` hacia `localhost:8088`, sin `changeOrigin`) deja el `Host` distinto del `Origin` del navegador y `app/shared/api/deps.py` responde 403 `err.main.origin_forbidden` en POST/PUT/DELETE (el `Origin` debe ser igual al `Host`). Abre siempre `http://127.0.0.1:8088`.

## Datos de prueba con sincronizaciones reales (sin SSH)

Escribe `$CK/home/config/config.yaml` ANTES de arrancar. Las rutas son absolutas y el YAML no expande variables (pon la ruta real de `$CK`); `local: true` solo vale fuera de Docker:

```yaml
max_versions: 5
devices:
  pc:
    name: Este equipo
    local: true
    os: linux
  deck:
    name: Steam Deck de prueba
    http: true
    os: linux
games:
  juego:
    name: Juego de prueba
    devices: [pc, deck]
    paths:
      pc: /ruta/real/ck/pc-saves/juego
      deck: /ruta/real/ck/deck-home/Games/juego
```

Crea las carpetas y algún fichero en `pc-saves/juego`.

- Dispositivo `local`: lo sincroniza el hub sin cliente (`POST /api/sync/juego` con la sesión, o el botón de la web).
- Dispositivo `http`: genera su clave con la sesión iniciada y `Origin: http://127.0.0.1:8088`: `POST /api/devices/deck/apikey` devuelve `{"exists": true, "key": "ckd_..."}`. Sincronízalo con el motor del cliente (`pip install -e checkpoint-core -e checkpoint-client` en el venv):

```python
from pathlib import Path
from checkpoint_client.sync import SyncEngine
eng = SyncEngine("http://127.0.0.1:8088", "ckd_...", home=Path("/ruta/real/ck/deck-home"))
print(eng.check_game("juego"))   # upload | download | up_to_date | conflict ...
print(eng.sync_game("juego"))
```

`home` debe contener la ruta del juego de ese dispositivo. Para crear varias versiones, cambia ficheros y repite la sync.
- Variable útil: `CHECKPOINT_TRASH_TTL_DAYS` (1 a 3650, 30 por defecto). La purga de la papelera corre en `Scheduler.maintenance` (`app/context.py` registra `purge_trash`), que despierta cada hora (`MAINT_EVERY_S = 3600`). Para probar la caducidad sin esperar, llama a `app.modules.orphans.service.purge_expired()` desde un intérprete con el mismo entorno.

## Pruebas visuales

SOLO con el MCP de Playwright: carga las herramientas con ToolSearch (`select:mcp__playwright__browser_navigate,...`), usa `mcp__playwright__browser_*` y sigue la skill `repo-warden:warden-visual-testing`. Nunca con scripts propios de Playwright, Puppeteer o similares.

## Tests sin SIGILL

Backend (desde `backend/`):

```bash
pytest -n 0 --cov=app --cov-fail-under=90      # como CI
pytest tests/test_x.py -q -n 0                 # uno suelto
ruff check . && ruff format --check .
lint-imports
```

Frontend (desde `frontend/`, tras el binding WASM de arriba; `NAPI_RS_FORCE_WASI=true` en cada comando):

```bash
NAPI_RS_FORCE_WASI=true node --no-liftoff --test "src/**/*.test.mjs" "test/**/*.test.mjs"
npm run lint
npm run format:check
```

Cliente y core (`checkpoint-client/`, `checkpoint-core/`): `pytest` y `ruff check . && ruff format --check .`. Plugin de la Deck: ver `checkpoint-release`; su ZIP nunca se construye.

Pruebas visuales del panel del plugin de la Deck: usa el banco `node --no-liftoff checkpoint-deck/dev/preview/serve.mjs` (sin Steam ni Deck; `?estado=` elige la situación), ver `docs/development.md`.
