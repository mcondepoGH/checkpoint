# Registro de cambios del cliente

## 0.4.3 - 2026-12-22 (con el hub 2.15.1)

Consolida la versión preliminar 0.4.3-rc.1.

### Mejoras

- **Vigilante más ligero:** en cada revisión solo vuelve a leer los programas nuevos y los de tus juegos, y hace un repaso completo cada minuto. Gasta mucho menos procesador mientras juegas.

## 0.4.3-rc.1 - 2026-12-22 (con el hub 2.15.1-rc.4)

Versión preliminar.

### Mejoras

- **Vigilante más ligero:** en cada revisión solo vuelve a leer los programas nuevos y los de tus juegos, y hace un repaso completo cada minuto. Gasta mucho menos procesador mientras juegas.

## 0.4.2 - 2026-12-15 (con el hub 2.14.4)

Consolida la versión preliminar 0.4.2-rc.1.

### Mejoras

- **Vigilante en reposo:** ya no revisa los programas abiertos cada 2 s si ningún juego vigilado lo necesita (sin juegos, o solo juegos de Steam en Windows, que se detectan por el registro).

## 0.4.2-rc.1 - 2026-12-14 (con el hub 2.14.4-rc.2)

Versión preliminar.

### Mejoras

- **Vigilante en reposo:** ya no revisa los programas abiertos cada 2 s si ningún juego vigilado lo necesita (sin juegos, o solo juegos de Steam en Windows, que se detectan por el registro).

## 0.4.1 - 2026-12-14 (con el hub 2.14.2)

Consolida las versiones preliminares 0.4.1-rc.1 y 0.4.1-rc.2.

### Arreglos

- **`link` sobre un equipo ya vinculado:** si la clave guardada ya no vale en el hub, vincula de nuevo sin pedir `--force`; si vale, lo dice y termina sin error.
- **Vinculación con un hub lento:** la consulta que espera la aceptación aguarda hasta 30 s (antes 10 s); un NAS lento ya no provoca «La solicitud caducó».
- **Instalador de Windows:** si no se puede vincular, la consola de `link` se queda abierta hasta pulsar Intro (nueva opción `link --pause-on-error`), y ya no pregunta por el arranque automático.

## 0.4.1-rc.2 - 2026-12-14 (con el hub 2.14.2-rc.2)

### Arreglos

- **Vinculación con un hub lento:** la consulta que espera la aceptación del usuario aguarda hasta 30 s (antes 10 s), así que un NAS lento ya no provoca «La solicitud caducó». El hub también entrega ahora la misma clave si la consulta se repite.
- **Instalador de Windows:** si no se puede vincular, la consola de `link` se queda abierta hasta pulsar Intro para que se vea el motivo (nueva opción `link --pause-on-error`), y ya no pregunta por el arranque automático, que instala el propio instalador.

## 0.4.1-rc.1 - 2026-12-14 (con el hub 2.14.2-rc.1)

### Arreglos

- **`link` sobre un equipo ya vinculado:** si la clave guardada ya no vale en el hub, vincula de nuevo sin pedir `--force`; si vale, lo dice y termina sin error.

## 0.4.0 - 2026-12-13 (con el hub 2.14.0)

Consolida las versiones preliminares 0.4.0-rc.1 y 0.4.0-rc.2: juegos de Steam y Lutris sin `process` en Linux y de Steam en Windows.

### Arreglos

- **`games --check`:** devuelve error aunque otro juego esté en conflicto, igual que `sync --all`.
- **Registros:** las claves pegadas a otro texto con guion bajo también se ocultan.
- **`link --force`:** con texto de ayuda.

## 0.4.0-rc.2 - 2026-12-11 (con el hub 2.14.0-rc.2)

### Novedades

- **Juegos de Steam sin `process` en Windows:** `checkpoint-client watch` reconoce el juego de Steam abierto por el `RunningAppID` de Steam en el registro. Si el juego tiene `process`, sigue mandando ese.

## 0.4.0-rc.1 - 2026-12-11 (con el hub 2.14.0-rc.1)

### Novedades

