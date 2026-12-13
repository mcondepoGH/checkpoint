---
description: Refinado del líder: siguiente tarjeta de To refine, preguntas una a una, tarjeta escrita con sus seis secciones y a To do
---

Refina la siguiente tarjeta del tablero hasta dejarla lista para `/next-task`. Tú eres el líder: preguntas, decides con el usuario y escribes la tarjeta; no tocas código del proyecto. Carga antes `repo-warden:warden-refinement` y `repo-warden:warden-tasks-management` y síguelas: aquí solo va el orden y lo que añade el líder.

## a) Lectura

1. Lanza `reader` para leer del tablero Notion la primera tarjeta por posición de To refine (o la que diga el usuario) entera: descripción, checklist, propiedades, relaciones y comentarios. Pídele un informe corto (≤300 palabras).
2. Si la tarea toca código, lanza `Explore` (solo lectura) para localizar los ficheros afectados y lo que ya existe; no leas el repositorio tú salvo uno o dos ficheros conocidos.

## b) Preguntas

1. Una duda por turno con AskUserQuestion, corta, con opciones y una recomendada. Nada que ya digan la tarjeta o el código.
2. La prioridad se pregunta SIEMPRE (High, Middle o Low con los criterios de `warden-refinement`); el tipo, si no es obvio.
3. Lo que no puedas comprobar va como «no verificado» o decisión abierta, nunca inventado.

## c) Propuestas (bloques largos en el chat, fuera del popup)

1. `## Estructura`: árbol ASCII con `[nuevo]`/`[modificado]` según `docs/structure.md`. Popup corto «¿lo aceptas?»; rehazlo hasta que sí.
2. `## Textos (hoy → propuesta)`: tabla si cambian textos visibles (en todos los idiomas de la app); si no, «Sin cambios de textos.».
3. Cambio de interfaz: maqueta en artefacto con 2 a 4 alternativas más la actual, pasos de cada una, coste y recomendación. La elegida es la especificación.
4. `## Subtareas con valor (en orden)` si es grande, y `## Pruebas (en orden)` como borrador con resultado esperado por paso.
5. `## Detalles técnicos`: lista corta con lo que necesita quien implementa (componentes, ficheros, claves, comandos, riesgos).

## d) Escritura y cierre

1. Descripción en lenguaje llano: la entiende a la primera alguien nuevo que no conoce el código (qué pasa hoy, qué cambia para quien usa la app, cuándo está hecho). Sin ficheros, funciones, claves ni siglas internas: eso va en `## Detalles técnicos`. Si leyendo solo la descripción no se sabe qué se va a hacer y para qué, reescríbela.
2. PARADA: popup con el resumen de lo decidido (tarjeta por título entre comillas) antes de escribir.
3. Escribe la tarjeta en Notion con las seis secciones, tipo, prioridad y relaciones, y muévela de To refine a To do (no pide más aprobación).
4. La posición no se fija desde la sesión: dile al usuario que la arrastre al final de su bloque de prioridad en To do.
5. Ideas sueltas de otras tarjetas que salgan al refinar: añádelas a esa tarjeta como idea sin refinar, sin moverla.
6. Propón `/clear` antes de la siguiente tarea (una tarea por sesión).
