# checkpoint-client

Cliente de [Checkpoint](../README.md) para Linux y Windows: sincroniza los guardados de tus juegos con el hub por HTTP, con una clave de dispositivo `ckd_` y **sin SSH**. Es una CLI (sin interfaz gráfica ni bandeja). En Windows se instala con el modo «Solo cliente» del instalador del hub (ver «Windows»); el resto de este documento describe la CLI, igual en ambos sistemas salvo donde se indica.

Estado: núcleo, vigilante, arranque automático, llavero y aviso de versión nueva en Linux (`0.1.0`, sin publicar). En Windows el instalador y el flujo completo están escritos y cubiertos por pruebas y por el CI, pero aún sin probar en un Windows real (ver «Pendiente en Windows»).

## Instalación

Necesita Python 3.12 o superior. Desde esta carpeta:

```bash
pipx install .
```

## Vincular este equipo

```bash
checkpoint-client link http://192.168.1.10:8088
```

Muestra un código de 6 dígitos. Acéptalo en el hub (Configuración > Biblioteca > Solicitudes de vinculación). La clave `ckd_` se guarda una sola vez (ver «Dónde se guarda la clave»); nunca se imprime. `checkpoint-client unlink` la borra de este equipo (la revocación real se hace en el hub, en Dispositivos).

## Windows

El cliente de Windows se instala con el mismo instalador del hub (`Checkpoint-Setup-<versión>.exe`, adjunto a cada Release), en su modo **Solo cliente**. El instalador es uno solo con dos modos: «Hub completo» (no incluye el cliente) y «Solo cliente» (instala `checkpoint-client.exe` y no el hub). Si no hay Release con el instalador, se construye en un Windows con Python 3.12, Node, Git for Windows (bash) e Inno Setup (`build.ps1` lo instala con choco si falta):

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
```

El resultado queda en `packaging\windows\Output\Checkpoint-Setup-<versión>.exe` (con su `.sha256`).

1. **SmartScreen**: el instalador no está firmado. Pulsa «Más información» y luego «Ejecutar de todos modos».
2. **Modo**: en el asistente elige «Solo cliente». Se salta el paso de credenciales del hub y pide la URL del hub (`http://` o `https://`, sin espacios ni comillas). Antes de avanzar, el instalador comprueba que esa dirección responde como un hub de Checkpoint; si no, avisa y puedes corregirla o continuar de todos modos (por ejemplo, con el hub apagado). La instalación silenciosa (`/VERYSILENT`) es siempre «Hub completo», porque es la que usa la actualización con un clic del hub.
3. **PATH**: el instalador añade su carpeta (`%LOCALAPPDATA%\Programs\Checkpoint`) al PATH del usuario (no toca el del sistema ni pide Administrador), para que `checkpoint-client` funcione en PowerShell y cmd. Abre una consola NUEVA después de instalar: las que ya estaban abiertas no ven el cambio.
4. **Vincular**: la casilla «Vincular este equipo con el hub ahora» ejecuta `checkpoint-client.exe link <url>`, que muestra un código de 6 dígitos para aceptar en el hub (Configuración > Biblioteca > Solicitudes de vinculación). Si `link` falla o se cancela, el instalador avisa y no registra el arranque. Con la casilla desmarcada se instala sin vincular ni registrar el arranque (la pantalla final lo indica y recuerda el comando): vincula después a mano con `checkpoint-client link <url>` y ejecuta `checkpoint-client install`.
5. **Arranque al iniciar sesión**: tras vincular, el instalador ejecuta `checkpoint-client install`, que crea la Tarea Programada `Checkpoint-Client` (a tu nombre, sin Administrador y sin ventana) que arranca el vigilante (`watch`) al iniciar sesión. `checkpoint-client uninstall` la quita sin tocar la vinculación.
6. **Dónde se guarda la clave**: solo en el Credential Manager de Windows (servicio `checkpoint-client`, usuario `<dispositivo>@<hub>`). Nunca hay alternativa a fichero (el modo 0600 no protege en Windows): si el Credential Manager no está disponible, `link` se niega a guardar la clave. La configuración (hub, dispositivo, caché) está en `%USERPROFILE%\.config\checkpoint-client`.
7. **Desinstalar**: desde «Aplicaciones instaladas». El desinstalador ejecuta `checkpoint-client unlink` (borra la clave de este equipo; la revocación real se hace en el hub, en Dispositivos), quita la carpeta del PATH del usuario, elimina la tarea `Checkpoint-Client`, cierra `checkpoint-client.exe` y pregunta si borrar también `%USERPROFILE%\.config\checkpoint-client` (por defecto se conserva).
8. **Actualizar**: `checkpoint-client check-update` avisa de una versión nueva, pero solo da la URL y el comando `pipx` del wheel (válido para una instalación con pip, no para el `.exe`) y no instala nada. Para actualizar el cliente instalado, descarga el instalador de la Release y vuelve a ejecutarlo en modo «Solo cliente»: reemplaza los ficheros en el sitio y conserva la vinculación y los datos. Un botón de actualización con un clic para el cliente queda como mejora futura.

