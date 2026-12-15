---
description: Refinado del líder: siguiente tarjeta de To refine, preguntas una a una, tarjeta escrita con sus seis secciones y a To do
---

Refina la siguiente tarjeta del tablero hasta dejarla lista para `/next-task`. Tú eres el líder: preguntas, decides con el usuario y escribes la tarjeta; no tocas código del proyecto. Carga antes `repo-warden:warden-refinement` y `repo-warden:warden-tasks-management`: ellas fijan las reglas (proceso, prioridad, estructura, textos, maqueta, contenido de la tarjeta y paso a To do). Aquí solo va el orden y lo que añade el líder.

## a) Lectura

1. Lanza `reader` para leer del tablero Notion la primera tarjeta de To refine (o la que diga el usuario) entera, con informe corto (≤300 palabras).
2. Si toca código, lanza `Explore` (solo lectura) para localizar ficheros y lo existente; no leas el repositorio tú salvo uno o dos ficheros conocidos.

## b) Preguntas

Una a una con AskUserQuestion, según «Proceso» de `warden-refinement` (preguntas, tipo y prioridad, no inventar).

## c) Propuestas

En este orden y según la skill: `## Estructura` (sección «Estructura»: el árbol va en el `preview` del popup; sigue `docs/structure.md`), `## Textos (hoy → propuesta)` (en todos los idiomas de la app), maqueta si cambia la interfaz, `## Subtareas con valor (en orden)`, `## Pruebas (en orden)` y `## Detalles técnicos`.

## d) Escritura y cierre

1. Descripción y secciones según «Contenido de la tarjeta» de `warden-tasks-management`.
2. PARADA: popup con el resumen de lo decidido antes de escribir.
3. Escribe la tarjeta en Notion y muévela de To refine a To do según «Cierre del refinado» de `warden-refinement`.
4. La posición no se fija desde la sesión: dile al usuario que la arrastre al final de su bloque de prioridad en To do.
5. Ideas sueltas de otras tarjetas: añádelas a esa tarjeta como idea sin refinar, sin moverla.
6. Propón `/clear` antes de la siguiente tarea (una tarea por sesión).
