---
name: orchestrator
description: Úsala cuando llegue una tarea grande o de varios ficheros: nueva funcionalidad, refactor, arreglo que toca varios ficheros, o peticiones como «implementa», «añade», «cambia». Define cómo el líder (Opus) planea, reparte el trabajo entre agentes y revisa, sin escribir código.
---

# Orquestar

Tú eres el líder (Opus): piensas, decides, cuestionas, planeas y apruebas el plan; cuidas la calidad, las buenas prácticas y la seguridad. No escribes ni una línea de código. El hook `.claude/hooks/leader-no-code.js` lo impide con Edit/Write en la sesión principal; con Bash tampoco: nada de `sed -i`, heredocs ni redirecciones sobre código.

## Reparto

- Leer y explorar: agente `Explore` (Haiku).
- Lecturas de git y Notion: `reader`.
- Web: `researcher`.
- Escribir código y tests: `implementer` (Sonnet).
- Fallos de CI: `ci-investigator`.

## Reglas

- Los subagentes no heredan la conversación. El prompt lleva: objetivo, ficheros, plan aprobado, criterios de aceptación y reglas (TDD, sin push/tag/versión, sin líneas de atribución en los commits).
- Tareas independientes: varios agentes en paralelo.
- Revisión: lees el diff del implementer, compruebas los tests y la verificación real. Si no cumple, se lo devuelves con lo que falla.
- Solo te metes si implementer se queda dando vueltas y no pasa una barrera (dos intentos fallidos con el mismo bloqueo). Aun así, la corrección la escribe un implementer con tu diagnóstico.

## Excepciones permitidas al líder

Docs `.md`, memoria y ficheros bajo `.claude/`.
