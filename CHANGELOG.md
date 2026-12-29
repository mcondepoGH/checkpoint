# Cambios

## 2.17.0 (2026-12-29)

Consolida las versiones preliminares 2.17.0-rc.1, 2.17.0-rc.2 y 2.17.0-rc.3. El cliente sigue en 0.4.3 y el plugin de la Deck en 1.7.7.

### Seguridad

- Docker: la imagen ya no incluye `pip` ni `setuptools`, que Checkpoint no usa una vez instalado (CVE-2025-47273).
- Desarrollo: `cross-spawn` sube a 7.1.2 (GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh y GHSA-w3gc-668g-rf8f). Solo se usa al desarrollar; no llega a la aplicación ni al plugin.

## 2.17.0-rc.3 (2026-12-29)

Versión preliminar. El cliente sigue en 0.4.3 y el plugin de la Deck en 1.7.7.

### Seguridad

- Docker: la imagen ya no incluye `pip` ni `setuptools`, que Checkpoint no usa una vez instalado (CVE-2025-47273).
- Desarrollo: `cross-spawn` sube a 7.1.2 (GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh y GHSA-w3gc-668g-rf8f). Solo se usa al desarrollar; no llega a la aplicación ni al plugin.

## 2.17.0-rc.2 (2026-12-24)

Versión preliminar. El cliente sigue en 0.4.3 y el plugin de la Deck en 1.7.7.

### Cambios

- Copias en la nube: se retira la función, que solo llegó a la versión preliminar 2.17.0-rc.1. Las copias del hub siguen igual. Lo que ya se subió a tu servicio S3 no se borra: si no lo quieres, bórralo allí y revoca la clave que usaba Checkpoint. En el hub puedes borrar `cloud.json` (junto a `config.yaml`) y la carpeta `cloud` de los datos; si se quedan, no molestan.

## 2.17.0-rc.1 (2026-12-24)

Versión preliminar. El cliente sigue en 0.4.3 y el plugin de la Deck en 1.7.7.

### Mejoras

- Copias en la nube: en Configuración, la pestaña nueva «Copias en la nube» guarda además cada versión y la partida actual de cada juego en un servicio compatible con S3 (Backblaze B2, Cloudflare R2, MinIO…). Es opcional y está apagada por defecto; si la nube falla, las sincronizaciones siguen igual. Las copias se suben sin cifrado propio: usa un contenedor privado.
- Copias en la nube: la pestaña muestra lo que falta por subir y los errores, y se puede reintentar al momento.
- Copias en la nube: al borrar una copia del hub se elige si se borra también de la nube (por defecto) o se conserva.
- Copias en la nube: «Recuperar de la nube» descarga las copias que faltan en el hub, también en un hub nuevo, sin borrar ni sustituir ninguna. Llegan a Versiones y las partidas en uso no cambian.

## 2.16.0 (2026-12-23)

Consolida las versiones preliminares 2.16.0-rc.1 y 2.16.0-rc.2. El cliente sigue en 0.4.3 y el plugin de la Deck en 1.7.7.

### Mejoras

- Lanzadores: la pestaña «Otros» sustituye a la de Playnite. Sirve para cualquier lanzador que pueda ejecutar algo antes de abrir el juego (y, con el cliente, también al cerrarlo), en Windows y en Linux.
- Lanzadores: en un equipo Windows sin el cliente de Checkpoint, la pestaña de Steam avisa de que hace falta instalarlo, en vez de mostrar una orden que allí no funciona.

### Correcciones

- Web: al cargar, cambiar de pestaña o abrir una vista ya no aparece un «no hay nada» antes del contenido. Los mensajes de vacío solo salen cuando el servidor ha confirmado que no hay datos.
- Web: al abrir, la aplicación aparece de una vez: directamente el acceso, o los juegos con su estado. «Cargando…» solo sale si el servidor tarda más de 3 segundos.
- Web: la invitación a activar las notificaciones aparece a la vez que la aplicación, sin empujar el contenido.
- Lanzadores: al generar o quitar la API key, las órdenes dejan de mostrar la anterior al momento.
- Web: al volver a una vista ya visitada se ven al momento los últimos datos y se actualizan por detrás. Dentro de una vista, «Cargando…» solo aparece si la espera pasa de 1 segundo, y Ajustes y Versiones se descargan por adelantado.
- Web: si una carga falla se ve el error (antes, algunas pantallas se quedaban mudas o mostraban valores que no eran los guardados), y con la sesión caducada se vuelve a la pantalla de acceso.

## 2.16.0-rc.2 (2026-12-23)

Versión preliminar. El cliente sigue en 0.4.3 y el plugin de la Deck en 1.7.7.

### Correcciones

- Web: al cargar, cambiar de pestaña o abrir una vista ya no aparece un «no hay nada» antes del contenido. Los mensajes de vacío solo salen cuando el servidor ha confirmado que no hay datos.
- Web: al abrir, la aplicación aparece de una vez: directamente el acceso, o los juegos con su estado. «Cargando…» solo sale si el servidor tarda más de 3 segundos.
- Web: la invitación a activar las notificaciones aparece a la vez que la aplicación, sin empujar el contenido.
- Lanzadores: al generar o quitar la API key, las órdenes dejan de mostrar la anterior al momento.
- Web: al volver a una vista ya visitada se ven al momento los últimos datos y se actualizan por detrás. Dentro de una vista, «Cargando…» solo aparece si la espera pasa de 1 segundo, y Ajustes y Versiones se descargan por adelantado.
- Web: si una carga falla se ve el error (antes, algunas pantallas se quedaban mudas o mostraban valores que no eran los guardados), y con la sesión caducada se vuelve a la pantalla de acceso.

## 2.16.0-rc.1 (2026-12-23)

Versión preliminar. El cliente sigue en 0.4.3 y el plugin de la Deck en 1.7.7.

### Mejoras

- Lanzadores: la pestaña «Otros» sustituye a la de Playnite. Sirve para cualquier lanzador que pueda ejecutar algo antes de abrir el juego (y, con el cliente, también al cerrarlo), en Windows y en Linux.
- Lanzadores: en un equipo Windows sin el cliente de Checkpoint, la pestaña de Steam avisa de que hace falta instalarlo, en vez de mostrar una orden que allí no funciona.

## 2.15.1 (2026-12-22)

Consolida las versiones preliminares 2.15.1-rc.1, 2.15.1-rc.2, 2.15.1-rc.3 y 2.15.1-rc.4. El cliente pasa a 0.4.3 y el plugin de la Deck a 1.7.7.

### Mejoras

- Web: todos los textos usan una única escala de tamaños y solo dos grosores, normal y negrita. El texto normal es algo más fino que antes.
- Sincronización por SSH: se abre una sola conexión por dispositivo y se aprovecha para todos los pasos, en vez de abrir una nueva en cada uno. Si no se puede compartir, funciona como antes.
- Cliente: vigilar los programas abiertos gasta mucho menos procesador.
- Docker: la comprobación de salud del contenedor ya no arranca Python cada vez.
- El hub arranca antes y usa menos memoria: la parte de los avisos del navegador solo se carga al enviar uno.

### Correcciones

- La imagen Docker vuelve a incluir en cada versión los últimos parches de seguridad del sistema.
- Plugin de la Deck: el registro ya no apunta como de Checkpoint los fallos de interfaz de otros plugins (SteamGridDB, AutoFlatpaks…).

## 2.15.1-rc.4 (2026-12-22)

Versión preliminar. El cliente pasa a 0.4.3-rc.1 y el plugin de la Deck sigue en 1.7.7-rc.1.

### Mejoras

- Sincronización por SSH: se abre una sola conexión por dispositivo y se aprovecha para todos los pasos, en vez de abrir una nueva en cada uno. Si no se puede compartir, funciona como antes.
- Cliente: vigilar los programas abiertos gasta mucho menos procesador.
- Docker: la comprobación de salud del contenedor ya no arranca Python cada vez.
- El hub arranca antes y usa menos memoria: la parte de los avisos del navegador solo se carga al enviar uno.

## 2.15.1-rc.3 (2026-12-22)

Versión preliminar. El cliente sigue en 0.4.2 y el plugin de la Deck en 1.7.7-rc.1.

### Correcciones

- La imagen Docker vuelve a incluir en cada versión los últimos parches de seguridad del sistema.

## 2.15.1-rc.2 (2026-12-22)

Versión preliminar. El cliente sigue en 0.4.2 y el plugin de la Deck en 1.7.7-rc.1.

### Mejoras

- Web: todos los textos usan una única escala de tamaños y solo dos grosores, normal y negrita. El texto normal es algo más fino que antes.

## 2.15.1-rc.1 (2026-12-17)

Versión preliminar. El cliente sigue en 0.4.2 y el plugin de la Deck pasa a 1.7.7-rc.1.

### Correcciones

- Plugin de la Deck: el registro ya no apunta como de Checkpoint los fallos de interfaz de otros plugins (SteamGridDB, AutoFlatpaks…).

## 2.15.0 (2026-12-17)

Consolida la versión preliminar 2.15.0-rc.1. El cliente sigue en 0.4.2 y el plugin de la Deck en 1.7.6.

### Mejoras

- Ajustes generales: nueva tarjeta «Vigilancia de cierre» para cambiar desde el panel cada cuánto se comprueba por SSH si el juego sigue abierto, la espera antes del checkpoint y la espera si nunca se ve el juego. Lo guardado manda; un campo vacío usa la variable de entorno o el valor de fábrica. Los cambios valen desde el próximo lanzamiento.
- Margen de sondeos fallidos: un corte suelto de SSH ya no da el juego por cerrado. Se ajusta en la misma tarjeta o con la nueva variable `CHECKPOINT_HOOK_MISSES` (por defecto 1, como hasta ahora); si el dispositivo responde y el juego no está, se cierra al momento.
- La vista previa de cambios de la configuración muestra también los tiempos de vigilancia.

## 2.15.0-rc.1 (2026-12-16)

Versión preliminar. El cliente sigue en 0.4.2 y el plugin de la Deck en 1.7.6.

### Mejoras

- Ajustes generales: nueva tarjeta «Vigilancia de cierre» para cambiar desde el panel cada cuánto se comprueba por SSH si el juego sigue abierto, la espera antes del checkpoint y la espera si nunca se ve el juego. Lo guardado manda; un campo vacío usa la variable de entorno o el valor de fábrica. Los cambios valen desde el próximo lanzamiento.
- Margen de sondeos fallidos: un corte suelto de SSH ya no da el juego por cerrado. Se ajusta en la misma tarjeta o con la nueva variable `CHECKPOINT_HOOK_MISSES` (por defecto 1, como hasta ahora); si el dispositivo responde y el juego no está, se cierra al momento.
- La vista previa de cambios de la configuración muestra también los tiempos de vigilancia.

## 2.14.5 (2026-12-16)

Consolida las versiones preliminares 2.14.5-rc.1 y 2.14.5-rc.2. El cliente sigue en 0.4.2 y el plugin de la Deck pasa a 1.7.6.

### Mejoras

- Plugin de la Deck: tamaños de letra coherentes en todo el panel (título, subtítulo, texto, ayuda, etiqueta y código), con solo dos grosores.
- Plugin de la Deck: el contador de las pestañas va junto a su nombre, y las pestañas bloqueadas se leen bien y llevan un candado con «Disponible al vincular la Deck».
- Plugin de la Deck: el error de un juego sale una sola vez, en su tarjeta, y la última sincronización ocupa una línea.
- Plugin de la Deck: el código de emparejamiento cabe en una línea.

### Correcciones

- Plugin de la Deck: «Probar conexión» ya no se queda en «Comprobando…» si la prueba falla.
- Plugin de la Deck: los textos del panel ya no parten palabras por cualquier letra (salía «f icheros» o «sug eridas»); solo se cortan direcciones y rutas que no caben.

### Desarrollo

- Banco de pruebas visual del panel de la Deck: se ve en el navegador del PC con datos inventados y situaciones preparadas, sin Deck. Solo para desarrollo: no entra en la imagen ni en el plugin.

## 2.14.5-rc.2 (2026-12-15)

Versión preliminar. El cliente sigue en 0.4.2; el plugin de la Deck pasa a 1.7.6-rc.2.

### Mejoras

- Plugin de la Deck: tamaños de letra coherentes en todo el panel (título, subtítulo, texto, ayuda, etiqueta y código), con solo dos grosores.
- Plugin de la Deck: el contador de las pestañas va junto a su nombre, y las pestañas bloqueadas se leen bien y llevan un candado con «Disponible al vincular la Deck».
- Plugin de la Deck: el error de un juego sale una sola vez, en su tarjeta, y la última sincronización ocupa una línea.
- Plugin de la Deck: el código de emparejamiento cabe en una línea.

### Correcciones

- Plugin de la Deck: «Probar conexión» ya no se queda en «Comprobando…» si la prueba falla.

## 2.14.5-rc.1 (2026-12-15)

Versión preliminar. El cliente sigue en 0.4.2; el plugin de la Deck pasa a 1.7.6-rc.1.

### Correcciones

- Plugin de la Deck: los textos del panel ya no parten palabras por cualquier letra (salía «f icheros» o «sug eridas»); solo se cortan direcciones y rutas que no caben.

### Desarrollo

- Banco de pruebas visual del panel de la Deck: se ve en el navegador del PC con datos inventados y situaciones preparadas, sin Deck. Solo para desarrollo: no entra en la imagen ni en el plugin.

## 2.14.4 (2026-12-15)

Consolida las versiones preliminares 2.14.4-rc.1 y 2.14.4-rc.2. El cliente pasa a 0.4.2 y el plugin de la Deck a 1.7.5.

### Mejoras

