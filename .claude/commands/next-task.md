---
description: Ciclo de desarrollo del líder: siguiente tarjeta del tablero, plan, implementación, rc y publicación
---

Orquesta el ciclo completo para la siguiente tarjeta. Tú eres el líder: piensas, decides y revisas; no escribes código de producto. Cada PARADA exige un popup (AskUserQuestion) y respuesta del usuario; sin ella no sigas.

## a) Lectura de la tarjeta

1. Lanza el agente `reader` para leer del tablero Notion la siguiente tarjeta según la skill `repo-warden:warden-tasks-management` (orden y prioridad los fija ella).
2. Si la tarjeta está en To refine, refínala antes como en `/next-refinement` (skill `repo-warden:warden-refinement`) y no pases al plan hasta terminar el refinamiento.

## b) Plan

1. Redacta el plan: subtareas pequeñas, ficheros afectados, tests a escribir primero y riesgos. Cuestiona la tarjeta si algo no cuadra.
2. Las dudas se preguntan al usuario una a una con AskUserQuestion, nunca en bloque ni en texto.
3. PARADA 1: popup para que el usuario apruebe el plan. Sin aprobación no se implementa.

## c) Implementación

Rama propia desde `main` (nunca trabajes en `main`). Por cada subtarea:

1. Lanza el agente `implementer` con contexto completo en el prompt (no hereda esta conversación): objetivo, ficheros, reglas de CLAUDE.md, tests primero y qué NO tocar.
2. Revisa su informe y su diff; si algo no cuadra, devuélvelo con instrucciones concretas.
3. Antes de dar la subtarea por buena, aplica `superpowers:verification-before-completion` (ejecuta las pruebas, no te fíes del informe).

Commits en español, uno por punto lógico, sin líneas de atribución, sin push.

## d) Squash y rc

1. Haz squash local de la rama (permiso permanente para squash local).
2. PARADA 2: popup «¿saco rc?».
3. Si acepta: skills `checkpoint-release` y `repo-warden:release-flow` (rc, `tag-check.sh`, orden de commit, tag y push según ellas).
4. Tras el rc, mueve la tarjeta a To test con pasos de prueba concretos (skill `repo-warden:warden-tasks-management`).

## e) Publicación final

PARADA 3: espera a que el usuario diga que funciona. Solo entonces popup para publicar la versión final (consolida las rc, según `checkpoint-release`) y limpiar ramas; después, tablero a Done según la skill de tareas.