- **Juegos de Steam y Lutris sin `process`:** en Linux, `checkpoint-client watch` reconoce el juego abierto por el entorno del proceso (Steam por su appid; Lutris por su prefijo de Wine, que contiene la ruta de guardado). Si el juego tiene `process`, sigue mandando ese.

## 0.3.1 - 2026-12-11 (con el hub 2.13.1)

### Arreglos

- **Carpetas personales protegidas:** en Linux, `~/Documents`, `~/Desktop`, `~/Downloads` y el resto de carpetas XDG (también los nombres de `~/.config/user-dirs.dirs`); en Windows, `Documents`, `Desktop`, `Downloads`, `Music`, `Pictures`, `Videos` y `Saved Games`. Ya no valen como carpeta de un juego, porque una descarga del hub la sustituiría entera; sus subcarpetas sí.

## 0.3.0 - 2026-12-11 (con el hub 2.13.0)

Consolida la versión preliminar 0.3.0-rc.1, sin cambios: `link --token`, `link --no-install` y la pregunta de arranque automático en `link` sin token.

## 0.3.0-rc.1 - 2026-12-11 (con el hub 2.13.0-rc.1)

### Novedades

- **`link --token <token>`:** vincula canjeando un token de un solo uso del hub (sin código de 6 dígitos) y deja instalado el arranque automático (systemd --user o Tarea Programada), sin `install` aparte. No admite `--name` (el nombre lo fija el hub). El token nunca se imprime ni se guarda.
- **`link --no-install`:** vincula sin instalar el arranque automático.
- **`link` sin token** pregunta al final `¿Instalar el arranque automático? [S/n]` en una terminal interactiva; sin ella no pregunta ni instala y indica `checkpoint-client install`.

## 0.2.3 - 2026-12-10 (con el hub 2.12.3-rc.1)

### Correcciones

- **`~/homebrew` protegido:** `sync` ya no acepta `~/homebrew` como carpeta del juego (igual que el plugin de la Deck). La validación de rutas y del manifiesto viene ahora de `checkpoint-core`.

## 0.2.2 - 2026-12-10 (con el hub 2.12.2-rc.1)

### Correcciones

- **`run` espera al juego:** si el lanzador sale y el juego sigue abierto, `run` avisa («<juego> sigue abierto: espero a que se cierre para sincronizar.») y espera a que se cierre antes de sincronizar. Antes subía la partida a medias.
- **`watch` con el hub caído:** arranca igualmente y reintenta cargar los juegos en cada vuelta hasta que el hub responde. Antes salía con error. Con una clave rechazada sigue fallando al arrancar.

## 0.2.1 - 2026-11-30 (con el hub 2.8.1)

### Correcciones

- **`update` con pipx que usa `uv`:** pipx recientes crean el entorno con `uv`, que rechaza reemplazar uno existente y hacía fallar `update` con «pipx no pudo instalar la versión nueva: error: Failed to create virtual environment». Ahora el cliente ejecuta pipx con `UV_VENV_CLEAR=1` (los pipx sin `uv` la ignoran) y la orden manual que muestra es `UV_VENV_CLEAR=1 pipx install --force <url del wheel>`.
- **Nota para quien tenga el 0.2.0:** con un pipx que use `uv`, `update` falla; actualiza una vez a mano con `UV_VENV_CLEAR=1 pipx install --force <url del wheel>`.
- **README:** guía de instalación paso a paso (requisitos, pipx por distribución, wheel de la Release).

## 0.2.0 - 2026-11-30 (con el hub 2.8.0)

### Cambios

- **`update`:** `checkpoint-client update [--yes]` consulta la última Release estable (sin caché), pregunta «¿Actualizar? [s/N]» y actualiza. Linux: descarga el wheel, comprueba su SHA-256 con el `.sha256` de la Release, instala con `pipx install --force` (mismo Python del entorno) y reinicia la unidad systemd si existe; sin pipx, no cambia nada y da la orden manual. Windows (cliente instalado con el instalador): descarga el `Checkpoint-Setup-<versión>.exe` de la misma Release, comprueba su SHA-256 y lo lanza desacoplado con `/MODE=client`. No toca la configuración ni la vinculación. Sin `.sha256`, con SHA-256 distinto o sin red, no instala nada. Pendiente de probar en Windows y Linux reales.
- **Aviso de versión nueva:** `status` añade «Hay una versión nueva: {v} (instalada: {c}). Actualiza con: checkpoint-client update.» (con la caché de 6 h; un fallo no dice nada) y el vigilante lo apunta en su registro una vez por versión (comprueba al arrancar y cada 24 h). Solo avisan.
- **Release:** el wheel se publica con su `<wheel>.sha256` (`<hash>  <nombre>`).