- El plugin de la Deck gasta menos batería: con el panel abierto se actualiza con un solo reloj en lugar de varios, y la vigilancia de juegos de Lutris abiertos en modo escritorio solo funciona si hay algún juego de Lutris añadido a Steam.
- El cliente de PC gasta menos en reposo: el vigilante ya no revisa los programas abiertos cada 2 s si ningún juego lo necesita (sin juegos que vigilar, o solo juegos de Steam en Windows, que se detectan por el registro).

## 2.14.4-rc.2 (2026-12-14)

Versión preliminar. El cliente pasa a 0.4.2-rc.1; el plugin de la Deck sigue en 1.7.5-rc.1.

### Mejoras

- El cliente de PC gasta menos en reposo: el vigilante ya no revisa los programas abiertos cada 2 s si ningún juego lo necesita (sin juegos que vigilar, o solo juegos de Steam en Windows, que se detectan por el registro).

## 2.14.4-rc.1 (2026-12-14)

Versión preliminar. El cliente sigue en 0.4.1; el plugin de la Deck pasa a 1.7.5-rc.1.

### Mejoras

- El plugin de la Deck gasta menos batería: con el panel abierto se actualiza con un solo reloj en lugar de varios, y la vigilancia de juegos de Lutris abiertos en modo escritorio solo funciona si hay algún juego de Lutris añadido a Steam.

## 2.14.3 (2026-12-14)

Consolida las versiones preliminares 2.14.3-rc.1 y 2.14.3-rc.2. El cliente sigue en 0.4.1 y el plugin de la Deck en 1.7.4.

### Mejoras

- La web del hub abre más rápido: Ajustes y Versiones se descargan solo al entrar en ellas (puede verse «Cargando…» un instante), y lo que se descarga al abrir baja de 455 538 B a 356 508 B. Las pruebas automáticas vigilan también ese tamaño, con su propio límite.
- El hub borra los registros de sincronización de más de 30 días: la carpeta de registros ya no crece sin límite.
- Subir una partida desde un dispositivo es más rápido: el hub comprueba cada fichero una sola vez en lugar de volver a leerlos todos al terminar.
- La pantalla de versiones carga más rápido: el hub usa el tamaño y la fecha de los ficheros en lugar de leerlos enteros.
- Tener muchas pestañas abiertas con la página Sync ya no puede dejar al hub sin capacidad para atender otras peticiones.
- Restaurar una versión copia los datos una sola vez en lugar de dos.

## 2.14.3-rc.2 (2026-12-14)

Versión preliminar. El cliente sigue en 0.4.1 y el plugin de la Deck en 1.7.4.

### Mejoras

- La web del hub abre más rápido: Ajustes y Versiones se descargan solo al entrar en ellas (puede verse «Cargando…» un instante), y lo que se descarga al abrir baja de 455 538 B a 356 508 B.
- Las pruebas automáticas vigilan también el tamaño de lo que se descarga al abrir la web, con su propio límite.

## 2.14.3-rc.1 (2026-12-14)

Versión preliminar. El cliente sigue en 0.4.1 y el plugin de la Deck en 1.7.4.

### Mejoras

- El hub borra los registros de sincronización de más de 30 días: la carpeta de registros ya no crece sin límite.
- Subir una partida desde un dispositivo es más rápido: el hub comprueba cada fichero una sola vez en lugar de volver a leerlos todos al terminar.
- La pantalla de versiones carga más rápido: el hub usa el tamaño y la fecha de los ficheros en lugar de leerlos enteros.
- Tener muchas pestañas abiertas con la página Sync ya no puede dejar al hub sin capacidad para atender otras peticiones.
- Restaurar una versión copia los datos una sola vez en lugar de dos.

## 2.14.2 (2026-12-14)

Consolida las versiones preliminares 2.14.2-rc.1 y 2.14.2-rc.2. Incluye el cliente 0.4.1. El plugin de la Deck sigue en 1.7.4.

### Arreglos

- Vincular un equipo con un hub lento (p. ej. un NAS) ya no acaba en «La solicitud caducó»: si la respuesta con la clave tarda y el cliente repite la consulta, el hub le da la misma clave, sin dejar dispositivos sin dueño. Aceptar una solicitud ya no bloquea las demás consultas mientras se guarda la configuración.
- Cliente 0.4.1: `checkpoint-client link` sobre un equipo ya vinculado comprueba con el hub la clave guardada; si ya no vale, vincula de nuevo sin pedir `--force`, y si vale, lo dice y termina sin error.
- Instalador de Windows: al reinstalar ya no avisa «No se pudo vincular con el hub» por una vinculación anterior; si no se puede vincular, la consola muestra el motivo y espera a que se pulse Intro, y ya no pregunta por el arranque automático.

## 2.14.2-rc.2 (2026-12-14)

Versión preliminar. Incluye el cliente 0.4.1-rc.2. El plugin de la Deck sigue en 1.7.4.

### Arreglos

- Vincular un equipo con un hub lento (p. ej. un NAS) ya no acaba en «La solicitud caducó»: si la respuesta con la clave tarda y el cliente repite la consulta, el hub le da la misma clave en vez de borrarla y devolver un error, y ya no deja dispositivos sin dueño ni crea uno nuevo por cada intento. Aceptar una solicitud tampoco bloquea ya las demás consultas mientras se guarda la configuración. Con el registro en nivel de depuración se anota cuánto tarda cada paso lento (copia de seguridad, guardado, cifrado de la clave).
- El instalador de Windows deja ver el motivo cuando no se puede vincular con el hub (la consola espera a que se pulse Intro) y ya no pregunta por el arranque automático: lo instala él.

## 2.14.2-rc.1 (2026-12-14)

Versión preliminar. Incluye el cliente 0.4.1-rc.1. El plugin de la Deck sigue en 1.7.4.

### Arreglos

- Cliente 0.4.1-rc.1: `checkpoint-client link` sobre un equipo ya vinculado comprueba con el hub la clave guardada. Si el hub la rechaza (clave revocada o regenerada, o dispositivo borrado o sin clave), vincula de nuevo sin pedir `--force`; si vale, lo dice y termina sin error. Al reinstalar en Windows con la casilla de vincular marcada, el instalador ya no avisa «No se pudo vincular con el hub» por una vinculación anterior.

## 2.14.1 (2026-12-13)

Incluye el plugin de la Deck 1.7.4. El cliente sigue en 0.4.0.

### Arreglos

- Sincronización local: una carpeta sin permiso de lectura ya no se toma por inexistente con Python 3.15; el error de permisos llega a quien sincroniza.

### Cambios

- Build reproducible: las pruebas automáticas, la imagen y los instaladores usan las mismas versiones de Python (3.15) y Node (26), leídas de `.python-version` y `.nvmrc`.
- Imagen Docker: bases fijadas por digest, comprobación de salud (`HEALTHCHECK`) y `.dockerignore` que deja fuera pruebas y documentación.
- Instalador de Windows: el hub empaquetado con Python 3.15 incluye `python3t.dll`, que necesita `cryptography`.

## 2.14.0 (2026-12-13)

Consolida las versiones preliminares 2.14.0-rc.1 y 2.14.0-rc.2. Incluye el cliente 0.4.0 y el plugin de la Deck 1.7.3.

### Novedades

- Linux: el cliente y el hub reconocen el juego de Steam o de Lutris abierto sin que el juego tenga `process` (Steam por su appid; Lutris por su prefijo de Wine, que contiene la ruta de guardado). El hub incluye `checkpoint_core` en todas sus instalaciones (Docker, tar de Linux, instalador de Windows).
- Windows: el cliente y el hub reconocen el juego de Steam abierto sin que el juego tenga `process`, por el `RunningAppID` de Steam en el registro. Por SSH tiene que ser el mismo usuario de Windows que juega.

### Arreglos

- Registros: las claves `ck_`/`ckd_` pegadas a otro texto con guion bajo (`x_ckd_abc`) también se ocultan, sin tocar palabras como `check_game`.
- Versiones: una versión con un salto de línea al final ya no se da por válida.
- Manifiesto: el progreso llega al total aunque se salte un fichero que no es regular.
- Cliente 0.4.0: `games --check` devuelve error aunque otro juego esté en conflicto, igual que `sync --all`.

### Cambios

- Clave SSH: la ayuda por sistema y distribución usa las pestañas comunes de la web (navegables con teclado y con nombre accesible).

## 2.14.0-rc.2 (2026-12-11)

Versión preliminar. Incluye el cliente 0.4.0-rc.2 y el plugin de la Deck 1.7.3-rc.2.

### Novedades

- Windows: el cliente y el hub reconocen el juego de Steam abierto sin que el juego tenga `process`, por el `RunningAppID` de Steam en el registro. Por SSH tiene que ser el mismo usuario de Windows que juega.

## 2.14.0-rc.1 (2026-12-11)

Versión preliminar. Incluye el cliente 0.4.0-rc.1 y el plugin de la Deck 1.7.3-rc.1.

### Novedades

- Linux: el cliente y el hub reconocen el juego de Steam o de Lutris abierto sin que el juego tenga `process` (Steam por su appid; Lutris por su prefijo de Wine, que contiene la ruta de guardado). El hub incluye `checkpoint_core` en todas sus instalaciones (Docker, tar de Linux, instalador de Windows).

## 2.13.1 (2026-12-11)

Incluye el cliente 0.3.1 y el plugin de la Deck 1.7.2.

### Arreglos

- Cliente Linux, cliente Windows y plugin de la Deck: las carpetas personales (`Documents`, `Desktop`, `Downloads`, `Music`, `Pictures`, `Videos`; en Linux también `Templates`, `Public` y los nombres de `~/.config/user-dirs.dirs`; en Windows `Saved Games`) y sus padres ya no se aceptan como carpeta de un juego: una descarga del hub la sustituiría entera. Sus subcarpetas sí.

## 2.13.0 (2026-12-11)

Consolida la versión preliminar 2.13.0-rc.1. Incluye el cliente Linux 0.3.0. El plugin de la Deck no cambia (1.7.1).

### Novedades

- Biblioteca: «Añadir dispositivo» con vinculación por un comando de una línea (`checkpoint-client link <URL> --token <token>`) o por SSH o carpeta local.
- Hub: tokens de vinculación de un solo uso con canje público; solo se guarda el hash del token.
- Cliente Linux 0.3.0: `link --token` vincula sin código de 6 dígitos y deja instalado el arranque automático.

## 2.13.0-rc.1 (2026-12-11)

Incluye el cliente Linux 0.3.0-rc.1. El plugin de la Deck no cambia (1.7.1).

### Novedades

- Biblioteca: «Añadir dispositivo» abre un diálogo con dos opciones. «Equipo con el cliente» genera un comando de una línea (`checkpoint-client link <URL> --token <token>`) con botón Copiar, cuenta atrás de 10 minutos y estado en vivo; cancelar revoca el token. «SSH o carpeta local» abre la tarjeta de siempre.
- Hub: tokens de vinculación de un solo uso (`POST/GET/DELETE /api/pairing/pending/tokens`, con sesión) y canje público (`POST /api/pairing/redeem`, cabecera `X-Pairing-Token`). Solo se guarda el hash del token; un token inválido responde igual que uno caducado y cuenta para el bloqueo por IP.
- Cliente Linux 0.3.0-rc.1: `link --token` vincula sin código de 6 dígitos y deja instalado el arranque automático (systemd --user o Tarea Programada); `--no-install` lo evita; `link` sin token pregunta `[S/n]` en una terminal interactiva.

## 2.12.3 (2026-12-10)

Consolida la versión preliminar 2.12.3-rc.1. Incluye el cliente Linux 0.2.3 y el plugin de la Deck 1.7.1.

### Cambios

- Cliente Linux y plugin de la Deck: la validación de rutas, el manifiesto del hub, los ficheros y la clave de dispositivo vienen de una sola fuente común (`checkpoint-core`); el plugin conserva la protección de las raíces y bibliotecas de Steam.

### Correcciones

- Cliente Linux 0.2.3: `checkpoint sync` ya no acepta `~/homebrew` como carpeta del juego, igual que el plugin de la Deck.

## 2.12.3-rc.1 (2026-12-10)

Incluye el cliente Linux 0.2.3 y el plugin de la Deck 1.7.1-rc.1.

### Cambios

- Cliente Linux y plugin de la Deck: la validación de rutas, el manifiesto del hub, los ficheros y la clave de dispositivo vienen de una sola fuente común (`checkpoint-core`); el plugin conserva la protección de las raíces y bibliotecas de Steam.

### Correcciones

- Cliente Linux 0.2.3: `checkpoint sync` ya no acepta `~/homebrew` como carpeta del juego, igual que el plugin de la Deck.

## 2.12.2 (2026-12-10)

Consolida la versión preliminar 2.12.2-rc.1. Incluye el cliente Linux 0.2.2.

### Correcciones

- Sincronizar: un cuerpo que no es JSON válido en `POST /api/sync/{juego}` da ahora un error 400 («el cuerpo no es un JSON válido») en vez de tomarse por vacío; antes, una simulación (`dry_run`) con el cuerpo roto sincronizaba de verdad.
- Versiones: la copia de una versión del hub (al subir un ganador y al restaurar) se hace en una carpeta temporal y solo aparece al terminar. Si la copia falla (disco lleno, permisos), ya no queda una versión a medias en la lista ni se toca el hub.
- Cliente Linux 0.2.2: `checkpoint run` espera a que el juego se cierre antes de la sincronización final cuando el lanzador sale antes que el juego, y `checkpoint watch` arranca aunque el hub esté caído y carga los juegos en cuanto vuelve.

## 2.12.2-rc.1 (2026-12-10)

Incluye el cliente Linux 0.2.2.

### Correcciones

