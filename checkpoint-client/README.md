# checkpoint-client

Cliente de [Checkpoint](../README.md) para Linux y Windows: sincroniza los guardados de tus juegos con el hub por HTTP, con una clave de dispositivo `ckd_` y **sin SSH**. Es una CLI (sin interfaz gráfica ni bandeja). En Windows se instala con el modo «Solo cliente» del instalador del hub (ver «Windows»); el resto de este documento describe la CLI, igual en ambos sistemas salvo donde se indica.

Estado: núcleo, vigilante, arranque automático, llavero, aviso de versión nueva y actualización desde el propio cliente (`checkpoint-client update`) en Linux (`0.4.3`). En Windows, el instalador en modo «Solo cliente» y su flujo están probados en un Windows real con 2.6.0-rc.5 (ver «Windows»). `update` probado en Linux real (Arch, pipx 1.15 con `uv`), salvo el reinicio del vigilante con systemd; en Windows, pendiente de probar (ver «Actualizar»).

## Instalación

**Requisitos:** Python 3.12 o superior y `pipx` (una herramienta que instala programas de Python en su propio entorno, sin mezclarlos con el resto del sistema).

**1. Instala pipx** (si no lo tienes), según tu distribución. Todo con `sudo`:

```bash
sudo pacman -S python-pipx    # Arch
sudo apt install pipx         # Debian, Ubuntu
sudo dnf install pipx         # Fedora
```

Después, y una sola vez:

```bash
pipx ensurepath
```

Cierra la terminal y abre una nueva para que el cambio surta efecto.

**2. Instala el cliente desde la última Release.** Entra en <https://github.com/mcondepoGH/checkpoint/releases/latest> y busca el fichero `checkpoint_client-X.Y.Z-py3-none-any.whl` (X.Y.Z es la versión). Hay dos formas:

```bash
# a) con la dirección del fichero (clic derecho > copiar dirección del enlace)
pipx install https://github.com/mcondepoGH/checkpoint/releases/download/<etiqueta>/checkpoint_client-X.Y.Z-py3-none-any.whl

# b) descargando el fichero y usándolo desde la carpeta donde esté
pipx install ./checkpoint_client-X.Y.Z-py3-none-any.whl
```

Para desarrollo, también puedes instalarlo desde el código fuente, desde esta carpeta: `pipx install .`

**3. Comprueba que funciona:**

```bash
checkpoint-client version
```

**Si tu Python es anterior a 3.12.** Si el Python por defecto de pipx es más antiguo, dile cuál usar (debe estar instalado):

```bash
pipx install --python python3.12 ./checkpoint_client-X.Y.Z-py3-none-any.whl
```

## Vincular este equipo

```bash
checkpoint-client link http://192.168.1.10:8088
```

Muestra un código de 6 dígitos. Acéptalo en el hub (Configuración > Biblioteca > Solicitudes de vinculación). La clave `ckd_` se guarda una sola vez (ver «Dónde se guarda la clave»); nunca se imprime. `checkpoint-client unlink` la borra de este equipo (la revocación real se hace en el hub, en Dispositivos).

Al terminar, en una terminal interactiva pregunta `¿Instalar el arranque automático? [S/n]` (Intro, `s` o `y` instalan). Sin terminal interactiva no pregunta ni instala: ejecuta `checkpoint-client install` después. `--no-install` vincula sin preguntar ni instalar.

### Comando de una línea desde el hub

El hub genera el comando completo con un token de un solo uso (caduca y deja de valer al usarlo):

```bash
checkpoint-client link http://192.168.1.10:8088 --token <token>
```

Canjea el token (sin código de 6 dígitos), vincula este equipo con el nombre que fija el hub y deja instalado el arranque automático (systemd --user en Linux, Tarea Programada en Windows), sin ejecutar `install` aparte. `--token` no admite `--name`. Con `--no-install` solo vincula. Si la instalación falla, la vinculación queda hecha y el comando termina con error: repite `checkpoint-client install`. Si el token no vale, genera otro en el hub.

