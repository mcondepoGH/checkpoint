# Checkpoint

Guía para trabajar en este repositorio con Claude Code. Desarrollo, pruebas y lint: `docs/development.md`; mapa del código: `docs/structure.md`.

## Modelos por tarea

Patrón «líder + Haiku lee + Sonnet escribe». El líder se fija en `.claude/settings.json` con `"model": "opus"` (`/model` puede sobrescribirlo en la sesión). Mensaje para el líder:

> Vas a ser el líder del proyecto. Tú piensas, decides, cuestionas y apruebas el plan antes de que se ejecute; cuidas la calidad, las buenas prácticas y la seguridad. Para escribir código usa el agente implementer (Sonnet); para leer y explorar, Explore (Haiku). Solo te metes si implementer se queda dando vueltas y no puede pasar una barrera. Despliega los agentes que necesites. Pásales el contexto necesario en el prompt: no heredan tu conversación.

- Los agentes están en `.claude/agents/` (`Explore.md`, `reader.md`, `researcher.md`, `implementer.md`, `reviewer.md`, `ci-investigator.md`). El fichero de Haiku debe llamarse exactamente `Explore` (`name: Explore`) para sustituir al integrado, que con suscripción usa el modelo del líder.
- `researcher` (Sonnet, Read/Grep/Glob/Bash/WebFetch/WebSearch): consultas web y tareas genéricas; usar en lugar de `general-purpose`, que hereda el modelo del líder (Opus).
- `reviewer` (Sonnet, solo lectura): revisa el diff con contexto limpio antes de que el líder apruebe.
- Esfuerzo y contexto en el frontmatter: `effort: medium` en `implementer`, `reviewer` y `ci-investigator`; `effort: low` en `researcher`. `Explore`, `reader` y `researcher` llevan `omitClaudeMd: true` y no reciben este fichero: una regla nueva que les afecte se copia en su prompt («Contexto del proyecto»). `reviewer` sí lo recibe, porque revisa que se cumpla.
- El líder no escribe código salvo ediciones mínimas: la skill `.claude/skills/orchestrator/` fija el reparto y el hook `.claude/hooks/leader-no-code.js` deniega Edit/Write/MultiEdit/NotebookEdit de la sesión principal fuera de `.md`, `.claude/` y rutas fuera del proyecto, salvo Edit/MultiEdit de ≤3 líneas por cambio; con `agent_id` (subagente) deja pasar.
- TDD del implementer: el hook `.claude/hooks/tdd-gate.js`, registrado en el frontmatter de `implementer.md` (solo actúa dentro de ese agente), deniega editar código antes de haber tocado un test en el encargo.
- `autoCompactWindow: 200000` en `.claude/settings.json`: el contexto del líder es el mayor coste (se relee en cada turno); compactar antes lo abarata.
- Son de desarrollo: NO van en la imagen Docker (`.dockerignore` excluye `.claude`) ni en los paquetes del producto (el instalador de Windows y el zip del plugin de la Deck copian solo rutas explícitas).
- Nunca se construye el ZIP del plugin de la Deck en sesión (lo genera la etapa `deck` del Dockerfile): el hook `.claude/hooks/deck-zip-guard.js` lo bloquea; registro en `docs/development.md`. El hook `format-on-edit.js` (ruff y Prettier al editar) se registra igual. No añadir a git la caché ni las credenciales de Claude (`secret-guard`) ni empujar a `main` workflows sin validar (`ci-push-guard`) lo dan los hooks del plugin repo-warden (>= 0.12.0), no hay copias locales. La skill `.claude/skills/checkpoint-release/` recoge lo específico de las versiones de Checkpoint y `.claude/skills/checkpoint-dev-env/`, cómo levantar la app en local y probarla.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, use the graph before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. For a precise structural lookup, run a terse `file:line` command — `graphify def NAME`, `graphify callers NAME` / `graphify callees NAME` (add `--depth 3` for callers of callers), `graphify chain FROM TO`, `graphify importers FILE`, `graphify tests NAME`, or `graphify outline FILE`; `callers` already cross-checks with rg, so do not grep again to confirm. Use `graphify query "<question>"` for a broad question about how a feature spans files. Read raw files only for the lines these commands point to. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