- Sincronizar: un cuerpo que no es JSON válido en `POST /api/sync/{juego}` da ahora un error 400 («el cuerpo no es un JSON válido») en vez de tomarse por vacío; antes, una simulación (`dry_run`) con el cuerpo roto sincronizaba de verdad.
- Versiones: la copia de una versión del hub (al subir un ganador y al restaurar) se hace en una carpeta temporal y solo aparece al terminar. Si la copia falla (disco lleno, permisos), ya no queda una versión a medias en la lista ni se toca el hub.
- Cliente Linux 0.2.2: `checkpoint run` espera a que el juego se cierre antes de la sincronización final cuando el lanzador sale antes que el juego, y `checkpoint watch` arranca aunque el hub esté caído y carga los juegos en cuanto vuelve.

## 2.12.1 (2026-12-07)

Consolida la versión preliminar 2.12.1-rc.1.

### Correcciones

- Notificaciones: el estado de los avisos va ahora por juego y dispositivo. Dos dispositivos del mismo juego ya no se pisan (un fallo en uno y un éxito en otro daban avisos de error y recuperación alternos) y el aviso muestra «Juego (Dispositivo)».
- Las subidas de ficheros en paralelo de un mismo juego respetan el tope de espacio de staging (antes cada una lo comprobaba por separado y juntas lo superaban).
- Los guardados de configuración (alta y unión de juegos, biblioteca, aceptar, activar y emparejamiento) reintentan de forma uniforme si el fichero cambia a la vez.
- La lectura de cuerpos con límite de tamaño es ahora la misma en toda la aplicación.
- Actualización con un clic detrás de un proxy (p. ej. Caddy): la página espera a que el hub vuelva en vez de recargar con el error 502 del proxy.
- Sincronizar: el diálogo de conflicto ya no se queda con los botones desactivados si falla el lanzamiento de la resolución.
- Versiones: al cambiar rápido de juego ya no aparece la lista del juego anterior.
- «Salir» cierra la sesión en la web aunque falle la petición al servidor.

## 2.12.1-rc.1 (2026-12-07)

### Correcciones

- Notificaciones: el estado de los avisos va ahora por juego y dispositivo. Dos dispositivos del mismo juego ya no se pisan (un fallo en uno y un éxito en otro daban avisos de error y recuperación alternos) y el aviso muestra «Juego (Dispositivo)».
- Las subidas de ficheros en paralelo de un mismo juego respetan el tope de espacio de staging (antes cada una lo comprobaba por separado y juntas lo superaban).
- Los guardados de configuración (alta y unión de juegos, biblioteca, aceptar, activar y emparejamiento) reintentan de forma uniforme si el fichero cambia a la vez.
- La lectura de cuerpos con límite de tamaño es ahora la misma en toda la aplicación.

## 2.12.0 (2026-12-06)

Consolida las versiones preliminares 2.12.0-rc.1, 2.12.0-rc.2, 2.12.0-rc.3 y 2.12.0-rc.4.

### Novedades

- Notificaciones Web Push desde la propia web, sin instalar ninguna app (Configuración › Notificaciones; «Avisos» en móvil): cada dispositivo se activa por su cuenta, los eventos (error, conflicto, cancelada, parcial, recuperación) son comunes, hay lista de dispositivos con «Quitar» y botón «Enviar prueba». Solo avisa al cambiar de estado cada juego y agrupa varios juegos en un aviso. Requiere https (en iPhone/iPad, desde la pantalla de inicio, iOS 16.4+). Al abrir Checkpoint en un dispositivo sin notificaciones aparece una barra para activarlas con un toque.

### Correcciones

- El icono de Checkpoint aparece al añadirlo a la pantalla de inicio del iPhone/iPad aunque el https use una CA interna (por ejemplo `tls internal` de Caddy).

## 2.12.0-rc.4 (2026-12-06)

### Correcciones

- El icono de Checkpoint aparece al añadirlo a la pantalla de inicio del iPhone/iPad aunque el https use una CA interna (por ejemplo `tls internal` de Caddy).

## 2.12.0-rc.3 (2026-12-06)

### Cambios

- Al abrir Checkpoint en un dispositivo sin notificaciones aparece una barra para activarlas con un toque («Ahora no» la oculta en ese dispositivo).

## 2.12.0-rc.2 (2026-12-06)

### Cambios

- Las notificaciones usan Web Push en lugar del webhook de la 2.12.0-rc.1 (Configuración › Notificaciones; «Avisos» en móvil): cada dispositivo se activa por su cuenta con «Activar en este dispositivo», hay una lista de dispositivos con «Quitar» y un botón «Enviar prueba». No hace falta ninguna app ni servicio extra. Requiere abrir Checkpoint por https (en iPhone, desde la pantalla de inicio). La URL del webhook guardada se descarta; los dispositivos se guardan en `DATA_DIR/notifications.json` y la clave VAPID en `DATA_DIR/vapid_private.pem` (ambos con permisos 0600).

## 2.12.0-rc.1 (2026-12-06)

### Novedades

- Avisos por webhook (Configuración › Notificaciones; «Avisos» en móvil): Checkpoint avisa cuando una sincronización falla (error, conflicto, cancelada o parcial, también en el cierre automático) y cuando vuelve a funcionar. Solo avisa al cambiar el estado de cada juego, no en cada fallo repetido; los juegos omitidos no avisan. Formato JSON genérico (Gotify, Apprise, Discord) o ntfy, filtro de eventos, botón «Enviar prueba» y último resultado del envío. La URL del webhook se guarda en `DATA_DIR/notifications.json` (permisos 0600) y nunca se muestra entera ni sale en los logs.

## 2.11.0 (2026-12-06)

### Novedades

- Papelera (Ajustes generales › Papelera): ahora es una tabla con juego, tipo (versión guardada, dispositivo desconocido o juego fuera de la configuración), versiones con su rango de fechas, tamaño y fecha de borrado definitivo con cuenta atrás (en color de aviso a 7 días o menos). En pantallas estrechas cada fila se muestra como una tarjeta.

## 2.10.1 (2026-12-03)

Consolida las versiones preliminares 2.10.1-rc.1, 2.10.1-rc.2, 2.10.1-rc.3 y 2.10.1-rc.4.

### Novedades

- Versiones: cada versión guardada lleva una X roja para mandarla a la papelera con aviso de confirmación; se recupera desde Ajustes generales › Papelera hasta que caduca (`CHECKPOINT_TRASH_TTL_DAYS`, 30 días por defecto). Nuevo endpoint `DELETE /api/versions/{game}/{version}`; `GET /api/versions/{game}/limit` devuelve también `trash_ttl_days`.
- Plugin de la Deck 1.7.0: juegos de Lutris abiertos fuera de Steam en modo escritorio.

### Cambios

- Frontend reestructurado por módulos («react-modular») y backend por módulos (core, shared, modules) con import-linter, sin cambios de comportamiento.

### Arreglos

- Papelera: recuperar una versión ya no la borra al aplicar el límite, da conflicto si la versión ya existe y se actualiza al abrir Ajustes generales sin recargar.
- Nombres de versión validados de forma estricta; las carpetas de versión vacías no cuentan para el límite.
- Test intermitente del cierre del hook (escritura no atómica de la configuración en el test).

## 2.10.1-rc.4 (2026-12-03)

### Novedades

- Versiones: cada versión guardada lleva una X roja para mandarla a la papelera, con aviso de confirmación (la tarjeta «Actual» no la lleva). Va con todos sus orígenes y se recupera desde Ajustes generales › Papelera hasta que caduca (`CHECKPOINT_TRASH_TTL_DAYS`, 30 días por defecto). Nuevo endpoint `DELETE /api/versions/{game}/{version}`; `GET /api/versions/{game}/limit` devuelve también `trash_ttl_days`.

### Arreglos

- Papelera: recuperar una versión ya no la borra al aplicar el límite de versiones, devuelve un conflicto si la versión ya existe en lugar de mezclarlas y se actualiza al abrir Ajustes generales sin recargar la página.
- Nombres de versión validados de forma estricta (solo dígitos ASCII y sin salto de línea final); las carpetas de versión vacías no cuentan para el límite.

## 2.10.1-rc.3 (2026-12-02)

### Novedades

- Plugin de la Deck 1.7.0-rc.1: juegos de Lutris abiertos fuera de Steam en modo escritorio (ver el CHANGELOG del plugin). Pendiente de probar en una Deck real.

## 2.10.1-rc.2 (2026-12-01)

### Cambios

- Backend reorganizado por módulos (core, shared, modules) con import-linter; sin cambios de comportamiento.

## 2.10.1-rc.1 (2026-12-01)

### Cambios

- Frontend reestructurado en `app/`, `modules/<módulo>/` y `shared/` (estructura «react-modular»), sin cambios de comportamiento, de textos ni visuales: cada módulo expone su API por `index.js`, los tests y los estilos van junto a su componente y `test/architecture.test.mjs` vigila las reglas. Los catálogos de idioma pasan a `frontend/src/shared/locales/`.

## 2.10.0 (2026-12-01)

Consolida las versiones preliminares 2.9.1-rc.1 y 2.10.0-rc.1.

### Novedades

- Ajustes reordenados. «Versiones guardadas» es el primer bloque de Ajustes generales, con su propio botón Guardar (guarda solo el límite y no toca lo que tengas sin guardar en Biblioteca). La clave SSH pasa de Biblioteca a Lanzadores como «Conexión SSH», siempre visible, con los 3 pasos a la vista y los comandos por sistema en «Ver comandos por sistema».
- Lanzadores: el selector de dispositivo muestra el tipo (SSH, Local, Cliente…) dentro, a la derecha del nombre, y se maneja con teclado. Se quita «Último aviso»: los avisos de los lanzadores están en el registro de Ajustes generales, con un enlace directo. El endpoint `GET /api/games/{game}/hook-status` sigue disponible.

### Arreglos

- La poda de versiones respeta el límite en todos los caminos: sincronización parcial, juego ya sincronizado, reubicar datos huérfanos, restaurar de la papelera y guardar o restaurar la configuración (bajar el límite se aplica al momento). Si borrar una versión falla, se intenta con la siguiente hasta llegar al límite.
- Conexión SSH: el subtítulo del paso 3 ya no repite el del paso 1, y el botón de copiar la clave dice «Copiado», como el de los comandos.

## 2.10.0-rc.1 (2026-12-01)

### Novedades

- Ajustes reordenados. «Versiones guardadas» pasa a ser el primer bloque de Ajustes generales, con su propio botón Guardar (guarda solo el límite y no toca lo que tengas sin guardar en Biblioteca). La clave SSH sale de Biblioteca y pasa arriba de Lanzadores como «Conexión SSH», siempre visible, con los 3 pasos a la vista y los comandos por sistema en «Ver comandos por sistema».
- Lanzadores: el selector de dispositivo muestra el tipo (SSH, Local, Cliente…) dentro, a la derecha del nombre, y se maneja con teclado. Se quita «Último aviso»: los avisos de los lanzadores están en el registro de Ajustes generales, con un enlace directo. El endpoint `GET /api/games/{game}/hook-status` sigue disponible.

### Arreglos

- Paso 3 de la conexión SSH: el subtítulo decía «En esta web.» (repetía el del paso 1); ahora dice «En la tarjeta del dispositivo (Biblioteca).». El botón de copiar la clave dice «Copiado», como el de los comandos.
- Incluye el arreglo de la poda de versiones de la 2.9.1-rc.1. Pendiente de probar en el hub.

## 2.9.1-rc.1 (2026-12-01)

### Arreglos

- La poda de versiones respeta el límite en todos los caminos. Antes solo se podaba tras crear una versión en algunos casos, y una versión de más (el contador en 6/5) podía quedarse para siempre. Ahora también se poda tras una sincronización parcial, con el juego ya sincronizado, tras reubicar datos huérfanos, tras restaurar de la papelera y al guardar o restaurar la configuración (bajar el límite se aplica al momento). Si borrar una versión falla, se intenta con la siguiente hasta llegar al límite. Pendiente de probar en el hub.

## 2.9.0 (2026-12-01)

Consolida las versiones preliminares 2.9.0-rc.1 y 2.9.0-rc.2.

### Cambios

- Plugin de la Deck 1.6.0: reorganización interna del código de `src/` en carpetas (`api/`, `state/`, `events/`, `tabs/`, `components/`, `utils/`), sin cambios de comportamiento. Para quien viene de la 2.8.1, este es el único cambio neto.
- Plugin de la Deck: la detección de suspender y reanudar probada en las versiones preliminares (el log de diagnóstico de la 2.9.0-rc.1 y el vigilante de logind de la 2.9.0-rc.2) se descarta y se retira, porque la funcionalidad no se mantiene.

## 2.9.0-rc.2 (2026-12-01)

### Novedades

- Plugin de la Deck 1.6.0-rc.2: al suspender la Deck con un juego abierto se trata como cerrarlo (se sube el checkpoint y el hub deja de mostrar «Jugando») y al reanudar como abrirlo de nuevo. Usa la señal `PrepareForSleep` de systemd-logind, porque Steam no avisa de la suspensión. Se retira el log de diagnóstico de suspender y reanudar de la 2.9.0-rc.1. Pendiente de probar en una Deck real.

## 2.9.0-rc.1 (2026-12-01)

### Novedades

- Plugin de la Deck 1.6.0-rc.1: log de diagnóstico de suspender y reanudar. Deja en `~/homebrew/logs/Checkpoint/` líneas `auto: energía evento=...` con el tipo de evento, los juegos que el plugin cree abiertos, los relojes de pared y monotónico y, al reanudar, los segundos dormidos en ambos. Solo diagnóstico, sin arreglo de la suspensión todavía. Pendiente de probar en una Deck real.

### Cambios

- Plugin de la Deck: reorganización interna del código de `src/` en carpetas (`api/`, `state/`, `events/`, `tabs/`, `components/`, `utils/`), sin cambios de comportamiento.

## 2.8.1 (2026-11-30)

### Correcciones