## Windows

Esta guía te lleva paso a paso desde descargar el programa hasta sincronizar tus juegos. Está probada en un Windows real con la versión 2.6.0-rc.5.

Antes de empezar, tres palabras que aparecen mucho:

- **Hub**: el programa de Checkpoint que guarda tus partidas y corre en otro equipo (un servidor, un NAS, otro PC). Se abre en el navegador con una dirección como `http://192.168.1.10:8088`.
- **Vincular**: enlazar este equipo con el hub para que sepa que puede sincronizar. Se hace una sola vez, con un código de 6 dígitos que tú aceptas en la web del hub.
- **PowerShell**: la ventana negra o azul donde se escriben órdenes. Para abrirla, pulsa la tecla Windows, escribe `PowerShell` y pulsa Intro.

### 1. Instalar

1. Descarga `Checkpoint-Setup-<versión>.exe` desde la página de Releases del repositorio (por ejemplo, `Checkpoint-Setup-2.6.0.exe`) y ábrelo. No hace falta ser Administrador.
2. Windows puede mostrar «Windows protegió su PC». Es normal: el instalador no está firmado. Pulsa «Más información» y luego «Ejecutar de todos modos».
3. Cuando el asistente pregunte qué instalar, elige **«Solo cliente (sincroniza con un hub que ya tienes)»**. La otra opción, «Hub completo», instala el servidor y no es lo que buscas aquí.
4. Escribe la dirección de tu hub, por ejemplo `http://192.168.1.10:8088`, y pulsa «Siguiente». El instalador comprueba durante unos segundos que ahí hay un hub de Checkpoint.
   - Si lo encuentra, avanza solo.
   - Si no, verás «No se encontró un hub de Checkpoint en…» y la pregunta «¿Continuar de todos modos?», con «No» marcado. Pulsa «No» y revisa la dirección (IP y puerto, por defecto 8088) y que el hub esté encendido. Si sabes que el hub está apagado ahora y lo encenderás después, pulsa «Sí».
5. Deja marcada la casilla **«Vincular este equipo con el hub ahora»**. Al terminar de copiar los ficheros se abre una ventana con un código de 6 dígitos y el texto «Esperando aceptación en el hub…».
6. En la web del hub entra en Configuración > Biblioteca > Solicitudes de vinculación y acepta la solicitud (el código coincide con el de la ventana). Tienes 10 minutos. Cuando el hub la acepte, la ventana dirá «Vinculado a …» y el instalador termina. El cliente queda además listo para arrancar solo cuando inicies sesión en Windows.

Si desmarcas la casilla, o la vinculación falla o la cancelas, el cliente queda instalado pero sin vincular: sigue en la sección 2, «Vincular más tarde».

### 2. Vincular más tarde

Abre una ventana nueva de PowerShell (importante: las que ya estaban abiertas durante la instalación no reconocen el programa) y escribe:

```powershell
checkpoint-client link http://192.168.1.10:8088
```

Esto pide la vinculación y muestra el código. Acéptalo en la web del hub como en el paso 6. Después, para que el programa arranque solo al iniciar sesión:

```powershell
checkpoint-client install
```

Extras opcionales de `link`: `--name "Portátil de Ana"` pone un nombre a este equipo en el hub (por defecto usa el del equipo) y `--force` vincula de nuevo un equipo que ya estaba vinculado.

### 3. Comprobar que funciona

Abre una ventana nueva de PowerShell y escribe:

```powershell
checkpoint-client status
```

Muestra el hub, el nombre de este equipo, si hay conexión, si el vigilante está activo y la versión.

Si Windows dice que «checkpoint-client» no se reconoce, mira «Solución de problemas» más abajo: hay una forma de usarlo igualmente.

### 4. Uso del día a día

Cada orden se escribe en PowerShell. `<juego>` es el identificador del juego tal y como lo muestra `checkpoint-client games`.

```powershell
checkpoint-client games
```

Lista los juegos que el hub tiene para este equipo y su estado.