### Pendiente en Windows

Aún sin probar en un Windows real: la compilación del instalador y su flujo completo, el `link` interactivo lanzado por el instalador, y que el Credential Manager funcione en el `.exe` congelado (el smoke del CI no ejercita ese backend). Limitaciones conocidas: en modo «Solo cliente» la entrada de «Aplicaciones instaladas» sale sin icono; y si `CHECKPOINT_CLIENT_CONFIG_DIR` apunta a otra carpeta, el desinstalador sigue usando `%USERPROFILE%\.config\checkpoint-client` (no la respeta). En CI, el job `client-windows` ejecuta las pruebas del cliente en Windows, lo congela con PyInstaller y pasa `packaging\windows\smoke-client.ps1` al `.exe` (`version` y `status` sin vincular).

## Uso

```bash
checkpoint-client games                     # juegos del hub para este equipo
checkpoint-client sync <juego>              # sincroniza un juego (o --all)
checkpoint-client sync <juego> --dry-run    # solo comprueba
checkpoint-client sync <juego> --resolve hub|device   # resuelve un conflicto
checkpoint-client run <juego> -- <comando>  # baja, lanza el juego y sube al cerrarlo
checkpoint-client watch                     # vigila los juegos y sube su guardado al cerrarse
checkpoint-client install                   # el vigilante arranca solo al iniciar sesión (systemd --user)
checkpoint-client uninstall                 # quita el arranque automático
checkpoint-client status                    # vinculación, conexión, vigilante y versión
checkpoint-client version                   # versión instalada
checkpoint-client check-update              # avisa si hay una versión nueva (no instala nada)
```

`<juego>` es el id que muestra `games`. Códigos de salida: 0 correcto, 1 error, 2 uso, 3 conflicto (no se toca nada).

### Versión nueva (`version`, `check-update`)

`version` imprime la versión instalada (semver propio del cliente; no depende de la del hub). `check-update` consulta la última Release estable del repositorio en GitHub (API pública, sin token y sin enviar la clave de este equipo), busca en ella el wheel `checkpoint_client-X.Y.Z-*.whl` y, si su versión es mayor que la instalada, lo dice y da el comando para actualizar:

```text
Hay una versión nueva: 1.2.0 (instalada: 1.0.0).
pipx install --force https://github.com/.../checkpoint_client-1.2.0-py3-none-any.whl
```

Solo avisa: no descarga ni instala nada, y no hace falta estar vinculado. Reglas:

- **Release sin wheel** (por ejemplo una Release solo del hub): cuenta como «sin versión nueva» y dice «El cliente está al día». Una pre-release no cuenta (solo canal estable).
- **Caché:** la última respuesta correcta se guarda hasta 6 horas en `~/.config/checkpoint-client/update_cache.json`, así que una Release recién publicada puede tardar hasta 6 h en avisarse (para forzarlo, borra ese fichero). Un fallo no se guarda.
- **Fallos:** sin red, tiempo agotado (5 s), límite de consultas de GitHub o respuesta no válida dan «No se pudo comprobar la versión nueva: {motivo}.» y salida 1.
- Ningún otro comando consulta GitHub (ni `status`, ni `sync`, ni `watch`).
- Para probar sin red real, la variable `CHECKPOINT_CLIENT_RELEASES_URL` sustituye la URL de la API de Releases.

### Protocolo con el hub

El cliente declara su protocolo (`PROTOCOL = 1` en `checkpoint_client/__init__.py`, un entero) y el hub anuncia el suyo y el mínimo que acepta (`protocol` y `min_plugin_protocol` en `GET /api/hook/ping`; el hub no cambia). `status` muestra `protocolo:` (el del cliente) y comprueba la compatibilidad:

- **Cliente demasiado antiguo** (su protocolo es menor que el mínimo del hub): «Este cliente es demasiado antiguo para el hub (exige el protocolo {min} y este es el {n}). Actualízalo; mientras tanto no se sincroniza.» (stderr, salida 1). `sync`, `games`, `run` y `watch` se niegan antes de tocar nada ni lanzar el juego.
- **Hub antiguo** (no anuncia protocolo): «El hub es de una versión antigua (no anuncia su protocolo): puede que algo no funcione. Actualiza el hub.» Solo avisa, no bloquea.
- La comprobación es un `ping` al empezar cada comando; un `watch` ya en marcha no la repite.

### Vigilante (`watch`)