- **`update` con pipx que usa `uv`:** pipx recientes crean el entorno con `uv`, que rechaza reemplazar uno existente y hacía fallar `update` con «pipx no pudo instalar la versión nueva: error: Failed to create virtual environment». Ahora el cliente ejecuta pipx con `UV_VENV_CLEAR=1` (los pipx sin `uv` la ignoran) y la orden manual que muestra es `UV_VENV_CLEAR=1 pipx install --force <url del wheel>`.
- **Nota para quien tenga el 0.2.0:** con un pipx que use `uv`, `update` falla; actualiza una vez a mano con `UV_VENV_CLEAR=1 pipx install --force <url del wheel>`.
- **README:** guía de instalación paso a paso (requisitos, pipx por distribución, wheel de la Release).

## 2.8.0 (2026-11-30)

Consolida la versión preliminar 2.8.0-rc.1.

### Novedades

- Cliente 0.2.0: `checkpoint-client update [--yes]` actualiza el cliente desde el propio cliente (Linux con pipx; Windows con el instalador de la Release), comprobando el SHA-256. `status` y el vigilante avisan de versión nueva. Pendiente de probar en Windows y Linux reales.
- Instalador de Windows: `/MODE=client` instala «Solo cliente» en silencio (sin ventanas; no vincula, no registra el arranque ni toca la configuración; para y relanza el vigilante `Checkpoint-Client` si existe). Lo usa `checkpoint-client update` en Windows.
- Release: el wheel del cliente se publica con su `<wheel>.sha256`, que `checkpoint-client update` exige.

## 2.8.0-rc.1 (2026-11-30)

### Novedades

- Cliente 0.2.0: `checkpoint-client update [--yes]` actualiza el cliente desde el propio cliente (Linux con pipx; Windows con el instalador de la Release), comprobando el SHA-256. `status` y el vigilante avisan de versión nueva. Pendiente de probar en Windows y Linux reales.
- Instalador de Windows: `/MODE=client` instala «Solo cliente» en silencio (sin ventanas; no vincula, no registra el arranque ni toca la configuración; para y relanza el vigilante `Checkpoint-Client` si existe). Lo usa `checkpoint-client update` en Windows.
- Release: el wheel del cliente se publica con su `<wheel>.sha256`, que `checkpoint-client update` exige.

## 2.7.0 (2026-11-30)

Consolida las versiones preliminares 2.7.0-rc.1 y rc.2.

### Novedades

- Lanzadores con `checkpoint-client`: en Configuración > Lanzadores, los equipos vinculados con el cliente reciben órdenes del cliente en lugar de llamadas a la API, sin URL ni API key: Steam `checkpoint-client run <juego> -- %command%`, Lutris (Command prefix) y Heroic (Wrapper command) `checkpoint-client run <juego> --`, y Playnite `checkpoint-client sync <juego>` en el script previo y en el posterior. `run` baja la partida antes de jugar y la sube al cerrar. El nombre del juego se entrecomilla según el destino (sh, línea de órdenes de Windows o PowerShell). Las órdenes del cliente salen aunque no haya API key. Los dispositivos SSH y «Este equipo» siguen con sus órdenes con API key.
- Lanzadores: el juego y el dispositivo se eligen con dos selectores en la misma fila; debajo, las pestañas del lanzador, la orden y dónde pegarla. El campo «URL del hub» solo aparece si algún juego tiene dispositivos SSH o «Este equipo». Si el juego solo tiene la Steam Deck con plugin, se indica que no necesita órdenes.
- La vinculación dice quién la pide (`agent`: `client` o `deck`) y el hub lo guarda en el dispositivo; al volver a vincular se actualiza. Un valor no válido da el error `err.pairing.agent_invalid`. Los dispositivos vinculados antes de esta versión (tipo desconocido) usan las órdenes del cliente y muestran el aviso de volver a vincularlos con `checkpoint-client link <URL> --force`.
- La tarjeta de dispositivo muestra su tipo: Cliente, Steam Deck: plugin, Plugin (vinculado antes de esta versión), SSH o Local.
- Plugin de la Steam Deck 1.5.0: se vincula como `deck`.

### Correcciones

- Configuración: guardar desde la web conserva el tipo de los dispositivos vinculados.
- Lanzadores: «Último aviso» salía siempre «sin avisos todavía» en los equipos con cliente; ahora muestra sus aperturas («Apertura del juego» en el registro).

### Notas

- Un hub anterior a esta versión no carga un `config.yaml` con `agent` en algún dispositivo; para volver atrás, quita esas líneas.
- Probado a mano: la interfaz de Lanzadores. La ejecución real de las órdenes en Steam (Windows), Lutris, Heroic y Playnite está cubierta por pruebas automáticas, no en un equipo real.

## 2.6.0 (2026-11-30)

Consolida las seis versiones preliminares 2.6.0-rc.1 a rc.6.

### Novedades

- Instalación nativa en Linux sin root: el paquete `checkpoint-<versión>-linux.tar.gz` (con su `.sha256`) lleva `install.sh`, que instala y arranca Checkpoint como servicio de usuario de systemd. Código por versión en `~/.local/share/checkpoint-app/<versión>/` (enlace `current`, con entorno propio con el Python del sistema, 3.12 o superior; si falta avisa y no instala nada), entorno en `~/.config/checkpoint/checkpoint.env` (0600) y unidad `checkpoint.service`. Credenciales: pregunta usuario y contraseña (8 caracteres como mínimo y 72 bytes como máximo; Intro vacío genera una segura y la muestra una vez), `--user` con `--password-file`, `CHECKPOINT_USER` y `CHECKPOINT_PASSWORD`, o `--no-login` (solo 127.0.0.1); la contraseña nunca va en la línea de comandos. Opciones `--host`, `--port`, `--no-start`, `--enable-linger` (si no, solo avisa) y `--dry-run`. `--upgrade` conserva el `.env`, cambia el enlace, reinicia el servicio y vuelve a la versión anterior si no arranca; `--uninstall` quita el código y la unidad sin tocar datos ni credenciales (`--purge` los borra tras pedir escribir BORRAR).
- Actualización con un clic en la instalación nativa de Linux: con una versión nueva y su tarball en la Release, «Actualizar ahora» lo descarga, comprueba su SHA-256, lo extrae con seguridad y lanza `install.sh --upgrade` desacoplado del hub, que conserva datos y credenciales y vuelve a la versión anterior si el reinicio falla. Solo con una instalación hecha por `install.sh`; Docker, repositorio clonado y macOS siguen con la actualización manual. La interfaz espera el reinicio 120 s en Windows y 300 s en Linux. El registro queda en `<datos>/update/upgrade-<versión>.log`.
- Cada Release incluye el tarball de Linux y su `.sha256`.
- Instalador de Windows: modo «Solo cliente». El asistente pregunta «Hub completo» o «Solo cliente»; el segundo instala solo `checkpoint-client.exe`, pide la URL del hub, puede vincular el equipo al terminar y lo arranca al iniciar sesión. Antes de avanzar comprueba que la URL es de verdad un hub de Checkpoint (5 s como máximo); si no responde como tal, avisa y deja corregirla o continuar de todos modos (hub apagado, https con certificado propio…). La instalación silenciosa (actualización con un clic) sigue siendo el hub completo. La clave del equipo solo se guarda en el Credential Manager de Windows, y el desinstalador desvincula el equipo, borra la Tarea Programada y pregunta si borrar la configuración del cliente. La guía está en `checkpoint-client/README.md`.
- Documentación de la instalación y actualización nativas en Linux (verificación, opciones de `install.sh`, rutas, actualización con un clic y con `--upgrade`, `enable-linger`, vuelta atrás manual, `--uninstall` y `--purge`) y guía `docs/testing-linux.md` para probarlo con systemd real.

### Cambios

- Desarrollo: agentes de proyecto `Explore` (Haiku, solo lectura) e `implementer` (Sonnet) en `.claude/agents/` y sección «Modelos por tarea» en `CLAUDE.md`. No afectan al producto: `.claude` queda fuera del contexto de Docker.
- Job `linux` de `release.yml`: comprueba `VERSION` contra el tag, construye el tarball con el plugin de Deck, pasa el smoke test y lo sube con `--clobber`; si falla no bloquea el resto de la Release y se puede reintentar.
- CI: el job `client-windows` vuelve a pasar (sus pruebas ya respetan la plataforma) y el `.exe` congelado pasa su smoke test.
- Tests del cierre automático deterministas: el vigilante usa un reloj y un `sleep` falsos, así que «proceso no visto» ya no salta por una máquina cargada. Sin cambios en el código de producción.

### Correcciones

- Lutris y Heroic: el `curl` suelto no se ejecutaba como script previo; ahora la interfaz muestra un script ejecutable y la ruta a pegar.
- Cliente de Windows (modo «Solo cliente»): `checkpoint-client.exe` no arrancaba con ningún comando.
- Cliente de Windows: el CLI fallaba al cargar porque los bloqueos entre procesos usaban `fcntl`, que no existe en Windows; ahora usan `msvcrt`. Guardar la configuración tampoco funcionaba en Windows con Python anterior a 3.13.
- Cliente de Windows: la sincronización rechazaba toda carpeta de juego `C:\…` (`path_forbidden`) porque validaba con las reglas de Linux. Ahora usa las de Windows: rechaza UNC y prefijos de dispositivo, `..`, las carpetas del sistema, el perfil del usuario a secas y `AppData`/`AppData\Local`, enlaces y uniones, y vuelve a validar la ruta real (nombres cortos 8.3 incluidos). En Linux no cambia nada.
- Cliente de Windows (modo «Solo cliente» del instalador): `checkpoint-client` no se reconocía en PowerShell ni en cmd. Ahora el instalador añade su carpeta al PATH del usuario (sin Administrador ni tocar el del sistema) y el desinstalador la quita; hay que abrir una consola nueva para que surta efecto.
- Instalador de Windows (modo «Solo cliente»): si el equipo no se vincula (casilla desmarcada o `link` fallido), el texto final ya no promete un hub en `127.0.0.1:8088`; indica que el cliente está instalado y cómo vincularlo con `checkpoint-client link <URL del hub>`.
- Cliente de Windows: se vinculaba al hub como si fuera un equipo Linux y la web rechazaba las rutas `C:\…` («ruta debe ser absoluta»). Ahora se vincula como Windows, y al volver a vincular un equipo ya dado de alta como Linux el hub corrige su sistema, siempre que sus juegos aún no tengan rutas de Linux guardadas.

## 2.5.1 (2026-11-25)

### Correcciones

- Ajustes > General: tras un fallo al comprobar actualizaciones, la tarjeta «Comprobar actualizaciones» ya no dice «Estás al día»: muestra «No se pudo comprobar si hay actualizaciones.» (si hay una actualización conocida, sigue ofreciéndola). El detalle del fallo no se muestra en la interfaz.

## 2.5.0 (2026-11-25)

Consolida las seis versiones preliminares 2.5.0-rc.1 a rc.6.

### Novedades

- Instalador de Windows: `packaging/windows/` con `checkpoint.spec` (PyInstaller onedir), `launcher.py` (lee `%APPDATA%\checkpoint\.env`, rechaza el modo sin login fuera de 127.0.0.1, log en `logs/checkpoint.log`) e `installer.iss` (Inno Setup, instalación por usuario, es/en, asistente de credenciales o modo sin login, el desinstalador pregunta si borrar los datos). Sin firma de código. Lleva icono propio de Checkpoint en el `.exe`, el instalador, «Aplicaciones instaladas», los accesos directos y la bandeja.
- Modo sin login para el hub nativo: con `serve` y un host local (`127.0.0.1`, `::1` o `localhost`, el de por defecto) `CHECKPOINT_USER` y `CHECKPOINT_PASSWORD` pasan a ser opcionales; sin ellos el hub no pide login y solo se abre desde ese equipo. Con otro host y sin credenciales, `serve` se niega a arrancar. Docker sigue exigiéndolas. `GET /api/session` añade `noLogin` (compatible: `PROTOCOL` no cambia). La interfaz muestra el aviso («Checkpoint no tiene usuario ni contraseña…») como una tarjeta en Ajustes > General y oculta «Salir» en ese modo.
- Ajustes > General: tarjeta «Arrancar al iniciar sesión» (solo con el instalador de Windows, desactivada por defecto) que crea o quita una Tarea Programada del usuario (`GET`/`PUT /api/autostart`). No detiene el hub que ya está en marcha.
- Icono de bandeja del hub de Windows (`packaging/windows/tray.py`, pystray): «Abrir Checkpoint» y «Detener Checkpoint» (con confirmación, en un hilo aparte para que Sí/No se puedan pulsar), y aviso «Checkpoint no responde». Un hilo vigila el hub (cada segundo hasta que responde, luego cada pocos segundos) y refresca el menú cuando cambia, también si el hub cae después. Si no puede arrancar, el hub arranca igual. `CHECKPOINT_NO_TRAY=1` lo desactiva. El menú Inicio lleva además el acceso «Detener Checkpoint».
- Actualización con un clic con el instalador de Windows: «Actualizar ahora» en Ajustes > General y en el diálogo de la versión nueva (confirmación y progreso: descargando, instalando, reiniciando). El servidor descarga el instalador de la Release, comprueba su SHA-256 contra el `.sha256` publicado (si no coincide no instala nada), rechaza si hay una sincronización en curso y lanza el instalador en silencio; datos y `.env` se conservan. `GET /api/updates` añade `instalador` e `instalable`; nuevos `POST`/`GET /api/updates/install`. Linux y macOS mantienen la actualización manual.
- Cada Release lleva adjunto el instalador de Windows `Checkpoint-Setup-<versión>.exe` y su hash `.exe.sha256` (job `windows` de `release.yml`: comprueba `VERSION` contra el tag, construye, pasa el smoke test y sube). CI: job `windows-installer` (en pull requests, `main`, a mano y semanal) que construye el instalador, lo instala en silencio sin login, consulta el puerto 8088 y lo desinstala; Dependabot vigila `packaging/windows`.
- `GET /api/games` con key de dispositivo (`ckd_`) añade `process`: el proceso del juego configurado en el hub (cadena, o `null` si no tiene), para que un cliente sin SSH sepa qué vigilar. Con key de usuario no se expone. Campo nuevo compatible: `PROTOCOL` y `MIN_PLUGIN_PROTOCOL` no cambian.