## 0.1.0 - sin publicar

Primer núcleo del cliente de Checkpoint para Linux (sin SSH).

### Cambios

- **Vinculación:** `checkpoint-client link <hub>` pide una solicitud con código de 6 dígitos, espera a que se acepte en el hub y guarda la clave `ckd_` en `~/.config/checkpoint-client/settings.json` (0600).
- **Juegos y sincronización:** `games`, `sync <juego>|--all [--dry-run] [--resolve hub|device]` y `status`, con el motor del plugin de la Deck (huella, subida y bajada reanudables, commit, conflicto sin tocar nada).
- **Lanzador:** `run <juego> -- <comando>` baja el guardado, lanza el comando y lo sube al cerrarlo.
- **Vigilante:** `watch` detecta con `psutil` la apertura y el cierre de cada juego por su `process` en el hub y sube el guardado al cerrar (espera unos segundos a que se liberen los ficheros) y avisa `opened`/`closed`. No baja antes de abrir; si el juego ya estaba abierto al arrancar, sube al cerrarlo. Con el hub caído al cerrar, el cierre queda en una cola en disco y se reintenta. Un juego sin `process` se avisa y se omite. `sync` a mano rechaza con el juego abierto.
- **Exclusión mutua:** ficheros de lock en el directorio de configuración: un solo `watch` y un solo proceso del cliente por juego a la vez (`run`, `sync` y `watch`).
- **Dependencias:** `psutil` y `keyring`.
- **Código común:** el manifiesto local, la URL del hub, el nombre del dispositivo, la redacción de claves y la compatibilidad por protocolo salen de `checkpoint_core` (carpeta `checkpoint-core/`, compartida con el plugin de la Deck, sin copias). El wheel lo lleva dentro; se construye con `python -m build --wheel`. Sin cambios de comportamiento.
- **Textos:** aprobados por el usuario los que estaban pendientes: salida de `games` (tabuladores), claves de `status`, mensajes de `--dry-run`, errores de uso, «No se pudo lanzar el comando: {motivo}.», «--name: » y el inglés de argparse.
- **Textos del vigilante (aprobados por el usuario):** «Ya hay un vigilante en marcha.» (segundo `watch`); `status` gana la línea `vigilante: activo` o `vigilante: parado` (mira el lock sin tomarlo); con un vigilante activo, `sync` a mano con el juego abierto dice «{juego} está abierto: no se sincroniza. El vigilante lo sincronizará al cerrarlo.» (sin vigilante, se mantiene «Ciérralo y vuelve a intentarlo.»).
- **Arranque automático (Linux):** `install` crea y activa la unidad `systemd --user` `checkpoint-client` (ruta absoluta del entorno, sin shell ni secretos, `Restart=on-failure`) y `uninstall` la desactiva, detiene el vigilante y la borra sin tocar la vinculación ni los datos. Idempotente; si algo falla deja la unidad como estaba. Sin `systemd --user` dice «systemd --user no está disponible en esta sesión.»; fuera de Linux, «El arranque automático solo está disponible en Linux (systemd).»
- **Arranque automático (Windows):** en `win32`, `install` crea con `schtasks` la Tarea Programada `Checkpoint-Client` (`/SC ONLOGON /RL LIMITED /IT /F`, sin administrador, ruta absoluta de `pythonw.exe -m checkpoint_client watch` si existe, sin shell ni secretos) y `uninstall` la borra si existe. Idempotente. Mismas reglas que en Linux (exige vinculación al instalar). El de sistema no soportado pasa a «El arranque automático solo está disponible en Linux (systemd) y Windows (Tarea Programada).»
- **Parada limpia:** `watch` trata SIGTERM (la señal con la que systemd para el servicio) como Ctrl+C: imprime «Vigilante detenido.» y suelta el lock.
- **Textos de desinstalación (aprobados por el usuario):** «Desinstalado el arranque automático y detenido el vigilante de systemd.» (en Linux `uninstall` hace `disable --now`) y «No se pudo quitar la unidad systemd --user: {motivo}.».
- **`install` exige vinculación:** si este equipo no está vinculado sale con código 1 y «Este equipo no está vinculado. Ejecuta «checkpoint-client link <hub>».», sin escribir ni activar la unidad.
- **Llavero:** la clave `ckd_` se guarda en el llavero del sistema (`keyring`, servicio `checkpoint-client`, usuario `<dispositivo>@<hub>`) y `settings.json` solo guarda metadatos y `key_store` (`keyring` o `file`). Sin llavero disponible, alternativa en `settings.json` (0600) con aviso de la ruta. Una clave antigua en `settings.json` se migra al llavero (se lee de vuelta antes de borrarla del fichero; si falla, no se pierde) y `unlink` la borra de donde esté. Textos aprobados de la tarjeta: «Clave guardada en el llavero del sistema.» (al migrar, por stderr), «No hay llavero disponible: la clave se guarda en {ruta} (solo legible por tu usuario).» y «Vinculado a {device}. Clave guardada en {llavero|fichero}.».
- **Aviso de migración fallida (texto aprobado por el usuario):** si había llavero pero no pudo guardar la clave antigua de `settings.json` (o no la devolvió al leerla de vuelta), antes fallaba en silencio; ahora dice por stderr «No se pudo mover la clave al llavero; se mantiene en {ruta}.». Sale una vez por ejecución (no en cada llamada) y solo con llavero presente (sin llavero es el caso normal, sin aviso). La clave no se pierde.
- **Llavero bloqueado o clave borrada (texto aprobado por el usuario):** si `settings.json` dice `key_store: "keyring"` pero el llavero no devuelve la clave, el cliente ya no dice «Este equipo no está vinculado», sino «No se pudo leer la clave del llavero (bloqueado o borrada). Desbloquéalo o ejecuta «checkpoint-client link --force».» (stderr, salida 1). Sin ajustes de vinculación (o tras `unlink`) sigue saliendo el texto de no vinculado.
- **`version` y `check-update`:** `version` imprime la versión instalada. `check-update` consulta la última Release estable de GitHub (`mcondepoGH/checkpoint`, API pública con `urllib`, 5 s de tiempo máximo, sin token ni clave) y obtiene la versión nueva del wheel `checkpoint_client-X.Y.Z-*.whl` de sus assets; si es mayor que la instalada, avisa y da `pipx install --force <url del wheel>`. Solo avisa: no instala. Una Release sin wheel (o solo con pre-releases) cuenta como «sin versión nueva» («El cliente está al día»). Caché de 6 h como máximo en `update_cache.json` (0600; los fallos no se guardan). Ningún otro comando consulta GitHub. Textos de la tarjeta; los motivos de «No se pudo comprobar la versión nueva: {motivo}.» (`UPDATE_REASONS` en `texts.py`) están aprobados por el usuario: «no se pudo conectar con GitHub», «GitHub no respondió a tiempo», «GitHub limitó las consultas, inténtalo más tarde», «GitHub respondió con un error» y «la respuesta de GitHub no es válida».
- **Semver compartido:** la comparación de versiones viene de `checkpoint_core.version` (la misma que usa el plugin).
- **Protocolo en `status` y bloqueo de la sincronización:** `status` muestra `protocolo:` (el del cliente, `PROTOCOL = 1`) aunque el cliente sea demasiado antiguo, y después da el aviso («Este cliente es demasiado antiguo para el hub (exige el protocolo {min} y este es el {n}). Actualízalo; mientras tanto no se sincroniza.», salida 1; hub sin protocolo: «El hub es de una versión antigua (no anuncia su protocolo): puede que algo no funcione. Actualiza el hub.», salida 0). `sync`, `games`, `run` y `watch` ya se negaban con un cliente antiguo; ahora lo cubren tests para cada uno.
- **Textos de ayuda y `version` (aprobados por el usuario):** `version` imprime solo el número de versión y ninguna ayuda lleva punto final (se quita el de la ayuda general).