Detecta con `psutil` cuándo se abre y se cierra cada juego, por el nombre de proceso (`process`) que el hub da para este equipo (se configura en el hub). Al cerrar espera unos segundos, sube el guardado y avisa al hub. No baja nada antes de abrir: si el juego ya estaba abierto al arrancar el vigilante, tampoco; sube al cerrarlo. Si el hub no responde al cerrar, el cierre queda en una cola en disco (`~/.config/checkpoint-client/watch.json`) y se reintenta cada minuto, también tras reiniciar. Un juego sin `process` se avisa y se omite (`run` sigue funcionando). Con el juego abierto, `sync` a mano lo rechaza.

Solo corre un `watch` por equipo, y `run`, `sync` y `watch` no tocan a la vez el mismo juego (ficheros de lock en `~/.config/checkpoint-client/locks`). Con Wine/Proton el proceso es un `.exe` bajo Linux: la detección está pensada para ello pero no verificada con un juego real.

Al bajar, la carpeta anterior queda en `<carpeta>.checkpoint-backup` (una copia). Cada ruta que da el hub se valida antes de tocar nada: no se aceptan el directorio personal ni carpetas del sistema.

### Arranque automático (Linux, `systemd --user`)

```bash
checkpoint-client install     # crea y activa la unidad; el vigilante arranca al iniciar sesión
systemctl --user status checkpoint-client
checkpoint-client uninstall   # detiene el vigilante, desactiva y borra la unidad
```

`install` escribe `~/.config/systemd/user/checkpoint-client.service` (o bajo `$XDG_CONFIG_HOME`), con `ExecStart` apuntando por ruta absoluta al `checkpoint-client` del entorno donde está instalado (sin shell), `Restart=on-failure` y `RestartSec=30`. La unidad no lleva claves ni la dirección del hub: el vigilante lee la vinculación de `~/.config/checkpoint-client` como siempre, así que hay que haber hecho `link` antes. Es idempotente: repetirlo reescribe la unidad y la reinicia solo si cambió; si falla, deja la unidad como estaba. Si se mueve o reinstala el cliente (otro entorno de pipx), vuelve a ejecutar `install`. `uninstall` no borra la vinculación ni los datos. Para parar, systemd manda SIGTERM: el vigilante termina limpio («Vigilante detenido.») y suelta su lock. Si `systemd --user` no está disponible (sin sesión de usuario de systemd), `install` y `uninstall` lo dicen y no cambian nada. Con el servicio activo, `status` muestra `vigilante: activo` y `sync` a mano con un juego abierto dice que el vigilante lo sincronizará al cerrarlo.

Los logs del servicio están en el diario: `journalctl --user -u checkpoint-client`. Para que arranque sin iniciar sesión en una pantalla (p. ej. tras un reinicio sin login) haría falta `loginctl enable-linger`: no lo hace `install`.

## Dónde se guarda la clave

La clave `ckd_` de este equipo no queda en claro si hay llavero:

- **Con llavero del sistema** (Secret Service: GNOME Keyring, KWallet...; biblioteca `keyring`): la clave vive allí, con servicio `checkpoint-client` y usuario `<dispositivo>@<hub>` (el id de dispositivo lo da el hub al vincular). `~/.config/checkpoint-client/settings.json` solo guarda metadatos (hub, dispositivo) y `"key_store": "keyring"`.
- **Sin llavero** (Linux sin Secret Service, sesión sin escritorio, error al usarlo): la clave se guarda en `settings.json` (0600, carpeta 0700) con `"key_store": "file"`, y `link` lo avisa con la ruta.
- **Migración:** una clave que esté en `settings.json` (versiones anteriores o alternativa a fichero) se mueve sola al llavero en cuanto hay uno: se guarda, se lee de vuelta y solo entonces se borra del fichero. Si el llavero falla, la clave se queda donde estaba.
- `unlink` borra la clave del llavero y del fichero. La revocación real se hace en el hub, en Dispositivos.
- Si el llavero está bloqueado o ya no tiene la clave, el cliente dice «No se pudo leer la clave del llavero (bloqueado o borrada). Desbloquéalo o ejecuta «checkpoint-client link --force».» (salida 1) en vez de «no vinculado»: desbloquéalo o vuelve a ejecutar `link --force`.

Comprobarlo a mano: `secret-tool lookup service checkpoint-client username <dispositivo>@<hub>` (o Seahorse/KDE Wallet) debe mostrar la clave y `grep ckd_ ~/.config/checkpoint-client/settings.json` no debe encontrar nada.

## Desarrollo

El código puro común con el plugin de la Deck (manifiesto local, URL del hub, nombre del dispositivo, redacción y compatibilidad por protocolo) vive en [`../checkpoint-core`](../checkpoint-core/README.md) y el wheel lo lleva dentro (`checkpoint_core`), sin dependencia aparte. Para construir un wheel: `python -m build --wheel` (el sdist por defecto no es posible, porque el core está fuera de esta carpeta).

```bash
pip install -e '.[dev]'
pytest            # tests con un hub falso
pytest -m integration   # contra el hub real; se omite sin las dependencias del backend
ruff check . && ruff format --check .
```