### Cambios

- Aviso de actualización de la cabecera: una única píldora compacta (30 px, icono y texto dentro, acento cian) con un punto pulsante en la esquina, ámbar si la versión es preliminar (sustituye a la etiqueta «Preliminar» aparte; el texto sigue en el `title` y el `aria-label`). El pulso respeta `prefers-reduced-motion`.
- Cada Release lleva adjunto el wheel del cliente de Linux (job `client` de `release.yml`, versión propia del cliente). CI: jobs nuevos `client` (Python 3.12) y `core` (Python 3.8 y 3.12); `audit.yml` audita las dependencias del cliente y Dependabot vigila `checkpoint-client` y `checkpoint-core`.
- CI: el job `core` con Python 3.8 corre en `ubuntu-22.04` (en `ubuntu-latest` ya no existe 3.8 en setup-python y el job fallaba); Python 3.12 sigue en `ubuntu-latest`.

### Correcciones

- Actualizaciones: con una pre-release instalada (p. ej. `2.5.0-rc.1`) y sin canal elegido en `updates.json`, el canal por defecto pasa a ser `beta`, de modo que se ofrece la siguiente rc y se puede actualizar con un clic. Una elección guardada (`stable` o `beta`) manda siempre; con una versión estable instalada el defecto sigue siendo `stable`. `GET /api/updates` y el selector de canal muestran el canal efectivo.
- «Comprobar ahora»: el límite de un minuto solo cuenta los refrescos manuales anteriores. Antes lo activaban también la comprobación automática o el cambio de canal, y un solo clic podía dar «Acabas de comprobarlo» sin comprobar nada; además, si la última comprobación había fallado, el refresco manual quedaba bloqueado. El aviso del límite ahora se muestra como información neutra, no en rojo.
- Comprobación de actualizaciones: cuando falla, el motivo real (clase de excepción y mensaje, o código HTTP y si es el límite de GitHub) se guarda en la caché, se devuelve como `error_detalle` en `GET /api/updates` y se registra como aviso en `checkpoint.log`. Antes el fallo se tragaba y solo se veía «no se pudo comprobar».
- Diálogos (p. ej. «Nueva versión disponible» en Ajustes generales): se muestran como modal centrado sobre toda la página. Antes se pintaban dentro de la tarjeta que los abría y un ancestro con `transform` o desenfoque los recortaba (sin ver «Actualizar ahora» ni «Cerrar»); ahora se montan en `<body>` y los botones de acción quedan siempre visibles mientras el cuerpo hace scroll.
- Versiones: sin juegos configurados ya no aparece arriba a la derecha un desplegable vacío; el selector de juego solo se muestra si hay juegos. Además, si el juego elegido desaparece de la lista (p. ej. se borra), la pestaña pasa al primero disponible en vez de quedarse con un valor no válido.
- Ajustes > Lanzadores: editar la URL del hub ya no rompe la sección («Failed to construct 'URL': Invalid URL»). Un valor parcial como `http://:` o `http://[` pasaba el filtro y hacía lanzar a `new URL`; ahora se parsea de forma segura y se muestra «URL no válida» mientras se escribe.

## 2.4.1 (2026-11-24)

### Correcciones

- Las lecturas y escrituras de texto sin `encoding` explícito en `backend/app` usaban la codificación local del sistema y fallaban en Windows con textos en español (error real); ahora usan UTF-8.
- La detección de procesos con `tasklist` daba un falso negativo con nombres de proceso largos, porque `tasklist` los trunca (error real en Windows).

### Cambios

- CI: job `backend-windows` (`windows-latest`, Python 3.12) que ejecuta los 11 ficheros de tests del motor de sincronización.
- `.gitleaks.toml` con allowlist de los fixtures de test.
- Documentación de plataformas: el README indica que el motor de sincronización está verificado en Windows y que el resto sigue sin verificar.

## 2.4.0 (2026-11-24)

### Novedades

- `PUT /api/steam/games/{juego}/path` (key `ckd_`): cambia la carpeta de guardado de ESTA Deck en un juego ya configurado. Solo escribe la ruta de ese dispositivo (validada como en la config, `422 err.steam.game_invalid`; la misma ruta responde `200` sin efectos) y olvida su línea base, conflicto y resolución para que una carpeta nueva con otra partida dé conflicto en vez de subirse sin aviso. Con ejecución en curso o el lock del juego tomado responde `409 err.main.run_in_progress`. Tests y documentación en la API y en `docs/`.

## 2.3.0 (2026-11-18)

### Novedades

- Un appid de Steam por juego y dispositivo: el hub guarda `steam_appids` (un appid por dispositivo), `GET /api/games` lista los juegos con ellos, y la asociación y la unión de juegos se hacen por dispositivo.
- Ficha del juego: los campos de appid de Steam por dispositivo aparecen en «Mostrar más».

### Correcciones

- Unir un juego existente con otro appid ya no falla: antes devolvía 422 `appid_mismatch`, que ya no se emite.

## 2.2.3 (2026-11-16)

### Cambios

- El hilo del aviso de apertura y cierre ya no muere si `run_game` lanza una excepción inesperada: `work()` la captura, guarda el historial con el error y el log solo lleva el tipo de la excepción. Tests nuevos.

## 2.2.2 (2026-11-16)

### Cambios

- Plugin de Steam Deck 1.3.3: los toasts ya no llevan el nombre del juego y sus mensajes son más claros (caben en 45 caracteres); los avisos del panel muestran el nombre completo del juego.

## 2.2.1 (2026-11-16)

### Cambios

- Sincronizar: las tarjetas de juego quedan alineadas con y sin la etiqueta «Solo checkpoint» (pasa a la cabecera, junto al estado) y la «Última sync» queda anclada abajo.
- Plugin de Steam Deck 1.3.2: los avisos de Inicio se ven completos, sin recortar.

## 2.2.0 (2026-11-16)

### Novedades

- Sugerencias de la carpeta de guardado exacta en el plugin de Steam Deck: el sugeridor casa cada juego con un manifiesto propio de rutas de guardado de Steam y Lutris, derivado de Ludusavi (0b39b91) y generado en el build de Docker (etapa `savemanifest`, incluido en el ZIP del plugin). Filtra por existencia, trata las rutas steamCloud como normales, marca como dudosas las rutas de LÖVE y, para los juegos de Lutris, consulta lutris.net (appid de Steam) con caché.
- Plugin de Steam Deck 1.3.1: nueva interfaz por pestañas (Inicio, Juegos, Sugerencias, Pendientes, Ajustes y Versión) con estado, avisos fijos, «Sincronizar todo» global con resumen, sellos de última sincronización, «Añadir al hub» por sugerencia y tarjetas de juegos plegables.

## 2.1.0 (2026-11-15)

### Cambios

- Datos sin dispositivo asignado: Configuración > General lista lo que el hub guarda de dispositivos y juegos borrados (versiones de un origen desconocido y juegos fuera de la configuración, con tamaño, versiones y fechas, y «única copia» si el hub es la única) y permite moverlo a una papelera (`data/trash/`, con `manifest.json`) con doble confirmación; la papelera se vacía sola a los 30 días (`CHECKPOINT_TRASH_TTL_DAYS`) y se puede restaurar desde la misma pantalla. Versiones avisa, con enlace, si hay datos así. API: `GET /api/orphans`, `POST /api/orphans/trash`, `GET /api/orphans/trash` y `POST /api/orphans/trash/restore`; errores `err.orphans.*`. Los juegos fuera de la configuración también se pueden reubicar en un juego existente («Reubicar…»: se elige el destino y se confirma con origen, destino, versiones y tamaño; el destino conserva sus partidas actuales, las versiones del huérfano y su hub actual se suman a su historial —si la fecha ya existe llega con sufijo `-n`, nunca se pisa nada— y el resto va a la papelera; si un movimiento falla, se deshace): `POST /api/orphans/relocate` (`{id, token, target}`), `games` en `GET /api/orphans` y errores `err.orphans.target_unknown`, `not_game` y `relocate_failed`.
- Versiones de un dispositivo que ya no existe (o con un nombre antiguo): salen como «dispositivo desconocido (id)» (`unknown: true` en `GET /api/versions/{juego}`) y se pueden restaurar al hub; antes la restauración daba `err.sync.version_invalid`.
- Al guardar o restaurar la configuración sin un dispositivo se limpian solo sus metadatos (línea base, staging y resoluciones); nunca las versiones ni el hub.
- Configuración: la tarjeta «Plugin de Steam Deck» pasa de Biblioteca a la pestaña Lanzadores (abajo del todo) y deja de mostrar la suma SHA-256 y la explicación de `sha256sum`; la suma sigue en `GET /api/deck/plugin.sha256` e `info`.
- La etiqueta de los dispositivos http pasa de «Sin SSH (http)» a «Plugin».
- Plugin de Steam Deck: el panel de actualización ya no muestra la SHA-256; el puerto de ejemplo es 8088; el último aviso se ve completo (sin cortar con elipsis; por probar en la Deck).

## 2.0.0 (2026-11-15)

2.0.0: primera versión con plugin de Steam Deck y dispositivos http de primera clase (los cambios de API son aditivos y compatibles con plugins y clientes anteriores).

### Novedades

- Plugin de Steam Deck descargable desde el hub: `GET /api/deck/plugin` (zip), `/api/deck/plugin.sha256` e `info`, públicos y de solo lectura, y botón «Descargar plugin» en Configuración > Biblioteca > Dispositivos. Se instala y actualiza por URL de Decky (`<hub>/api/deck/plugin`) o con el ZIP. La imagen Docker construye el zip en la etapa `deck`.
- Protocolo plugin-hub: `GET /api/hook/ping` añade `protocol` y `min_plugin_protocol`, e `info` añade `protocol` (el `checkpointProtocol` del plugin).
- Dispositivos http en vivo: `opened` y `closed` con la key `ckd_` (con el resultado opcional `result` de la sync local), «Jugando» en Sincronizar y `GET /api/watches` con `playing` y `results`.
- Resolución de conflictos de dispositivos http, desde la web («Usar los datos del hub» / «Usar los de <dispositivo>», «Resolución pendiente») y desde el plugin: `PUT /api/hook/{juego}/resolution` y `PUT`/`DELETE /api/sync/{juego}/resolution`; `GET /api/watches` añade `conflicts` y `resolutions`.
- Juegos de Steam desde el plugin: `POST /api/steam/games` (crea el juego, o une el dispositivo a uno existente con `joined`) y `PUT /api/steam/games/{juego}/enabled`.
- Versiones: tarjeta «Actual» con el estado del hub, y `GET /api/versions/{juego}/limit` añade `current` y `latest`; la pestaña se refresca sola.
- Sincronizar: un juego solo http no muestra «Sincronizar» (se sincroniza desde el propio dispositivo) y enseña «Última sync», «Jugando» y el aviso de conflicto.
- Insignias de resultado en las tarjetas de Sincronizar (OK, Conflicto, Error y aviso), con claves `sync.state.ok` y `sync.state.error`.
- Catálogos es/en: textos del plugin, de la resolución de conflictos y errores `err.steam.*`, `err.resolution.*`, `err.hook.result_invalid`.

### Cambios

- Un nombre que solo coincide tras normalizar (p. ej. `Hades!` con `Hades`) ya no crea un juego duplicado: se une el dispositivo al existente (`POST /api/steam/games`).
- `fingerprint` con conflicto toma el lock del juego para registrarlo (`409` `err.main.run_in_progress` si está ocupado).
- Más separación entre el nombre del juego y su insignia en las tarjetas de Sincronizar.

### Arreglos

- Catálogos es/en: añadidas `err.steam.game_body_invalid` y `err.steam.game_invalid` (el test de códigos `err.*` fallaba).

## 1.16.0 (2026-11-13)

### Cambios

- Vinculación de dispositivos por solicitud y código de 6 dígitos (`/api/pairing/*`): el dispositivo pide acceso sin key previa, el usuario lo acepta o rechaza en el hub con sesión y el dispositivo recibe su key `ckd_` una sola vez. Límites por IP y por hub, caducidad de 10 minutos y solicitudes solo en memoria. Al aceptar se crea el dispositivo http en la configuración. La pantalla de solicitudes llegará aparte.

## 1.15.0 (2026-11-13)

### Cambios

- Appid de Steam por juego (`steam_appid`): entero positivo opcional, sin duplicados entre juegos. Se edita en Configuración y `GET /api/games` lo devuelve, tanto con la key de usuario como con la de dispositivo (que solo lee). Base para el plugin de Steam Deck.

## 1.14.0 (2026-11-13)

### Cambios

- API HTTP para dispositivos sin SSH: un dispositivo con `http: true` es quien llama al hub, que no lo contacta ni lo vigila. Endpoints (con API key Bearer): `POST /api/hook/{game}/fingerprint` (con `?manifest=1` devuelve el manifiesto), `GET /manifest`, `GET`/`PUT /files` (subida reanudable), `POST /commit` y `POST /closed`.
- Key propia por dispositivo (`ckd_`), gestionada en `/api/devices/{id}/apikey`.
- Las subidas pasan por un área temporal (staging) con purga y tope. Variables nuevas: `CHECKPOINT_HOOK_MAX_FILE_MB`, `CHECKPOINT_HOOK_STAGING_TTL_H` y `CHECKPOINT_HOOK_STAGING_MAX_MB`.
- Configuración conserva los dispositivos http al guardar y los lanzadores los excluyen.
- Corrige el popup de perfil, que se cerraba al copiar la API key por HTTP.
- La insignia «Simulación» de Sincronizar es más corta.