```powershell
checkpoint-client games --check
```

Igual, pero comparando con el hub para ver qué cambiaría. No modifica nada.

```powershell
checkpoint-client sync <juego>
```

Sincroniza un juego: sube o baja su partida según cuál sea más reciente. Para todos a la vez: `checkpoint-client sync --all`. Para probar sin cambiar nada, añade `--dry-run`.

```powershell
checkpoint-client sync <juego> --resolve hub
```

Si hay un conflicto (la partida cambió en dos sitios), el programa no toca nada y te lo dice. Con `--resolve hub` te quedas con la del hub; con `--resolve device`, con la de este equipo.

```powershell
checkpoint-client run <juego> -- "C:\Juegos\Mi Juego\juego.exe"
```

Baja la última partida, abre el juego y, cuando lo cierras, sube la tuya. Las rutas con espacios van entre comillas, como en el ejemplo.

Para abrirlo desde un lanzador que ejecute scripts antes y después del juego, usa `checkpoint-client sync <juego>` en el script previo y en el posterior del juego. La pestaña **Configuración > Lanzadores** del hub muestra estas órdenes ya completas para los equipos vinculados con el cliente. Si este equipo salía como «Plugin» en el hub (vinculado antes de esta versión), vuelve a vincularlo con `checkpoint-client link <URL> --force`.

```powershell
checkpoint-client watch
```

Se queda vigilando: cuando cierras un juego del hub, sube su partida solo. Si activaste el arranque al iniciar sesión, ya lo hace por ti y no necesitas escribir esto.

```powershell
checkpoint-client install
checkpoint-client uninstall
```

`install` hace que el vigilante arranque solo al iniciar sesión (sin ventana y sin pedir permisos de Administrador). Exige haber vinculado antes. `uninstall` lo desactiva, pero no deshace la vinculación.

Qué hace falta saber:

- La carpeta de partidas de cada juego (por ejemplo `C:\Users\Ana\Saved Games\Mi Juego`) y el nombre de su programa (`juego.exe`) se configuran en el hub, no aquí.
- Antes de reemplazar una carpeta con la partida que baja del hub, el programa guarda la anterior al lado, con el nombre `<carpeta>.checkpoint-backup`.

### 5. Dónde queda guardado

- **Tu clave de acceso** (la que prueba que este equipo está vinculado) se guarda en el Administrador de credenciales de Windows, que es el lugar seguro de Windows para contraseñas. Nunca se escribe en un fichero. Si ese servicio no funciona, el programa se niega a vincular en vez de guardarla sin protección.
- **La configuración** (a qué hub estás vinculado y poco más) está en la carpeta `%USERPROFILE%\.config\checkpoint-client`, es decir, `C:\Users\<tu usuario>\.config\checkpoint-client`.

### 6. Desinstalar

Ve a Configuración de Windows > Aplicaciones > Aplicaciones instaladas, busca Checkpoint y desinstala. El desinstalador:

- desvincula este equipo (borra la clave guardada aquí; para que el hub deje de aceptarlo del todo, bórralo también en la web del hub, en Dispositivos),
- deja de arrancar el programa al iniciar sesión,
- deja de ofrecer el comando `checkpoint-client`,
- y pregunta si quieres borrar también la configuración. Por defecto se conserva.

### 7. Actualizar

