---
name: checkpoint-release
description: Específico de Checkpoint al publicar una versión. Úsala con «subir versión de Checkpoint», «sacar rc», «sacar una release candidate», «publicar Checkpoint», «subir el plugin de la Deck», «consolidar las rc» o «etiquetar vX.Y.Z». Complementa a repo-warden:release-flow (cárgala también): aquí solo lo propio de este repositorio.
---

# Versiones de Checkpoint

Complementa `repo-warden:release-flow`; no repite su flujo general. Referencia: `docs/development.md` («Publicación de versiones»).

## Ficheros que se tocan

Un solo commit, mensaje `Sube a vX.Y.Z (plugin de la Deck A.B.C)` (con cliente: `Sube a vX.Y.Z y cliente 0.N.M (motivo)`).

| Qué | Ficheros |
|---|---|
| Hub | `VERSION` (= tag sin `v`), `frontend/package.json`, `frontend/package-lock.json` (2 entradas del paquete raíz, líneas 3 y 9), `CHANGELOG.md` (`## X.Y.Z (fecha)`) |
| Plugin de la Deck (versión propia) | `checkpoint-deck/package.json`, `checkpoint-deck/CHANGELOG.md` (`## X.Y.Z - fecha`) |
| Cliente Linux, solo si cambió | `checkpoint-client/pyproject.toml`, `checkpoint-client/src/checkpoint_client/__init__.py`, `checkpoint-client/CHANGELOG.md` (`## 0.N.M - fecha (con el hub X.Y.Z)`), y la versión citada en `checkpoint-client/README.md` |

- Toda versión con cambios en `checkpoint-deck/` sube la del plugin. El número lo decide el usuario: pregúntalo, no lo inventes.
- Los cambios pasan de «Sin publicar» a la sección nueva.

## Pre-releases (rc)

- Algo pendiente de probar sale siempre como rc (`X.Y.Z-rc.N`, plugin `A.B.C-rc.N`) y su tarjeta queda en To test.
- La final consolida las rc: sección nueva con «Consolida las versiones preliminares X.Y.Z-rc.1 y X.Y.Z-rc.2.» y las secciones rc ya publicadas quedan intactas.
- Una versión nueva nunca queda por debajo de una rc publicada (tras `2.9.0-rc.2` no vale `2.8.2`).

## Tag y publicación

- Antes de `git tag`, ejecuta `.claude/skills/checkpoint-release/scripts/tag-check.sh vX.Y.Z` (formato del tag y versión igual en `VERSION`, `frontend/package.json` y `frontend/package-lock.json`); si sale distinto de 0, no etiquetes.
- Tag anotado con mensaje descriptivo (p. ej. «v2.9.0: …») y nombrando la rama de la release, para que release-gate lea ese commit y no el HEAD previo al merge: merge, tag y push en una sola llamada según «Orden de los comandos» de `repo-warden:release-flow`.
- Push de rama y de tag solo con orden explícita del usuario.
- La imagen (GHCR) y la Release se publican solo al subir el tag. Con sufijo (`-rc.N`, `-beta.N`) es pre-release y la imagen lleva `:beta` en vez de `:latest`.
- NUNCA construyas el ZIP del plugin (`package.sh`, `npm|pnpm run zip`): lo genera la etapa `deck` del Dockerfile y el hook `deck-zip-guard.js` lo bloquea.

## CI de la rama antes de merge y tag

Toda versión (rc incluida): empuja la rama de trabajo (con orden del usuario) y espera `ci-status.sh --expect-branches <rama> <repo> <sha> 45` en verde ANTES del merge a main y del tag; solo el CI lleva la matriz con Windows (backend y cliente). Si falla, el arreglo va en la rama y main queda intacto. Los tests nuevos del cliente que dependen de la plataforma (rutas como `~/.config`) llevan `skipif(sys.platform == "win32")`.

## Antes del commit de versión (si cambió el plugin)

En `checkpoint-deck/`: `../backend/.venv/bin/python -m pytest -q` (el `pytest` del sistema no tiene xdist y falla con `-n`; no recortes la salida con `tail` sin mirar el código de salida; sin `--basetemp` en `/dev/shm`), `for f in tests/*.test.mjs; do node --test "$f"; done` (necesita `../frontend/node_modules/esbuild`; si falta, `npm ci` en `frontend/`), `npx tsc --noEmit` y `npx rollup -c`. En el hub: `npm test` en `frontend/` (comprueba que las versiones coinciden).

## Tras publicar

CI, limpieza de ramas y tablero: según `repo-warden:release-flow`. Lo propio de Checkpoint:

- Repositorio `mcondepoGH/checkpoint`, tope de 45 min.
- `ci-status.sh` con `--expect-branches main,vX.Y.Z`. Si la rc no va a main: `--expect-branches vX.Y.Z-rc.N` (o la rama que empujaste).
- Ruta del script: `${CLAUDE_PLUGIN_ROOT}/skills/release-flow/scripts/ci-status.sh`. Si esa variable no está, la versión más reciente en caché: `ls -d ~/.claude/plugins/cache/repo-warden/repo-warden/*/skills/release-flow/scripts/ci-status.sh | sort -V | tail -1`.