## 1.13.0 (2026-11-13)

### Cambios

- Nuevo `GET /api/games` con API key (Bearer): devuelve la lista de juegos y el estado de la última sincronización de cada uno, para dispositivos sin SSH. Aparece en Swagger con el tag «Juegos (API key)». README y documentación actualizados.

## 1.12.0 (2026-11-13)

### Cambios

- Configuración se divide en tres subpestañas (estado en memoria, sin URL ni almacenamiento): **General** (sincronización automática con su registro, y actualizaciones), **Biblioteca** (clave SSH, versiones guardadas, dispositivos y juegos) y **Lanzadores**. Abre en General, y en Biblioteca en el primer uso (sin dispositivos). La barra de guardar y el borrador son solo de Biblioteca; el borrador se conserva al cambiar de subpestaña y, con cambios sin guardar, Biblioteca muestra un punto de aviso accesible. En móvil (≤640 px) las etiquetas son cortas y la fila cabe a 320 px. La barra superior sigue con 3 pestañas.
- `Tabs` admite `variant="subnav"` (subnavegación subrayada, distinta del filtro del registro), `keepMounted` con `panels` (paneles inactivos ocultos con `hidden`, sin desmontar), etiqueta corta por pestaña (`short`) y punto de aviso (`dot`). Los paneles viven en `pages/settings/` (`General`, `Library`, `Launchers`).
- Lanzadores se muestra directamente en su subpestaña, sin plegado Mostrar/Ocultar, y solo se monta (y pide la key y el estado) al abrirla. Se quita el botón «Ver comandos de lanzador» de la tarjeta de cada juego.
- Lanzadores: una fila por juego guardado, con los comandos de la plataforma elegida (Steam, Lutris, Heroic, Windows) y botón de copiar, URL del hub común y último aviso por dispositivo. Desaparece el selector de juego y su recuerdo en el navegador. Sin juegos, mensaje vacío.

## 1.11.0 (2026-11-12)

### Cambios

- Las sincronizaciones manuales reales se guardan en el registro de ejecuciones con el origen `manual` (las simulaciones no). El registro conserva hasta 200 entradas (antes 50; el límite de antigüedad sigue en 30 días) y `GET /api/scheduler/history` admite `limit` hasta 200. Las entradas anteriores no se migran. Un fallo al escribir el registro no rompe la sincronización.
- Registro de ejecuciones: el origen se muestra en 3 etiquetas de color con texto (Manual, Programado, Launcher / Manual, Scheduled, Launcher): `scheduled` y `startup` salen como Programado, `hook` y `hook_closed` como Launcher; el valor guardado no cambia. Es un tono nuevo de `Pill` (punto y borde de color, texto con el color normal para el contraste en claro y oscuro). El panel de Lanzadores mantiene «Aviso del juego» y «Cierre del juego».
- Registro de ejecuciones: filtro por origen (Todos, Manual, Programado, Launcher) sobre las entradas ya cargadas, con el componente `Tabs` (roles `tablist`/`tab`, flechas, Inicio y Fin) y estado local; las entradas con un origen desconocido solo salen en «Todos». Sin ejecuciones de ese origen, muestra un aviso. La UI pide ahora hasta 200 entradas.

## 1.10.6 (2026-11-12)

### Cambios

- Los issues de seguridad se agrupan por paquete y versión (un issue por paquete, con la lista de CVE y la solución; tope de 10 por ejecución). `open-issues.sh` viene de la plantilla de repo-warden. Los issues antiguos (uno por CVE, sin `v=` en la marca) no se cierran solos: el script avisa por stderr y se cierran a mano.

## 1.10.5 (2026-11-12)

### Arreglos

- Imagen Docker sin los CVE abiertos tras 1.10.4: `apk upgrade --no-cache` sube `krb5-libs` (1.22.3-r0, entra por `openssh-client`) y el resto de paquetes de la base, y `pip install --upgrade pip setuptools` sube `setuptools` (CVE-2025-47273, corregido en 78.1.1). El build de la release usa `pull: true` para no reutilizar una capa base cacheada obsoleta, y el escaneo de Trivy pasa `ignore-unfixed: true` para que los CVE sin corrección no abran issues.

## 1.10.4 (2026-11-12)

### Cambios

- Trivy vuelve al release, ahora como workflow reutilizable `trivy-release.yml` (de repo-warden): escanea la imagen ya publicada en GHCR con `aquasecurity/trivy-action` v0.36.0 fijada por SHA (instala `setup-trivy` v0.2.6, que existe; la v0.2.1 que rompió el release no se usa), se autentica en GHCR por si la imagen es privada y es informativo (no bloquea ni deshace la Release). El informe `trivy-report` lo recoge `security-issues`. Dependabot solo propone patch de las acciones de Trivy.
- `ci.yml`: se quitan los jobs `audit` y `audit-issue`, que duplicaban a `audit.yml` (npm audit y pip-audit, con `--audit-level=high` en producción) y `security-issues.yml` (issue con plazo por hallazgo). Quedan solo `backend` y `frontend`.
- Acciones de `ci.yml` y `release.yml` fijadas por SHA con el comentario de versión (las versiones que ya dejó Dependabot en main: `checkout` v7.0.1, `setup-python` y `setup-node` v7.1.0, `docker/setup-buildx-action` v4.4.1, `docker/login-action` v4.8.0, `docker/metadata-action` v6.2.0 y `docker/build-push-action` v7.4.0).
- `release.yml`: la comprobación del formato del tag usa una here-string en lugar de `printf | grep -q`, que con `pipefail` puede fallar de forma intermitente por SIGPIPE.
- Hallazgos de seguridad convertidos en issues con plazo: workflows nuevos `audit.yml` (npm audit y pip-audit semanal, en PR y push, con informes JSON como artefactos y un lote mensual de dependencias de desarrollo) y `security-issues.yml` (cuando terminan Audit, Gitleaks y Release, abre un issue por hallazgo sin duplicar, con plazo: 48 h para crítico y alto, siguiente versión para moderado, mensual para bajo y desarrollo, inmediato para un secreto) con `.github/scripts/open-issues.sh`. Los plazos se cambian con las variables del repositorio `SLA_CRITICAL_HIGH_HOURS`, `SLA_MODERATE` y `SLA_LOW`.
- Gitleaks: en lugar de `gitleaks-action`, el binario oficial 8.30.1 con SHA-256 fijado (se actualiza a mano: versión y hash a la vez), historial completo en la ejecución semanal y manual y solo el rango nuevo en push y PR, e informe redactado como artefacto `gitleaks-report`.
- Dependabot (github-actions): espera de 7 días tras publicarse cada versión (`cooldown`), `actions/upload-artifact` y `actions/download-artifact` suben juntos en el grupo `artifact-pair` (sus majors se suben a mano) y los majors y minors de `github/codeql-action` se revisan a mano.
- CodeQL: acciones fijadas por SHA (con el comentario de versión), `persist-credentials: false`, `build-mode: none` y ejecución manual; misma matriz y mismos disparadores.

## 1.10.3 (2026-11-12)

### Cambios

- Dependabot: se ignoran los majors de `react` y `react-dom` por ahora, porque React 19 añade ~80 KB al bundle propio y hace fallar `check:size`.

### Arreglos

- El workflow de release seguía fallando en `Set up job` porque la acción `aquasecurity/trivy-action` es compuesta y su acción anidada `aquasecurity/setup-trivy@v0.2.1` ya no existe. Se quita Trivy del release y se retira del proyecto por ahora: no hay escaneo de la imagen en el release. Por eso la imagen en GHCR y la release de GitHub de la 1.10.1 y la 1.10.2 no se publicaron, y esta versión las publica.

## 1.10.2 (2026-11-12)

### Cambios

- Dependabot: `react` con `react-dom` y `vite` con `@vitejs/*` llegan agrupados como majors, porque son dependencias de pares acopladas (un PR suelto rompe `npm ci`). Además, npm y pip pasan a mensual con un PR agrupado de minor y patch y un PR aparte por cada major; se ignoran los majors de `eslint` y `@eslint/js` (los plugins jsx-a11y y react solo admiten eslint 9).

### Arreglos

- El workflow de release fallaba en `Set up job` porque `aquasecurity/trivy-action@0.28.0` no existe como ref; ahora se fija por SHA (v0.28.0). Por eso la imagen en GHCR y la release de GitHub de la 1.10.1 no se publicaron, y esta versión las publica.

## 1.10.1 (2026-11-12)

### Cambios

- Reorganización interna del código, sin cambios visibles ni de comportamiento (API, `config.yaml`, CLI y pantallas iguales). Backend: `main.py` pasa a ser solo la fábrica de la app; el código se reparte en `api/` (routers y documentación), `services/`, `sync/` (con `engine` dividido en `decide`, `fingerprint`, `versions`, `baseline` y `errors`, y `transport/` en `base`, `posix`, `windows` y `local`), `config/`, `users/` y `core/`. Frontend: `src/` pasa a `lib/`, `hooks/`, `components/ui/`, `components/<zona>/` y `pages/`, con los parciales SCSS junto a cada componente, el cliente de la API en `lib/api/<recurso>.js`, el alias de imports `#src/`, `useTheme` y `useConfigDraft` extraídos y los tests en espejo de `src/`.
- Documentación: nuevo `docs/structure.md` (estructura, reglas de dependencia y cómo añadir módulos) y mapa del código en el README; `docs/i18n-inventario.md` pasa a `docs/i18n-inventory.md`.
- Tests: nuevos tests de arquitectura (`backend/tests/test_architecture.py`, `frontend/test/architecture.test.mjs`) y utilidades compartidas de los tests del frontend en `frontend/test/helpers/`.
- Auditorías de código y dependencias en CI: Dependabot semanal y agrupado (npm, pip, docker y github-actions), job `audit` (`npm audit` y `pip-audit`, también semanal), CodeQL para Python y JavaScript (en PR y semanal), gitleaks sobre el historial completo, y una issue automática (sin duplicar) cuando falla el job `audit` en `main` o en la ejecución semanal. `release.yml` añade Trivy informativo sobre la imagen publicada (no bloquea).
- Calidad de código: ruff (backend) y ESLint con react-hooks y jsx-a11y (frontend), Prettier con `.editorconfig` y scripts `lint`, `format` y `format:check`, todo ejecutado en CI; formato aplicado al código existente (solo formato, con `.git-blame-ignore-revs` para `git blame`). Cobertura con umbrales (backend con `--cov-fail-under=90`; frontend líneas 90 y ramas 88) y presupuesto de tamaño del bundle (`npm run check:size`) en CI.
- Accesibilidad: arreglos de los avisos jsx-a11y en pestañas, Modal, perfil y vigilancia, CopyBox, notas de actualización y foco inicial del Login, con sus tests.
- Arreglo: en Versiones, el nombre de una versión nueva ordena siempre después de las existentes (antes podía repetirse en el mismo segundo tras la poda).
- Las carpetas `config/`, `data/` y `keys/` ya no vienen en el repositorio (se quitan los `.gitkeep`): se crean al arrancar, con Docker o sin él. README y `docker-compose.yml` explican el `mkdir -p config data keys` previo opcional.

## 1.10.0 (2026-11-10)

### Cambios

- Desactivar un juego: nuevo campo opcional `enabled` por juego (`enabled: false` en `config.yaml`; sin el campo, activo) y interruptor «Juego activo» en el formulario de Configuración (visible sin «Mostrar más»). Un juego desactivado no se sincroniza por ninguna vía: la sincronización automática (y la del arranque) lo omite en silencio; `POST /api/sync/{juego}` responde `409` con `err.sync.game_disabled` (también con `dry_run`); la CLI aborta; el aviso de apertura responde `200` con `outcome: skipped`, `code: err.sync.game_disabled`, `watching: false` y `watch_reason: disabled`, sin sincronizar ni vigilar y con entrada en el historial; si ya había una vigilancia armada, al cerrarse se omite (entrada `skipped`) y desaparece de `/api/watches` y `/api/hook/watches`. En Sincronizar la tarjeta sale atenuada con la etiqueta «Desactivado», sin «Sincronizar» ni «Simulación» y con acceso a Configuración (y un aviso si todos están desactivados); en Versiones sale con el sufijo «(desactivado)» y sus versiones siguen siendo restaurables (solo copia al hub: no se propaga mientras esté desactivado); en Lanzadores sigue en el selector con una nota; `checkpoint list` lo marca «(desactivado)». Al guardar solo se escribe `enabled: false`.
- Aviso de bajada de versión: un Checkpoint anterior o igual a 1.9.0 rechaza un `config.yaml` con `enabled` (esquema estricto, `extra=forbid`). Antes de volver a una versión anterior, quita las líneas `enabled: false` o reactiva los juegos.
- Documentación: OpenAPI del aviso de apertura con el ejemplo `skipped`/`game_disabled` (`run_id` ya no es obligatorio en la respuesta, falta si no hubo ejecución).
- Tests: campo `enabled` (carga, escritura, validación), guarda de `run_sync` (incluido dry-run y un dispositivo), ciclo y arranque, `409` manual, aviso de apertura y cierre, `hook-status`, formulario (`toConfig`/`fromConfig`/`isDirty`, `GameCard`) y Sync, Versiones, Lanzadores y contador de vigilancia.

## 1.9.0 (2026-11-10)

### Cambios