Ejecuta `checkpoint-client update` (ver [«Actualizar»](#actualizar-update)): descarga el instalador de la versión nueva, lo comprueba y lo lanza por ti, sin pasos manuales. También puedes descargar el instalador de la página de Releases y ejecutarlo otra vez con «Solo cliente»; en los dos casos se conservan tu vinculación y tus datos. `checkpoint-client check-update` solo te avisa de que hay una versión nueva; no instala nada. Pendiente de probar en un Windows real.

### Solución de problemas

- **Síntoma: PowerShell dice «checkpoint-client no se reconoce como nombre de un cmdlet…» (o cmd dice «no se reconoce como un comando interno o externo»).** Cierra esa ventana y abre una nueva de PowerShell: las abiertas antes de instalar no ven el programa. Si sigue igual, úsalo con su ruta completa:

  ```powershell
  & "$env:LOCALAPPDATA\Programs\Checkpoint\checkpoint-client.exe" status
  ```

  (en cmd: `"%LOCALAPPDATA%\Programs\Checkpoint\checkpoint-client.exe" status`).
- **Síntoma: el instalador dice «No se encontró un hub de Checkpoint en…».** La dirección no es la del hub o el hub está apagado. Pega la misma dirección en el navegador de este equipo: si no abre Checkpoint, corrige la IP o el puerto (por defecto 8088) y comprueba que el hub está encendido y que ningún cortafuegos lo bloquea.
- **Síntoma: «Ruta no permitida: el hub indica una carpeta que este equipo no acepta (…). No se toca nada.»** Por seguridad, el programa se niega a sincronizar carpetas delicadas y no toca nada. Cambia en el hub la carpeta del juego por otra normal (por ejemplo `C:\Users\Ana\Saved Games\Mi Juego` o `D:\Juegos\Mi Juego\saves`). Rechaza:
  - las carpetas del sistema: `C:\Windows`, `C:\Program Files`, `C:\Program Files (x86)`, `C:\ProgramData`, `C:\Users` y la Papelera;
  - una unidad entera (`C:\`) o tu carpeta de usuario a secas (`C:\Users\Ana`);
  - `AppData`, `AppData\Local`, `AppData\Roaming` y `AppData\LocalLow` a secas (las carpetas de dentro, como `AppData\Local\Mi Juego`, sí valen);
  - la carpeta de configuración del propio cliente;
  - rutas de red (`\\servidor\recurso`), rutas con `..` o sin letra de unidad;
  - nombres con caracteres que Windows no admite (`< > : " | ? *`), nombres reservados (`CON`, `NUL`...) o que acaban en punto o espacio;
  - accesos directos de carpeta (enlaces simbólicos o uniones).
- **Síntoma: «No se pudo guardar la clave en el Administrador de credenciales de Windows…».** Windows no dejó guardar la clave y el programa no la guarda en otro sitio. Cierra la sesión de Windows, vuelve a entrar e inténtalo de nuevo (`checkpoint-client link <URL>`).
- **Síntoma: «Este equipo ya está vinculado…».** Ya estaba vinculado. Si quieres vincularlo otra vez, añade `--force`.
- **Síntoma: en la web del hub, la ruta del juego da «ruta debe ser absoluta (empieza por /)» en un PC con Windows.** Versiones anteriores vinculaban el PC como si fuera Linux. Actualiza el cliente y el hub a 2.6.0 y vuelve a vincular con `checkpoint-client link <URL> --force`. Si ese PC ya tenía juegos con una ruta de Linux guardada, el hub no cambia su sistema: bórrales esa ruta (o quita el PC del juego) en la web y vincula de nuevo.

### Limitaciones conocidas

- En «Aplicaciones instaladas», el modo «Solo cliente» aparece sin icono. Es solo estético.
- Si usas la variable de entorno `CHECKPOINT_CLIENT_CONFIG_DIR` para cambiar dónde se guarda la configuración, el desinstalador no la tiene en cuenta: al preguntar si borrar la configuración, mira siempre la carpeta de `%USERPROFILE%\.config\checkpoint-client`.
- Si desmarcas «Vincular este equipo con el hub ahora», el instalador no deja el arranque al iniciar sesión: después de vincular, ejecuta `checkpoint-client install`.
- El instalador no está firmado (de ahí el aviso de Windows) y el modo «Solo cliente» solo existe con el asistente, no en instalación silenciosa.

### Detalles técnicos

Para quien necesite depurar o construir el instalador:

- La comprobación del hub pide `<URL>/api/session` y espera un JSON con `noLogin`; el instalador añade su carpeta (`%LOCALAPPDATA%\Programs\Checkpoint`) al PATH del usuario, no al del sistema.
- El arranque al iniciar sesión es la Tarea Programada `Checkpoint-Client`; se comprueba con `schtasks /Query /TN Checkpoint-Client`.
- Si no hay Release con el instalador, se construye en un Windows con Python 3.12, Node, Git for Windows (bash) e Inno Setup (`build.ps1` lo instala con choco si falta); queda en `packaging\windows\Output\Checkpoint-Setup-<versión>.exe`, con su `.sha256`:

  ```powershell
  powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
  ```

- Probado a mano en Windows real con 2.6.0-rc.5: modo «Solo cliente», comprobación de la URL, vinculación desde el instalador, `checkpoint-client` en una ventana nueva y desinstalación con limpieza del PATH. En CI, el job `client-windows` ejecuta las pruebas del cliente, lo congela con PyInstaller y pasa `packaging\windows\smoke-client.ps1` al `.exe` (`version` y `status` sin vincular); ese smoke no ejercita el Credential Manager.

## Uso

```bash
checkpoint-client games                     # juegos del hub para este equipo
checkpoint-client sync <juego>              # sincroniza un juego (o --all)
checkpoint-client sync <juego> --dry-run    # solo comprueba
checkpoint-client sync <juego> --resolve hub|device   # resuelve un conflicto
checkpoint-client run <juego> -- <comando>  # baja, lanza el juego y sube al cerrarlo
checkpoint-client watch                     # vigila los juegos y sube su guardado al cerrarse
checkpoint-client install                   # el vigilante arranca solo al iniciar sesión (systemd --user; Tarea Programada en Windows)
checkpoint-client uninstall                 # quita el arranque automático
checkpoint-client status                    # vinculación, conexión, vigilante y versión
checkpoint-client version                   # versión instalada
checkpoint-client check-update              # avisa si hay una versión nueva (no instala nada)
checkpoint-client update                    # instala la versión nueva (pregunta antes; --yes sin preguntar)
```

`<juego>` es el id que muestra `games`. Códigos de salida: 0 correcto, 1 error, 2 uso, 3 conflicto (no se toca nada).

### Lanzadores (Steam, Lutris, Heroic y otros)

El hub (**Configuración > Lanzadores**) da estas órdenes, sin API key, para los equipos vinculados con el cliente. `run` baja la partida antes de jugar y la sube al cerrar:

- **Steam** (Opciones de lanzamiento): `checkpoint-client run <juego> -- %command%`
- **Lutris** (*Command prefix*) y **Heroic** (*Wrapper command*): `checkpoint-client run <juego> --`
- **Otros** (script previo y posterior): `checkpoint-client sync <juego>`

Los dispositivos vinculados antes de que el hub guardara el tipo salen como «Plugin»; vuélvelos a vincular con `checkpoint-client link <URL> --force` para que muestren sus órdenes. La Steam Deck con plugin no necesita órdenes.

### Versión nueva (`version`, `check-update`)

`version` imprime la versión instalada (semver propio del cliente; no depende de la del hub). `check-update` consulta la última Release estable del repositorio en GitHub (API pública, sin token y sin enviar la clave de este equipo), busca en ella el wheel `checkpoint_client-X.Y.Z-*.whl` y, si su versión es mayor que la instalada, lo dice y da el comando para actualizar:

```text
Hay una versión nueva: 1.2.0 (instalada: 1.0.0).
UV_VENV_CLEAR=1 pipx install --force https://github.com/.../checkpoint_client-1.2.0-py3-none-any.whl
```

`check-update` solo avisa: no descarga ni instala nada, y no hace falta estar vinculado. Para instalar, usa `update` (siguiente sección). Reglas:

- **Release sin wheel** (por ejemplo una Release solo del hub): cuenta como «sin versión nueva» y dice «El cliente está al día». Una pre-release no cuenta (solo canal estable).
- **Caché:** la última respuesta correcta se guarda hasta 6 horas en `~/.config/checkpoint-client/update_cache.json`, así que una Release recién publicada puede tardar hasta 6 h en avisarse (para forzarlo, borra ese fichero). Un fallo no se guarda.
- **Fallos:** sin red, tiempo agotado (5 s), límite de consultas de GitHub o respuesta no válida dan «No se pudo comprobar la versión nueva: {motivo}.» y salida 1.
- Otros que consultan GitHub: `status` (usa esta misma caché de 6 h y, si falla, no dice nada), el vigilante (una vez al arrancar y luego cada 24 h; solo escribe en su registro) y `update` (siempre consulta de nuevo, sin caché). `sync`, `run`, `games` y `link` no lo hacen.
- Para probar sin red real, la variable `CHECKPOINT_CLIENT_RELEASES_URL` sustituye la URL de la API de Releases.

### Actualizar (`update`)

Pendiente de probar en Windows y Linux reales: hoy solo lo cubren pruebas automáticas (con un GitHub, un pipx y un instalador simulados) y el smoke del instalador en CI.

**Cómo saber que hay una versión nueva.** Tres sitios, todos solo avisan:

- `checkpoint-client status` añade al final «Hay una versión nueva: 1.2.0 (instalada: 1.0.0). Actualiza con: checkpoint-client update.» (si no hay red o no hay versión nueva, no dice nada y no cambia el resultado de `status`).
- El vigilante lo apunta una vez por versión en su registro (en Linux, `journalctl --user -u checkpoint-client`). No actualiza nada por su cuenta.
- `checkpoint-client check-update`, a petición.

**Actualizar.**

```bash
checkpoint-client update          # dice qué versión hay, pregunta «¿Actualizar? [s/N]» y actualiza
checkpoint-client update --yes    # sin preguntar (para scripts)
```

Con cualquier respuesta distinta de «s» o «sí» (o sin teclado) no se cambia nada. Si ya estás al día, lo dice y termina. Tu configuración y tu vinculación no cambian: no hace falta volver a hacer `link`.

- **Linux.** Solo si instalaste el cliente con `pipx`. Descarga el wheel de la Release, comprueba su SHA-256 contra el fichero `.sha256` de la misma Release, lo instala con `pipx install --force` (con `UV_VENV_CLEAR=1`, ver «Actualizar a mano») y, si el arranque automático (`checkpoint-client install`) está configurado, reinicia el vigilante para que use la versión nueva. Si el cliente no está instalado con pipx, no cambia nada y te da la orden para hacerlo a mano.
- **Windows.** Solo para el cliente instalado con el instalador («Solo cliente»). Descarga el instalador de la misma Release, comprueba su SHA-256 y lo lanza en segundo plano en modo silencioso (`/MODE=client`) antes de terminar. A los pocos segundos el instalador cierra el cliente, copia los ficheros nuevos y, si existe la tarea `Checkpoint-Client`, vuelve a lanzar el vigilante. Verás «Se ha lanzado el instalador…»; no hay barra de progreso. Al terminar, `checkpoint-client version` da la versión nueva.

**Errores típicos.**

- **«La versión nueva no trae su fichero .sha256…».** La Release no publicó la suma de comprobación y sin ella no se instala nada. Espera a que se publique, o actualiza a mano (Linux: la orden de `check-update`; Windows: el instalador de la página de Releases).
- **«La descarga no coincide con su SHA-256. No se ha instalado nada.»** La descarga llegó dañada o alterada. Vuelve a intentarlo; si se repite, no instales ese fichero y avisa al responsable del hub.
- **Sin red** («No se pudo comprobar la versión nueva…» o «No se pudo descargar la versión nueva…»). Comprueba la conexión y repite. No se ha cambiado nada.
- **«pipx no pudo instalar…».** Repite o usa la orden manual que indica el mensaje.

**Actualizar a mano (Linux).** Es lo que hace `update` por dentro. Con la dirección del wheel de la Release:

```bash
UV_VENV_CLEAR=1 pipx install --force <url del wheel>
```

La variable `UV_VENV_CLEAR=1` hace falta porque algunos pipx recientes usan `uv` para crear el entorno, y `uv` se niega a reemplazar un entorno que ya existe; sin ella, pipx falla con «Failed to create virtual environment». Los pipx que no usan `uv` la ignoran.

**Si tienes el cliente 0.2.0 y tu pipx usa `uv`:** `checkpoint-client update` falla con «pipx no pudo instalar la versión nueva: error: Failed to create virtual environment». Es un fallo de esa versión. Actualiza una vez a mano con la orden de arriba; a partir de ahí `update` funciona.

- **«…no se pudo reiniciar el vigilante».** El cliente ya está actualizado; reinicia el vigilante con `systemctl --user restart checkpoint-client.service`.
- **«…no está instalado con pipx» / «…con el instalador de Windows».** Ese cliente no se puede actualizar desde aquí (por ejemplo, una instalación de desarrollo): actualízalo a mano con la orden que muestra.

### Protocolo con el hub

El cliente declara su protocolo (`PROTOCOL = 1` en `checkpoint_client/__init__.py`, un entero) y el hub anuncia el suyo y el mínimo que acepta (`protocol` y `min_plugin_protocol` en `GET /api/hook/ping`; el hub no cambia). `status` muestra `protocolo:` (el del cliente) y comprueba la compatibilidad:

- **Cliente demasiado antiguo** (su protocolo es menor que el mínimo del hub): «Este cliente es demasiado antiguo para el hub (exige el protocolo {min} y este es el {n}). Actualízalo; mientras tanto no se sincroniza.» (stderr, salida 1). `sync`, `games`, `run` y `watch` se niegan antes de tocar nada ni lanzar el juego.
- **Hub antiguo** (no anuncia protocolo): «El hub es de una versión antigua (no anuncia su protocolo): puede que algo no funcione. Actualiza el hub.» Solo avisa, no bloquea.
- La comprobación es un `ping` al empezar cada comando; un `watch` ya en marcha no la repite.

### Vigilante (`watch`)

Detecta con `psutil` cuándo se abre y se cierra cada juego, por el nombre de proceso (`process`) que el hub da para este equipo (se configura en el hub). Al cerrar espera unos segundos, sube el guardado y avisa al hub. No baja nada antes de abrir: si el juego ya estaba abierto al arrancar el vigilante, tampoco; sube al cerrarlo. Si el hub no responde al cerrar, el cierre queda en una cola en disco (`~/.config/checkpoint-client/watch.json`) y se reintenta cada minuto, también tras reiniciar. Un juego sin `process` se avisa y se omite, salvo un juego de Steam con appid, que se reconoce por `RunningAppID` (`run` sigue funcionando). Con el juego abierto, `sync` a mano lo rechaza.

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

## Desinstalar (Linux)

En este orden:

1. **Quita el arranque automático** del vigilante (la unidad de systemd):

   ```bash
   checkpoint-client uninstall
   ```

   Detiene el vigilante, lo desactiva y borra la unidad. No toca la vinculación ni tus datos. Si nunca activaste el arranque automático, no hace nada.

2. **Opcional: desvincula este equipo.** Hazlo antes de borrar nada:

   ```bash
   checkpoint-client unlink
   ```

   Borra la clave `ckd_` de este equipo (del llavero y de `settings.json`) y el identificador del dispositivo. Se queda en `settings.json` la dirección del hub. Solo funciona si el equipo está vinculado. No avisa al hub: la clave sigue valiendo hasta que la revoques allí, en Dispositivos.

3. **Desinstala el cliente:**

   ```bash
   pipx uninstall checkpoint-client
   ```

4. **Opcional: borra la configuración.**

   ```bash
   rm -rf ~/.config/checkpoint-client
   ```

   Se va la configuración, la cola de cierres pendientes y los ficheros de bloqueo. Si la clave estaba en el llavero del sistema, borrar la carpeta no la quita del llavero: por eso conviene ejecutar `unlink` antes (paso 2). Tus partidas guardadas y sus copias `.checkpoint-backup` no se borran.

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
