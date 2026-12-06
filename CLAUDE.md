# Checkpoint

Guía para trabajar en este repositorio con Claude Code. Desarrollo, pruebas y lint: `docs/development.md`; mapa del código: `docs/structure.md`.

## Modelos por tarea

Patrón «líder + Haiku lee + Sonnet escribe». El líder se fija en `.claude/settings.json` con `"model": "opus"` (`/model` puede sobrescribirlo en la sesión). Mensaje para el líder:

> Vas a ser el líder del proyecto. Tú piensas, decides, cuestionas y apruebas el plan antes de que se ejecute; cuidas la calidad, las buenas prácticas y la seguridad. Para escribir código usa el agente implementer (Sonnet); para leer y explorar, Explore (Haiku). Solo te metes si implementer se queda dando vueltas y no puede pasar una barrera. Despliega los agentes que necesites. Pásales el contexto necesario en el prompt: no heredan tu conversación.

- Los agentes están en `.claude/agents/` (`Explore.md`, `implementer.md`, `ci-investigator.md`). El fichero de Haiku debe llamarse exactamente `Explore` (`name: Explore`) para sustituir al integrado.
- `researcher` (Sonnet, Read/Grep/Glob/Bash/WebFetch/WebSearch): consultas web y tareas genéricas; usar en lugar de `general-purpose`, que hereda el modelo del líder (Opus).
- El líder no escribe código: la skill `.claude/skills/orchestrator/` fija el reparto y el hook `.claude/hooks/leader-no-code.js` deniega Edit/Write/MultiEdit/NotebookEdit de la sesión principal fuera de `.md`, `.claude/` y rutas fuera del proyecto; con `agent_id` (subagente) deja pasar.
- Son de desarrollo: NO van en la imagen Docker (`.dockerignore` excluye `.claude`) ni en los paquetes del producto (el instalador de Windows y el zip del plugin de la Deck copian solo rutas explícitas).
- Nunca se construye el ZIP del plugin de la Deck en sesión (lo genera la etapa `deck` del Dockerfile): el hook `.claude/hooks/deck-zip-guard.js` lo bloquea; registro en `docs/development.md`. El hook `format-on-edit.js` (ruff y Prettier al editar) se registra igual. No añadir a git la caché ni las credenciales de Claude (`secret-guard`) ni empujar a `main` workflows sin validar (`ci-push-guard`) lo dan los hooks del plugin repo-warden (>= 0.12.0), no hay copias locales. La skill `.claude/skills/checkpoint-release/` recoge lo específico de las versiones de Checkpoint y `.claude/skills/checkpoint-dev-env/`, cómo levantar la app en local y probarla.