- Checkpoint con un solo dispositivo («solo checkpoint»): un juego puede tener uno o dos dispositivos (antes, exactamente dos). Con uno, el hub guarda la partida y sus versiones, sin copia entre equipos; las versiones, el límite (`max_versions` / `keep_versions`) y la restauración (restaurar al hub y sincronizar) funcionan como con dos. El dispositivo 2 es opcional en el formulario de Configuración, con texto de ayuda, y la tarjeta del juego en Sincronizar lleva la etiqueta «Solo checkpoint». En `config.yaml`, `devices` admite uno o dos ids. El código de error `err.config.devices_pair` pasa a `err.config.devices_count` («elige uno o dos dispositivos»). El aviso de apertura acepta omitir `?device=` con un solo dispositivo (ya ocurría). El registro y la CLI (`checkpoint list`) muestran «en X (checkpoint)».
- Protección de un dispositivo ante una partida local ausente: si la ruta de guardado no existe (juego desinstalado o carpeta borrada) y el hub tiene datos, la sincronización automática y el aviso de apertura no recrean la carpeta ni restauran: se omiten con `err.sync.local_missing_manual_required` («La partida local no existe; el sync automático no restaura desde el hub. Haz un sync manual para recuperarla»), sin reintento, y quedan en el historial como omitidas (`outcome: skipped` en el aviso de apertura). Solo la sincronización manual restaura. Una carpeta existente pero vacía y los juegos de dos dispositivos se comportan como antes. Nuevo resultado «Omitido» en la tarjeta del juego.
- Tests: validación de uno o dos dispositivos, `decide`/`run_sync`/hook/cierre/scheduler con un dispositivo, la protección (automático omite, manual restaura, vacía como antes, dry-run), `toConfig` y formulario del dispositivo opcional.

## 1.8.0 (2026-11-10)

### Cambios

- Documentación de la API externa (la de la API key) con OpenAPI y Swagger UI en `/api/docs` (esquema en `/api/openapi.json`), con enlace «Documentación de la API» en el menú del perfil, bajo «API key». Documenta `GET /api/hook/ping`, `GET /api/hook/watches` y `POST /api/hook/{juego}/opened` (descripción, parámetros, respuestas, códigos de error y ejemplos; «Try it out» activado, con el aviso de que `opened` ejecuta una sincronización real y arma el vigilante). El resto de `/api/*` queda fuera del esquema. Solo con sesión web: sin ella `401`; la API key sola no la abre. Swagger UI va empaquetada (`swagger-ui-dist` 5.34.0, copiada a la imagen en el build; sin CDN, funciona sin internet). Sin cambios en validación, lógica ni códigos de error.
- Menú del perfil: se quita la versión (sigue en el pie de la aplicación) y se separan 10 px los grupos (margen superior e inferior de 10 px).
- Tests: esquema y acceso de la documentación, Swagger UI sin CDN, prueba de deriva (toda ruta `/api/*` está oculta o es del tag público) y ficheros de Swagger UI del build.

## 1.7.1 (2026-11-10)

### Cambios

- Quitado el botón y el aviso de «Instalar como app» de la interfaz (componente, estilos, textos es/en, manejo de `beforeinstallprompt` y tests). El manifest, los iconos y el service worker se mantienen: la app sigue siendo instalable desde el menú del navegador.

## 1.7.0 (2026-11-10)

### Cambios

- Ayuda de la clave pública SSH (botón ?): cada comando va en su propia card con su botón «Copiar» (antes cada paso era un bloque de varias líneas copiado entero). Las alternativas del firewall (ufw / firewalld en Arch) ya no se mezclan en un bloque: cada una lleva su etiqueta («Si usas ufw» / «Si usas firewalld») y el paso indica que se elige solo una; los pasos con varios comandos indican que se ejecutan en orden. Las sentencias de PowerShell unidas con `;` se separan; las cadenas con `&&` dependientes siguen siendo un solo comando. Pasos en `frontend/src/keyhelpSteps.js` (con tests).
- Lanzadores: la pestaña de Heroic deja de marcarse como «sin verificar» (README, textos es/en y test).
- Lanzadores: Playnite (Windows) y la nota de `process` en Proton/Wine dejan de marcarse como «sin verificar» en el README; ya no queda ningún lanzador con esa marca (el motor del hub en macOS y Windows nativo sigue siendo experimental).
- Registro de ejecuciones reorganizado y revisado para todos los tipos de entrada (programada, arranque, aviso, cierre y tipos desconocidos): cada entrada es un elemento de lista con cabecera en rejilla (fecha y hora, tipo, duración, estado; columnas `minmax` que no cortan fechas largas ni el inglés; en móvil, dos líneas), con una sola etiqueta de estado y el mensaje una sola vez. Un juego del mismo resultado que la cabecera: línea ligera con juego y dispositivo; varios juegos: una fila por juego (con etiqueta si hay mezcla). Corregido: una entrada abortada/omitida/errónea de un juego mostraba el motivo dos veces (el resumen «Juego: motivo» y el del propio juego); abortadas, parciales y con conflicto ahora llevan icono además de texto; duración 0 o ausente se muestra «—». Con más de 3 juegos, los correctos se pliegan tras un botón-resumen accesible («13 juegos: 12 correctos, 1 error», `aria-expanded`) y los omitidos, con error o abortados se ven siempre. Tipografía con tokens `$fs-*` y tests es/en por tipo de entrada.
- Log DEBUG (`checkpoint.hook`) al guardar una entrada de historial del hook: disparador, juego, dispositivo, resultado, código y `historial_guardado`; sin secretos ni mensajes de excepción. Con INFO no cambia la salida.
- Historial del cierre automático: cuando no hay checkpoint de cierre queda una entrada (disparador «Cierre del juego», con dispositivo y juego, icono y texto en es y en) con un código estable: `err.hook.never_seen` (proceso no visto a tiempo, vigilancia descartada), `err.hook.busy` (ejecución en curso o lock ocupado, sin reintento), `err.hook.game_removed` (el juego ya no está en la configuración) y `err.hook.checkpoint_failed` (error del checkpoint, solo el tipo de excepción). «Omitido» y «error» se distinguen por el resultado. `GET /api/games/{juego}/hook-status` añade `code` y `params` a `last`, y el panel «Último aviso» muestra el motivo. Solo se registra: la sincronización no cambia.
- Límite de frecuencia del login y de `/api/hook/*`: sin cambio de umbrales; ahora hay tests que fijan su comportamiento (escala de esperas, sin escalada mientras está bloqueado, por IP, `X-Forwarded-For` con y sin `CHECKPOINT_TRUST_PROXY`) y está documentado en «Seguridad». Los fallos de una IP sin actividad durante 1 h se olvidan, para que el mapa en memoria no crezca sin límite.
- Tests: cobertura automática de las pruebas manuales de la rama. Ayuda de la clave pública con el panel abierto en es y en (Windows, Debian/Ubuntu y Arch: un comando exacto por card, etiquetas de ufw/firewalld, clave o marcador, y cada «Copiar» copia solo su comando; `KeyHelp` acepta `open`, `sys` y `distro` iniciales solo para pruebas); pestaña y README de Heroic sin «sin verificar»; historial del cierre automático extremo a extremo con el reloj del vigilante simulado (nunca visto, ocupado por ejecución en curso o lock, juego borrado, fallo del checkpoint sin mensaje, caso normal, fallo del historial); flujo HTTP completo del límite de frecuencia (escala, 429 con `Retry-After`, otra IP, olvido tras 1 h, contadores de login y hook separados). Se corrige un test que dejaba un hilo vivo escribiendo fuera de su carpeta temporal (aviso intermitente de excepción en un hilo) y se hace robusto el de `_proc_scan`.

## 1.6.0 (2026-11-10)

### Novedades

- API key de usuario en el perfil (sección «API key» del menú): generar, ver siempre con botón de copiar, regenerar (con confirmación; invalida la anterior) y revocar. Nuevos `GET|POST|DELETE /api/profile/apikey`. Se guarda cifrada en `data/profile/<id>/apikey.enc`; se cifra con Fernet (librería `cryptography`, nueva dependencia con wheels musllinux; clave derivada de `hub.secret`, 0600, junto a `config.yaml`, fuera de `data/`; el id de usuario va dentro del payload). Si la copia de seguridad cubre `/config` y `/data` juntos, excluye `hub.secret`.
- `GET /api/hook/ping` con `Authorization: Bearer ck_...` y router `/api/hook/*` con autenticación propia por API key (sin cookie ni Origin; alcance mínimo; `401` único para cualquier fallo; límite de frecuencia por IP con `429`). Base del futuro aviso de apertura de juego.
- `POST /api/hook/{juego}/opened?device=<dispositivo>` (Bearer): aviso de apertura de juego con sincronización previa bloqueante (copia al dispositivo el save más nuevo del hub antes de arrancar). Política de conflictos siempre `skip` (ignora la del juego y la global del scheduler): ante un conflicto no toca nada, avisa con `outcome: conflict` y queda en el historial; el hook nunca resuelve solo. Fallo de sync o dispositivo sin conexión: `200` con `outcome`, sin reintentos; ejecución en curso: `409`. Nuevo disparador `hook` («Aviso del juego») en el historial. Docs de lanzadores (Steam, Lutris) en el README, sección «Hooks».
- Cierre automático: tras `opened`, el hub vigila el proceso del juego en ese dispositivo (nuevo `backend/app/watcher.py`; sondeo del `process` con el transport) y, al cerrarse, hace el checkpoint solo, sin hook de cierre en el lanzador. Una vigilancia por juego (un nuevo `opened` la reemplaza); sondeo cada 15 s, espera de 10 s tras dejar de verlo y descarte si no se ve abierto en 2 min (`CHECKPOINT_HOOK_POLL`, `CHECKPOINT_HOOK_SETTLE`, `CHECKPOINT_HOOK_FIRST_SEEN`). Si el dispositivo deja de responder se trata como cierre. El checkpoint usa la política `skip`, el mismo lock que `opened` y no se reintenta si aborta o el lock está tomado. Nuevo disparador `hook_closed` («Cierre del juego» / «Game closed») en el historial. `opened` añade `watching` (y `watch_reason: "no_process"` si el juego no tiene `process`). Nuevo `GET /api/hook/watches` (Bearer) con las vigilancias activas. Las vigilancias viven en memoria: si el hub se reinicia se pierden y lo cubre el cron.

- Sección «Lanzadores» en Configuración (tarjeta propia tras la lista de juegos, plegada por defecto con Mostrar/Ocultar): un solo panel para todos los juegos con selector de juego (se recuerda en el navegador), selector de dispositivo, pestañas Steam / Steam Deck, Lutris, Heroic (sin verificar) y Windows (Playnite) con el comando completo listo para copiar (API key, id del juego y dispositivo codificados; URL del hub editable y recordada en el navegador), nota de dónde se pega, aviso de HTTP, de que falta la API key o de que el juego no tiene `process`. Debajo, «Último aviso» por dispositivo del juego elegido (tipo, hace cuánto, resultado y estado de la vigilancia; se refresca cada 15 s mientras el panel está desplegado). La tarjeta de cada juego guardado tiene el enlace «Ver comandos de lanzador», que elige ese juego y baja hasta el panel. Nuevo `GET /api/games/{juego}/hook-status` (sesión); las entradas de historial `hook` y `hook_closed` guardan el campo `device` (las antiguas, sin él, siguen siendo válidas). Nuevos componentes de UI `Tabs` y `CopyBox`; comandos en `frontend/src/launchers.js`.

- Indicador de vigilancia en la pestaña Sincronizar: la tarjeta de cada juego vigilado lleva un borde del color de su estado (discontinuo y ámbar sin latido) y una franja inferior con icono + texto: «Esperando a que arranque · dispositivo», «Jugando en dispositivo» con «desde HH:MM» (el icono pulsa, sin animación con `prefers-reduced-motion`), «Cerrando · guardando checkpoint…» o «Sin latido» (último sondeo con más de 3 intervalos `poll`). Sin vigilancia la tarjeta no cambia. El contador «N juegos en vigilancia» con lista desplegable (juego, dispositivo y estado) vive en la barra superior (ver más abajo). En móvil (<=640 px) la franja salta de línea, el nombre del juego se limita a 2 líneas, el chip de escritorio dice «● Vigilando · N ▾» (plural invariable) y se reduce a icono + número («99+» por encima de 99; el texto completo queda en `aria-label`) y la lista ocupa el ancho con 8 px de margen y scroll propio; chip y filas de la lista miden al menos 44 px (valor local, sin tocar `$touch`). Se actualiza consultando cada 5 s el nuevo `GET /api/watches` (sesión; `{now, watches}`); las vigilancias (también en `/api/hook/watches`) añaden `last_poll` y `poll`. Nuevos componentes de UI `WatchBar` y `WatchStatus` e icono `eye`; cadenas en es y en.

- Contador de vigilancia en la barra superior del hub, visible desde cualquier pestaña y oculto si no hay vigilancia (nuevo `WatchSummary`). La consulta de `/api/watches` sube a `App` (hook `useWatches`, una sola consulta cada 5 s con la pestaña visible, que además refresca al volver a ella): la barra y las tarjetas de Sincronizar comparten datos. Sin cambios de backend.
- Aviso de actualización en móvil: por debajo de 480 px sale de la barra y pasa al menú del perfil como entrada «Actualizar a vX.Y.Z» (es/en) que abre el mismo diálogo; el avatar lleva un punto con texto accesible mientras haya actualización aplicable. En >=480 px se queda como estaba.

### Cambios

- Menú del perfil reorganizado por grupos con separador y rótulo accesible: identidad; «Actualizar a vX.Y.Z» (móvil) justo debajo; Preferencias (Idioma y Tema con el mismo patrón de fila: icono + etiqueta + valor a la derecha, 44 px); Integración (API key, ahora plegable y cerrada por defecto, con `aria-expanded`; el contenido sigue montado); Cuenta (Salir y la versión debajo, discreta). Nuevas cadenas `profile.group.*` y `profile.themeLabel` (es/en; sustituye a `profile.theme`), iconos `globe` y `chevron`, `LanguageSelect` acepta `row`.
- Barra superior: el relleno compacto de las pestañas (.3rem) se aplica hasta 400 px (antes solo <=380 px; a 390 px iban con 1-5 px de margen) y, a <=340 px, el chip de vigilancia usa padding .3rem y gap .2rem (sigue en 44 px) para que quepa a 320 px.
- Pulso del punto verde de «Jugando en…» (franja de la tarjeta vigilada) ovalado en vez de circular: el icono era un ítem de rejilla de 1.1em de ancho y alto de línea, y el anillo (`box-shadow`) copiaba esa caja. Ahora `.watch-ico` es un cuadrado explícito (`width = height`, `aspect-ratio: 1`, `align-self: center`, `border-radius: 50%`); mismo blindaje en el punto de `WatchStatus`, el del chip de la barra y `.upd-dot`. Chip de escritorio: «● Vigilando · N ▾» en lugar de «N juegos en vigilancia» (plural invariable; `aria-label` conserva el texto completo; móvil sin cambios).
- Icono de la franja de la tarjeta vigilada descentrado (el punto `●` caía abajo a la derecha por las métricas del glifo; ◌ ↻ ⚠ igual y según la fuente del dispositivo). Ya no hay glifos de texto: `WatchBar` renderiza `.watch-ico > .watch-mark`; `running` es un punto CSS (`::before` al 55 %, centrado con `inset: 0; margin: auto`), `waiting` un anillo CSS de 2 px, `settling` el icono SVG nuevo `spinner` (gira sobre un cuadrado, sin desplazar el centro) y `stale` el SVG `alert`. La marca es un cuadrado de 1.1em con `place-items: center`; la caja `.watch-ico` mide el interlineado de la franja (`$watch-lh`) y va con `align-self: start`, así que en móvil, con el texto en varias líneas, el icono queda alineado con la primera. El pulso sigue circular; `prefers-reduced-motion` intacto. Sin cambios en `WatchStatus`, el punto del chip ni `.upd-dot` (ya son cajas cuadradas con fondo).
- Las cadenas `sync.watch.*` (franja, contador y lista de vigilancia) estaban dentro de `app.tab.sync` en es y en y la interfaz habría mostrado la clave en vez del texto; pasan a `sync.watch` (con test).
- Logs de nivel DEBUG en los endpoints de la API (logger `checkpoint.api`): una línea por petición `/api/*` (método, ruta, nombres de los parámetros de la query, estado, duración, IP) y detalle por endpoint (entrada con parámetros, resultado, errores y duración en `opened`, sync, dispositivos, config, versiones, API key y auth de hooks). Nunca se registran cabeceras, cookies, cuerpos, contraseñas, API keys ni tokens. Nuevo `CHECKPOINT_LOG_LEVEL` (`INFO` por defecto; `DEBUG` para verlos): con el nivel por defecto la salida no cambia.
- Trazas DEBUG del flujo apertura, vigilancia, cierre y sync (loggers `checkpoint.watcher`, `checkpoint.hook`, `checkpoint.sync`, `checkpoint.transport`): armado, reemplazo y cancelación de vigilancias, cada sondeo con su resultado, transiciones de estado, inicio del checkpoint de cierre y sus salidas silenciosas, duración y resultado de cada ejecución del hook, inicio y fin de cada sync con duración, huellas por lado (nº de ficheros, bytes), decisión, duración de pull/push y de cada comando ssh/rsync. Nunca rutas de claves, argumentos de comandos ni contenidos. El log INFO `hook ... resultado=` añade `code=` y `duración=`. Si falla el guardado en el historial tras un aviso se registra un warning con el tipo de excepción (antes se ignoraba en silencio); el comportamiento no cambia.
- `CopyBox` acepta `what` y el botón de copiar pasa a «Copiar comando de Steam» / «Copiar clave API» (antes «Copiar» a secas).
- La key del perfil usa el nuevo `CopyBox` (misma apariencia y comportamiento; clases `copybox-*` en lugar de `apikey-field` / `apikey-copy`).
- Sección «API key» del perfil rediseñada: bloque con fondo y encabezado con icono, key completa ajustada en varias líneas (antes se cortaba), copiar como botón de icono (copia → check), Regenerar y Revocar (variante `danger`, con borde en el color de error) del mismo tamaño en una fila, texto de ayuda de una frase y aviso de HTTP como `Alert` compacto. Nuevos iconos `key`, `copy` y `check`; `Alert` admite `compact`.

- La lógica de ejecutar un juego y traducir su resultado se extrae del ciclo del scheduler a `Scheduler.run_game` (sin cambios de comportamiento).
- `Input` (componente de UI) acepta `ref`; la función de copiar al portapapeles pasa a `src/clipboard.js` y la comparten `PublicKey` y la API key.

## 1.5.1 (2026-11-09)

### Cambios

- El registro de ejecuciones de la sincronización automática guarda como máximo las últimas 50 ejecuciones (límite fijo, antes 200). Un historial existente con más se recorta solo al leerlo o en la siguiente ejecución. Se mantiene el tope de 30 días. `GET /api/scheduler/history` acepta `limit` de 1 a 50 (por defecto 50).

## 1.5.0 (2026-11-09)

### Novedades

- Cabecera más limpia: pestañas y, en el extremo derecho, un icono de perfil que abre un menú con la foto, el nombre, el idioma, el tema, "Salir" y la versión. En móvil, el icono de la app va a la izquierda y la barra cabe sin scroll lateral.
- Foto de perfil guardada en el servidor (se ve igual en todos los dispositivos): se recorta al centro y se reduce a 256x256 en el navegador; JPG, PNG o WebP de hasta 2 MB. Nuevos endpoints `GET /api/profile`, `GET|PUT|DELETE /api/profile/photo`. La foto vive en `data/profile/<id>/` (id = SHA-256 truncado del usuario), lista para un futuro registro de usuarios; una foto en la ruta antigua `data/profile/photo.<ext>` se migra sola.

### Cambios

- El selector de idioma, el botón de tema y "Salir" salen de la cabecera y pasan al menú del perfil.

## 1.4.0 (2026-11-09)

### Novedades

- Instalable como app (PWA): manifest, iconos y aviso de instalación en móvil (instrucciones en iOS; botón "Instalar" en Android con HTTPS).

## 1.3.0 (2026-11-09)

### Correcciones

- El botón de tema pasa a 20px, con el cuadro solo en hover/foco (corrige el icono minúsculo de 1.2.0 y 1.2.1).

### Novedades

- El botón de salir lleva icono y texto en escritorio y solo icono en móvil.
- La tarjeta de juego aparece plegada por defecto, con botón "Mostrar más/menos"; se despliega sola ante errores de validación en campos ocultos.
- Literal "Máx. de versiones".

## 1.2.1 (2026-11-09)

### Correcciones

- El botón de tema muestra solo el icono sol/luna en todos los viewports.
- El botón de salir recupera su aspecto anterior (corrige el efecto colateral de 1.2.0).

### Novedades

- Nueva prop `iconOnly` en Button.

## 1.2.0 (2026-11-09)

### Novedades

- Escala tipográfica tokenizada en rem (texto normal de 15px).
- Componentes de UI compartidos (Button, Alert, Badge, Pill, Select, Checkbox, Switch, Input), con un único estilo cada uno.
- Icono sol/luna en el botón de tema en todos los viewports; el botón de salir también lleva icono en escritorio.

## 1.1.1 (2026-11-09)

### Correcciones

- Barra superior en móvil: se ven todas las pestañas completas sin scroll, el selector de idioma muestra un código corto centrado y el tema se cambia con un icono sol/luna.
- Tarjeta de sincronización programada: muestra solo la próxima ejecución.

## 1.1.0 (2026-11-08)

### Novedades

- Interfaz en **español e inglés**. Selector de idioma en la cabecera, una vez iniciada la sesión (Automático, Español, English; la pantalla de acceso no lleva selectores de idioma ni de tema); la elección se recuerda en el navegador y se aplica sin recargar. Fechas, tamaños, duraciones y plurales siguen el idioma activo.
- Variable opcional `CHECKPOINT_LANG` (`es` o `en`, por defecto `es`): idioma por defecto del servidor. Sin elección guardada en el navegador se usa este; «Automático» sigue usando el idioma del navegador. Un valor no soportado se ignora (español) y se avisa en el log de arranque. Comentada en `docker-compose.yml` y en `.env.example`.
- `GET /api/public` (sin sesión) informa del idioma por defecto para la pantalla de acceso.

### Cambios en el contrato de la API

El backend ya no devuelve texto para mostrar: devuelve códigos y parámetros y el frontend traduce (`frontend/src/locales/*.json`). Quien consuma la API desde fuera debe tenerlo en cuenta. Donde sigue habiendo un campo `message`, es un texto técnico de respaldo (el código con sus parámetros), no traducido.

| Dónde | Antes | Ahora |
|---|---|---|
| Errores HTTP (`detail`) | texto | `{"code": "err.<módulo>.<causa>", "params": {...}}` |
| `errors` de las respuestas 422 (config, ajustes, scheduler) | `{"campo": "texto"}` | `{"campo": {"code", "params"}}` (causas anidadas en `params.cause` / `params.causes`) |
| Estado de una sincronización (`GET /api/status`, evento `done` del stream) | `message` con texto | `code` y `params` (`message` es texto técnico de respaldo) |
| `error` de `GET /api/config` y del evento `config` (config.yaml inválido; `Snapshot.error`) | texto | `{code, params}` |
| `POST /api/config/restore`, `POST /api/versions/{juego}/restore` | `message` con texto | `code` y `params` (más `message` técnico) |
| `POST /api/devices/test` | `message` con texto | `code` y `params`; con varias rutas, `results` con `code`/`params` por ruta |
| `GET /api/scheduler` (`last_status`) y `GET /api/scheduler/history` (entradas y juegos) | `message` con texto | `code` y `params`; las entradas guardadas antes de este cambio se leen tal cual (solo `message`, en español) |

Se mantienen en español: la CLI, los logs internos del servidor y las líneas del log técnico de cada ejecución.

## 1.0.0 (2026-11-08)

Primera versión estable.

### Novedades

- Comprobación de actualizaciones en instalación nativa, con canal Estable o Pruebas (pre-releases). En Docker no se aplica.
- Imagen publicada en GHCR con las etiquetas `latest` (estable), `beta` (pre-releases) y la versión fija.
- La versión instalada se muestra en el pie de la interfaz.
- El modo de prueba se llama «Simulación (dry-run)» en la interfaz y en los registros.
- El `docker-compose.yml` usa la imagen publicada (`ghcr.io/mcondepogh/checkpoint:latest`) y solo pasa las variables obligatorias.
- Sincronización automática con registro de ejecuciones y política ante conflictos configurable.

### Cambios incompatibles

Si vienes de una versión anterior (0.x o 1.0.0-rc), revisa esta lista antes de actualizar. No hay migrador automático.

| Qué cambia | Qué hacer |
|---|---|
| Se elimina el prefijo `SAVESYNC_*` (variables de entorno y comando `savesync` de la imagen). | Renombra las variables a `CHECKPOINT_*` y usa `checkpoint` en `docker exec`. |
| `name` es obligatorio en cada dispositivo y cada juego. Un `config.yaml` antiguo (indexado por nombre, sin `name`) ya no se convierte. | Añade `name: ...` a cada dispositivo y juego. La clave del mapa es el id interno y no debe cambiar: así se conservan los saves, versiones y logs ya guardados en `data/`. |
| `os: steamos` ya no es válido. | Cámbialo a `os: linux`. |
| Variables de entorno eliminadas: `CHECKPOINT_AUTO_*`, `CHECKPOINT_UPDATE_*`, `CHECKPOINT_CONFIG`, `CHECKPOINT_DATA`, `CHECKPOINT_SSH_KEY`, `CHECKPOINT_KNOWN_HOSTS`, `CHECKPOINT_STATIC`, `CHECKPOINT_SSH_TIMEOUT`, `CHECKPOINT_VERSION_FILE` y `CHECKPOINT_IN_DOCKER`. | Quítalas del `.env` y del compose. La sincronización automática y la comprobación de versiones se ajustan desde Configuración. Sin Docker, usa `CHECKPOINT_HOME_DIR` para cambiar la carpeta base. `CHECKPOINT_RUNTIME=docker\|native` sustituye a `CHECKPOINT_IN_DOCKER`. |
| Variables que se conservan: `CHECKPOINT_USER`, `CHECKPOINT_PASSWORD`, `CHECKPOINT_PORT`, `CHECKPOINT_HOST`, `CHECKPOINT_HOME_DIR`, `CHECKPOINT_SESSION_HOURS`, `CHECKPOINT_COOKIE_SECURE`, `CHECKPOINT_TRUST_PROXY` y `CHECKPOINT_RUNTIME`. | Nada. |
| En Docker la comprobación de nuevas versiones no se aplica nunca (antes se podía forzar con `CHECKPOINT_UPDATE_CHECK=1`). | Actualiza la imagen a mano (`docker compose pull` o reconstruye). La versión instalada se ve en el pie de la interfaz. |
| La zona horaria por defecto de `docker-compose.yml` es `UTC` (antes `Europe/Madrid`). | Añade `TZ: ...` en `environment:` del compose si quieres otra. |
| Endpoints eliminados: `GET /api/version` (la versión instalada viaja en el campo `actual` de `GET /api/updates`) y `GET /api/config/status`. | Si los usabas desde fuera, usa `/api/updates` y `/api/config`. |
| Se dejan de leer formatos antiguos de datos: estados de `data/status/*.json` con el nombre en `game`, historial de la sync automática indexado por nombre y la caché de versiones sin canal. | Nada: se regeneran solos en la siguiente ejecución o comprobación. |
