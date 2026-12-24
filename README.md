<p align="center">
  <img src="docs/logo.svg" alt="Checkpoint" width="360">
</p>

# Checkpoint

![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green)

Checkpoint sincroniza las partidas guardadas de un juego entre dos dispositivos, por SSH, desde una interfaz web. Con un solo dispositivo guarda versiones en el hub («solo checkpoint»). Corre en Docker o directamente en un equipo (modo nativo) y no instala nada en los dispositivos.

- Elige la copia más reciente y propaga el lado que cambió; ante un conflicto pregunta, nunca decide a ciegas.
- Versiones de cada guardado, con restauración desde la web, y copia perdedora guardada antes de sobrescribir.
- Sincronización manual, automática cada X horas o al abrir y cerrar el juego desde el lanzador.
- Modo simulación (dry-run), registro de ejecuciones y log en vivo.
- Interfaz en español e inglés, instalable como PWA, configuración editable desde la web o a mano.
- Plugin de Steam Deck (Decky Loader): se vincula con un código y sincroniza sin SSH.

## Índice

- [Cómo funciona](#cómo-funciona)
- [Instalación con Docker](#instalación-con-docker)
- [Instalación sin Docker](#instalación-sin-docker)
- [Instalador para Windows](#instalador-para-windows)
- [Primeros pasos](#primeros-pasos)
- [Lanzadores](#lanzadores)
- [Notificaciones](#notificaciones)
- [Plugin de Steam Deck](#plugin-de-steam-deck)
- [Cliente de Linux y Windows](#cliente-de-linux-y-windows)
- [Seguridad](#seguridad)
- [Más documentación](#más-documentación)

## Cómo funciona

```
 Dispositivo A  <--- SSH --->  Checkpoint           <--- SSH --->  Dispositivo B
 (ruta del save)               copias + versiones                  (ruta del save)
```

- **Dispositivos**: equipos con servidor SSH (Windows o Linux), el propio equipo donde corre Checkpoint («Este equipo», solo sin Docker) o dispositivos `http` que se conectan ellos (el plugin de la Deck). Checkpoint entra por SSH con una clave que genera él mismo.
- **Juegos**: cada juego enlaza uno o dos dispositivos y la carpeta de guardado en cada uno. Nombres libres (hasta 64 caracteres, sin `/` ni `\`); lo que identifica a cada uno es un ID interno que no cambia.
- **Sincronizar**: descarga los guardados, compara con el estado tras la última sincronización y propaga el lado que cambió. Si solo hay un dispositivo conectado, lo compara con la copia del hub.
- **Versiones**: se conservan las últimas N de cada juego (`max_versions`, 20 por defecto, 0 = sin límite; `keep_versions` lo sustituye por juego) y se restauran desde la pestaña Versiones.

- **Copias en la nube** (opcional, apagada por defecto): guarda además cada versión y la partida actual en un servicio compatible con S3 (Backblaze B2, Cloudflare R2, MinIO…), y permite recuperarlas en este hub o en uno nuevo. Ver [la guía](docs/guide.md#copias-en-la-nube).

Solo la opción «gana el más reciente» de los conflictos usa fechas de modificación: mantén la hora sincronizada (NTP) en el servidor y los dispositivos.

## Instalación con Docker

Requisitos: Docker y Docker Compose.

```bash
git clone https://github.com/mcondepoGH/checkpoint.git && cd checkpoint
cp .env.example .env          # edita CHECKPOINT_USER y CHECKPOINT_PASSWORD
docker compose up -d          # descarga ghcr.io/mcondepogh/checkpoint:latest
```

Abre `http://IP-DEL-SERVIDOR:8088`. Si la contraseña lleva `$`, ponla entre comillas simples.

- **Etiquetas de imagen**: `latest` = última estable, `:beta` = preliminares, `:X.Y.Z` = versión fija. Se cambia en `image:` de `docker-compose.yml`.
- **Actualizar**: `docker compose pull && docker compose up -d`.
- **Carpetas**: `config/`, `keys/` y `data/` junto al compose (bind mounts); no vienen en el repositorio y se crean solas.
- **Variables opcionales** (en `environment:` del compose): `CHECKPOINT_LANG` (`es`/`en`), `CHECKPOINT_SESSION_HOURS`, `CHECKPOINT_LOG_LEVEL`, `TZ`, `CHECKPOINT_COOKIE_SECURE` y `CHECKPOINT_TRUST_PROXY` (tras un proxy con HTTPS), y los topes de subida y papelera. Tabla completa en [`docs/configuration.md`](docs/configuration.md).

## Instalación sin Docker

Modo «nativo»: es la única forma de usar el dispositivo **Este equipo**. En Linux hay dos caminos: el paquete (tarball) de la Release, recomendado, o instalar desde el repositorio con Node.

### Linux: instalación por tarball (recomendada)

Cada Release adjunta `checkpoint-<versión>-linux.tar.gz` y su `checkpoint-<versión>-linux.tar.gz.sha256`: la web ya compilada y el plugin de Steam Deck incluidos, sin Node. `install.sh` lo instala **por usuario, sin root**, como servicio de usuario de systemd.

Requisitos: Python 3.12 o superior con `python3-venv` (en Debian/Ubuntu: `sudo apt install python3-venv`), systemd con sesión de usuario y, para dispositivos remotos, `rsync` y el cliente OpenSSH (`ssh`).

```bash
# Descarga el .tar.gz y el .sha256 de la Release en la misma carpeta y verifica
sha256sum -c checkpoint-<versión>-linux.tar.gz.sha256
tar xzf checkpoint-<versión>-linux.tar.gz && cd checkpoint-<versión>
./install.sh                    # pregunta usuario y contraseña (Intro vacío: genera una y la muestra una vez)
```

Abre `http://127.0.0.1:8088`. Opciones de `install.sh` (`./install.sh --help`):

| Opción | Efecto |
|---|---|
| `--no-login` | Sin usuario ni contraseña: el hub solo acepta `127.0.0.1` |
| `--user USUARIO --password-file FICHERO` | Sin terminal: la contraseña es la primera línea del fichero (nunca va en la línea de comandos) |
| `--host HOST` / `--port PUERTO` | Dirección y puerto de escucha (por defecto `127.0.0.1:8088`; otro host exige credenciales) |
| `--no-start` | Instala los ficheros y la unidad, pero no la habilita ni la arranca |
| `--dry-run` | Muestra lo que haría sin cambiar nada |
| `--enable-linger` | Ejecuta `loginctl enable-linger` para que arranque sin iniciar sesión |

Dónde queda cada cosa:

| Qué | Dónde |
|---|---|
| Código (una carpeta por versión, con su venv) | `~/.local/share/checkpoint-app/<versión>/`; el enlace `~/.local/share/checkpoint-app/current` apunta a la activa |
| Datos (`config/`, `data/`, `keys/`) | `~/.local/share/checkpoint` |
| Entorno (usuario, contraseña, host, puerto), 0600 | `~/.config/checkpoint/checkpoint.env` |
| Unidad de systemd de usuario | `~/.config/systemd/user/checkpoint.service` |

Se respetan `XDG_DATA_HOME` y `XDG_CONFIG_HOME`. Estado y logs: `systemctl --user status checkpoint` y `journalctl --user -u checkpoint`. Por defecto systemd detiene los servicios de usuario al cerrar la última sesión; para que Checkpoint arranque con el equipo y siga sin sesión abierta usa `./install.sh --enable-linger` o `loginctl enable-linger "$USER"`.

**Actualizar.** Con una versión nueva y su tarball en la Release, el botón «Actualizar ahora» del hub (un clic) descarga el paquete, comprueba su SHA-256 y ejecuta `install.sh --upgrade` desacoplado del hub, que reinicia la unidad. A mano: descarga y verifica el tarball nuevo, extráelo y ejecuta `./install.sh --upgrade` (conserva datos y credenciales; no pregunta nada). Se conservan la versión activa y la anterior; el registro de la actualización con un clic queda en `~/.local/share/checkpoint/update/upgrade-<versión>.log`. Si el reinicio falla, `install.sh` vuelve solo a la versión anterior.

**Volver atrás a mano.** Repunta `current` a la versión anterior y reinicia:

```bash
cd ~/.local/share/checkpoint-app && ls                       # versiones conservadas
ln -sfn <versión-anterior> current.tmp && mv -T current.tmp current
systemctl --user restart checkpoint
```

**Desinstalar.** `./install.sh --uninstall` (desde cualquier tarball) para el servicio y quita unidad y código, pero **conserva datos y credenciales**. `./install.sh --uninstall --purge` borra además `~/.local/share/checkpoint` y `~/.config/checkpoint` (config, claves SSH, datos y credenciales) y exige un terminal y escribir `BORRAR`.

Guía para probarlo paso a paso: [`docs/testing-linux.md`](docs/testing-linux.md). Variables de `install.sh`: [`docs/configuration.md`](docs/configuration.md#instalación-nativa-en-linux-installsh).

### Instalación manual desde el repositorio (con Node)

Alternativa para desarrollar o si no hay tarball: requisitos Python 3.12, Node.js (solo para compilar la web) y, para dispositivos remotos, `rsync` y el cliente OpenSSH (`ssh`, `ssh-keygen`, `ssh-keyscan`) en el `PATH`.

```bash
git clone https://github.com/mcondepoGH/checkpoint.git && cd checkpoint
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)            # genera frontend/dist, que se sirve solo
export CHECKPOINT_USER=usuario CHECKPOINT_PASSWORD='cámbiala'
cd backend && python -m app.cli serve               # http://127.0.0.1:8088
```

`serve` escucha solo en `127.0.0.1`; usa `--host 0.0.0.0` (o `CHECKPOINT_HOST`) y `--port` (o `CHECKPOINT_PORT`) para cambiarlo. La CLI también ofrece `list`, `versions` y `sync` (acepta id o nombre del juego; en Docker, `docker exec checkpoint checkpoint list`).

`config/`, `data/` y `keys/` se crean en la carpeta base del sistema (se cambia con `CHECKPOINT_HOME_DIR`):

| Sistema | Carpeta base |
|---|---|
| Linux | `$XDG_DATA_HOME/checkpoint` o `~/.local/share/checkpoint` |
| macOS | `~/Library/Application Support/checkpoint` |
| Windows | `%APPDATA%\checkpoint` |

Docker o nativo se decide por `CHECKPOINT_RUNTIME` (la imagen lo fija a `docker`) o, si no está, por la existencia de `/.dockerenv` o `/run/.containerenv`.

<details>
<summary>Arranque al iniciar sesión en Linux con la instalación manual (unidad de usuario de systemd)</summary>

Solo para esta vía manual (con el tarball, `install.sh` ya crea la unidad y el entorno en `~/.config/checkpoint/checkpoint.env`). `~/.config/systemd/user/checkpoint.service` (ajusta las rutas):

```ini
[Unit]
Description=Checkpoint

[Service]
WorkingDirectory=/home/usuario/Checkpoint/backend
EnvironmentFile=/home/usuario/.config/checkpoint/checkpoint.env   # CHECKPOINT_USER=... y CHECKPOINT_PASSWORD=...
ExecStart=/home/usuario/Checkpoint/.venv/bin/python -m app.cli serve
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
mkdir -p ~/.config/checkpoint && chmod 600 ~/.config/checkpoint/checkpoint.env && systemctl --user enable --now checkpoint
```

</details>

### «Este equipo»

Un dispositivo puede marcarse como **Este equipo**: el mismo equipo donde corre Checkpoint. No usa SSH y el motor lee y escribe directamente en sus carpetas, con las mismas garantías que en remoto (copia a temporal, huellas, escritura atómica, fecha de modificación conservada, detección del proceso abierto, conflictos y versiones). Solo puede haber uno. En vez de «Probar conexión» hay **Comprobar carpeta**. Los enlaces simbólicos de la carpeta de saves no se siguen ni se sincronizan.

En Docker la casilla no aparece y un `config.yaml` con `local: true` se rechaza (allí «este equipo» sería el contenedor).

### Plataformas probadas

- **Linux (desde el repositorio)**: probado (suite automática, incluido el motor con «Este equipo» sobre el sistema de ficheros real, y un arranque real con `serve`).
- **Linux (tarball + systemd de usuario)**: probado a mano (instalación con `install.sh`, servicio de usuario de systemd y actualización con un clic). En CI se construye el tarball y un smoke test instala con `install.sh` (sin systemd) y arranca el hub ([guía de prueba](docs/testing-linux.md)).
- **Windows nativo**: el motor de sincronización (bloqueos, transporte «Este equipo», detección de procesos, huellas y conflictos) está verificado en CI en un runner de Windows (`windows-latest`, Python de `.python-version`). El instalador `.exe` se construye y pasa un smoke test (instalación silenciosa y consulta al puerto 8088) en CI; la instalación con el asistente, el icono de bandeja, el icono propio y la actualización con un clic están probados a mano en un Windows real; la Tarea Programada de «Arrancar al iniciar sesión» sigue sin verificar a mano. En Windows como anfitrión no hay `rsync` de serie, así que los dispositivos remotos no están soportados; «Este equipo» sí está pensado para funcionar.
- **macOS**: experimental, no verificado; el código lo contempla pero solo se probó con simulaciones.
- El acceso SSH a dispositivos remotos no se prueba contra un servidor SSH real (las pruebas lo simulan).

## Instalador para Windows

Cada Release adjunta `Checkpoint-Setup-<versión>.exe`: instala el hub en modo nativo, sin Docker y sin pasos manuales (web ya compilada y zip del plugin de Steam Deck incluidos). Se instala por usuario, sin Administrador, en `%LOCALAPPDATA%\Programs\Checkpoint`; los datos van a `%APPDATA%\checkpoint`. Está en español e inglés según el idioma de Windows.

1. **SmartScreen**: el instalador **no está firmado**. Windows puede mostrar «Windows protegió su PC»: pulsa «Más información» y luego «Ejecutar de todos modos».
2. **Acceso**: el asistente pide usuario y contraseña (con botón para generar una; el hub usa solo los primeros 72 bytes), o permite **arrancar sin usuario ni contraseña**: entonces el hub solo se abre desde el propio equipo (`127.0.0.1`), la web muestra un aviso fijo y no hay «Salir». Con credenciales o sin ellas, el hub escucha en `127.0.0.1`.
3. **Credenciales en claro**: el instalador las guarda en `%APPDATA%\checkpoint\.env` (`CHECKPOINT_USER` y `CHECKPOINT_PASSWORD`, sin cifrar; el hub las lee al arrancar). Para cambiar de modo, edita ese fichero (borra las dos líneas para ir sin login) o vuelve a ejecutar el instalador. Sin credenciales y con otro host (`CHECKPOINT_HOST`), el hub se niega a arrancar y lo dice en un cuadro de mensaje y en el log.
4. **Uso**: al terminar, abre `http://127.0.0.1:8088`. En la bandeja del sistema hay un icono con «Abrir Checkpoint» y «Detener Checkpoint» (también en el menú Inicio); `CHECKPOINT_NO_TRAY=1` lo desactiva. El log está en `%APPDATA%\checkpoint\logs\checkpoint.log`.
5. **Arranque al iniciar sesión**: en Configuración > General, «Arrancar al iniciar sesión» crea (o quita) una Tarea Programada de Windows con tu usuario. Viene desactivada.
6. **Actualizar**: con el instalador, el botón «Actualizar ahora» (Configuración > General o el diálogo de la versión nueva) descarga el instalador de la Release, comprueba su SHA-256 contra el `.sha256` publicado y lo ejecuta; no lo hace si hay una sincronización en curso. Tus datos y el `.env` se conservan.
7. **Desinstalar**: desde «Aplicaciones instaladas»; pregunta si borrar también `%APPDATA%\checkpoint` (por defecto se conserva).

El mismo instalador tiene un modo **Solo cliente** para equipos que solo sincronizan con un hub que corre en otro sitio: instala únicamente `checkpoint-client.exe`, pide la URL del hub, puede vincular el equipo al terminar y registra su arranque al iniciar sesión (guía de uso, desinstalación y limitaciones conocidas, probado en un Windows real con 2.6.0-rc.5: [`checkpoint-client/README.md`](checkpoint-client/README.md#windows)). El instalador no está firmado (mismo aviso de SmartScreen) y se construye con `powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1`.

Instalación silenciosa («Hub completo» por defecto): `Checkpoint-Setup-<versión>.exe /VERYSILENT /NOLOGIN=1` (o `/CPUSER=<usuario> /CPPASSWORD=<contraseña>`; sin ninguno conserva el `.env` existente). Para «Solo cliente» añade `/MODE=client` (`Checkpoint-Setup-<versión>.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /MODE=client`): sin ventanas, copia los ficheros y añade la carpeta al PATH del usuario; no vincula, no registra el arranque, no toca la configuración ni la vinculación existentes y no arranca el hub; para y relanza el vigilante `Checkpoint-Client` si existe, así que sirve para actualizar un cliente ya instalado. Limitaciones: los dispositivos remotos por SSH siguen sin soportarse en Windows (falta `rsync`); «Este equipo» y los dispositivos `http` sí.

## Primeros pasos

La pantalla **Configuración** tiene tres subpestañas: **General** (sincronización automática y comprobación de actualizaciones), **Biblioteca** (clave SSH, versiones guardadas, dispositivos y juegos) y **Lanzadores**. La primera vez, sin dispositivos, abre en Biblioteca.

1. En **Configuración > Biblioteca**, copia la **clave pública SSH** (solo hace falta con dispositivos remotos).
2. Añádela a `authorized_keys` de cada dispositivo. El botón **?** junto a la clave muestra los comandos para Linux y Windows, incluida la activación del servidor SSH.
3. Añade los **dispositivos** (nombre, host, puerto, usuario, sistema) y pulsa **Probar conexión**; la primera vez se guarda la huella del host.
4. Añade los **juegos**: uno o dos dispositivos y la carpeta de guardado en cada uno (ruta absoluta, p. ej. `/home/usuario/.local/share/Juego/Saves` o `C:\Users\Usuario\AppData\Local\Juego\Saves`).
5. Ve a **Sincronizar**: prueba primero con **Simulación (dry-run)** y después sin ella.

`config.yaml` se edita desde la web (valida, muestra diff y guarda copias) o a mano; ejemplo comentado en [`config.example.yaml`](config.example.yaml) y detalles en [`docs/configuration.md`](docs/configuration.md).

## Lanzadores

### Equipos con checkpoint-client

Para un equipo vinculado con [`checkpoint-client`](checkpoint-client/README.md), **Configuración > Lanzadores** da órdenes del cliente, sin API key ni URL del hub. `run` baja la partida antes de jugar y la sube al cerrar el juego:

- **Steam** (Opciones de lanzamiento): `checkpoint-client run <juego> -- %command%`
- **Lutris** (Configurar > Opciones del sistema > *Command prefix*): `checkpoint-client run <juego> --`
- **Heroic** (ajustes del juego > Avanzado > *Wrapper command*): `checkpoint-client run <juego> --`
- **Otros** (cualquier lanzador que ejecute algo antes y después del juego): `checkpoint-client sync <juego>` en el script previo y en el posterior.

La tarjeta de cada dispositivo (**Configuración > Biblioteca**) y el selector de la fila de cada juego muestran su tipo: **Cliente**, **Steam Deck: plugin**, **Plugin**, **SSH** o **Local**. Un dispositivo vinculado antes de esta versión sale como «Plugin»: para que el hub sepa que usa el cliente, vuélvelo a vincular con `checkpoint-client link <URL> --force`. La Steam Deck con plugin no necesita órdenes: el plugin sincroniza solo. Los equipos con SSH y «Este equipo» siguen con las órdenes de API de abajo.

### Órdenes con la API (SSH, «Este equipo» y equipos sin tipo)

Los lanzadores avisan al hub justo antes de arrancar el juego (`POST /api/hook/{juego}/opened`): el hub sincroniza antes de que arranque y, al cerrarse el proceso del juego, hace el checkpoint solo ([cierre automático](docs/guide.md#cierre-automático)). En **Configuración > Lanzadores** eliges el juego y el dispositivo y obtienes el comando ya completo (tu API key, el id del juego y el dispositivo), listo para copiar. Son estos (la API key de usuario se genera en el menú del perfil):

El cliente debe esperar (hasta 60 s) y arrancar el juego **aunque falle el aviso** (hub caído, conflicto...), por eso se encadena con `;` y no con `&&`. Pon la URL entre comillas.

- **Steam / Steam Deck** (Opciones de lanzamiento del juego):

  ```
  curl -fsS -m 60 --retry 3 -X POST -H "Authorization: Bearer <API_KEY>" "http://<HUB>:8088/api/hook/<JUEGO>/opened?device=<DISPOSITIVO>"; %command%
  ```

  En Windows, Steam necesita el cliente de Checkpoint.

- **Lutris** y **Heroic** ejecutan un fichero, no una línea de shell (Lutris parte el comando con `shlex.split` y Heroic hace `spawn` de la ruta, sin shell ni argumentos), así que un `curl` suelto no funciona como script previo. La interfaz muestra un script por juego:

  ```
  #!/bin/sh
  /usr/bin/curl -fsS -m 60 --retry 3 -X POST -H "Authorization: Bearer <API_KEY>" "http://<HUB>:8088/api/hook/<JUEGO>/opened?device=<DISPOSITIVO>" || true
  ```

  1. Guárdalo como `~/checkpoint-hook-<juego>.sh` y ejecuta `chmod 700` sobre él (contiene tu clave de API).
  2. Pega la ruta (no el comando) en el campo del lanzador.

- **Lutris** (Configurar > Opciones del sistema > *Pre-launch script*, con «Wait for pre-launch completion» activado para que Lutris espere al aviso): pega la ruta del script.

- **Heroic** (ajustes del juego > Avanzado > script antes de lanzar): pega la ruta del script. En Flatpak, guárdalo bajo `~/.var/app/com.heroicgameslauncher.hgl/` y comprueba que el sandbox tiene `curl`.

- **Otros, en Windows** (script previo, PowerShell 5.1):

  ```
  Invoke-WebRequest -Method Post -Uri "http://<HUB>:8088/api/hook/<JUEGO>/opened?device=<DISPOSITIVO>" -Headers @{Authorization='Bearer <API_KEY>'} -TimeoutSec 60 -UseBasicParsing
  ```

  Alternativa con `curl.exe` (incluido en Windows 10/11): el mismo `curl` de las líneas anteriores con `curl.exe` (sin el script).

- **Otros, en Linux** (script previo): el mismo `curl` que en Steam, sin `; %command%`.

El `process` de cada juego (para el cierre automático) debe coincidir con el proceso real; en Proton/Wine, el `.exe` bajo Wine. Con `pgrep -f` basta un fragmento del nombre. Las claves, los hooks y el resto de la API están en [`docs/api.md`](docs/api.md).

## Notificaciones

Checkpoint puede avisarte en el móvil o el ordenador cuando una sincronización falla o se recupera, sin que tengas que mirar la web. Usa notificaciones Web Push: no necesitas ninguna app ni servicio extra, solo el navegador.

- **Dónde se configura**: **Configuración > Notificaciones** («Avisos» en el móvil). En cada dispositivo pulsa «Activar en este dispositivo» y acepta el permiso del navegador. Puedes activar varios dispositivos; la lista permite quitar cualquiera.
- **Eventos**: error, conflicto, cancelada, parcial y recuperación; marca los que quieras recibir.
- **Cuándo avisa**: solo cuando un juego cambia de estado (de correcto a fallo o de un fallo a otro distinto) y cuando se recupera, no en cada intento fallido. Una sincronización `skipped` no cambia el estado del juego y no avisa. Si varios juegos cambian a la vez, llega un único aviso.
- **Prueba**: «Enviar prueba» manda una notificación a todos los dispositivos y muestra a cuántos llegó; el último resultado se ve en la misma tarjeta.
- **Requisitos**:
  - Abrir Checkpoint por **https con un certificado válido** (los navegadores no permiten notificaciones en `http`; `localhost` es la excepción).
  - En **iPhone/iPad** (iOS 16.4 o posterior): añade Checkpoint a la pantalla de inicio (Compartir > Añadir a pantalla de inicio) y ábrelo desde ahí; Safari no permite notificaciones desde una pestaña normal.
  - **Acceso a internet** desde el hub y desde el dispositivo: los mensajes pasan por el servicio push del navegador (Google, Apple o Mozilla). Van cifrados de extremo a extremo; esos servicios no pueden leerlos.
- **Ficheros** (en `DATA_DIR`, permisos `0600`): `notifications.json` (ajustes, estado por juego y dispositivos suscritos; las direcciones de suscripción son secretos y la web nunca las muestra) y `vapid_private.pem` (clave del hub, se crea sola la primera vez). Si borras `vapid_private.pem`, todas las suscripciones dejan de valer y hay que volver a activar cada dispositivo.
- **Fallos de envío**: nunca afectan a la sincronización. Un dispositivo cuya suscripción ya no existe se quita solo de la lista.

Ejemplo de https con [Caddy](https://caddyserver.com) delante de Checkpoint (certificado de Let's Encrypt automático; necesita un dominio público que apunte al equipo):

```
checkpoint.example.com {
    reverse_proxy 127.0.0.1:8088
}
```

Define también `CHECKPOINT_COOKIE_SECURE=true` y `CHECKPOINT_TRUST_PROXY` (ver [`docs/configuration.md`](docs/configuration.md)). Con `tls internal` (certificado propio de Caddy) el móvil solo aceptará las notificaciones si tiene instalada la CA de Caddy como de confianza.

## Plugin de Steam Deck

[`checkpoint-deck/`](checkpoint-deck/README.md) es un plugin de [Decky Loader](https://decky.xyz) independiente del hub: la Deck se vincula con un código de 6 dígitos que se acepta en la web (**Configuración > Biblioteca**), asocia sus juegos de Steam, sincroniza al abrir y cerrar cada juego y resuelve conflictos, todo por HTTP con una key propia (dispositivo `http`, sin SSH).

- **Descarga e instalación**: el hub sirve el zip sin sesión ni key en `GET /api/deck/plugin` y la web lo ofrece en **Configuración > Lanzadores** (abajo del todo). En la Deck: Ajustes de Decky > Desarrollador > «Instalar plugin desde URL» y pega `<hub>/api/deck/plugin` (o «desde ZIP»). Para actualizar se reinstala desde la misma URL.
- **Dónde está el zip**: en Docker, `/app/deck/Checkpoint.zip` (lo construye la etapa `deck` del Dockerfile). En modo nativo hay que generarlo con `pnpm run zip` en `checkpoint-deck/`; sin zip, la descarga responde `404`.
- **Manifiesto del plugin en la imagen Docker**: el zip lleva `data/save_manifest.json` (rutas de guardado de Steam y Lutris, ~2 MB, no se commitea) para «Sugerir carpeta». El build lo genera solo en la etapa `savemanifest`: baja `manifest.yaml` de [ludusavi-manifest](https://github.com/mtkennerly/ludusavi-manifest) en un commit fijo (`ARG LUDUSAVI_MANIFEST_COMMIT` del `Dockerfile`) y ejecuta `checkpoint-deck/scripts/gen_save_manifest.py`. Hace falta red en el build; si algo falla, el build falla. Para actualizarlo cambia ese `ARG` (o `--build-arg LUDUSAVI_MANIFEST_COMMIT=<hash completo>`); `--build-arg SKIP_SAVE_MANIFEST=1` lo omite a propósito.
- **Versiones**: el plugin tiene versión propia y un protocolo de compatibilidad con el hub; detalles en su README y en [`docs/structure.md`](docs/structure.md).

## Cliente de Linux y Windows

[`checkpoint-client/`](checkpoint-client/README.md) es un cliente de línea de comandos para Linux de escritorio (y para Windows con el modo «Solo cliente» del instalador, probado en un Windows real con 2.6.0-rc.5), también sin SSH: se vincula con un código de 6 dígitos, sincroniza, lanza juegos (`run`) y vigila su cierre (`watch`, con arranque automático por `systemd --user`). Tiene versión propia, independiente de la del hub. Cada Release del hub lleva adjunto su wheel (`checkpoint_client-X.Y.Z-py3-none-any.whl`) con su `.sha256`; cómo instalarlo paso a paso (pipx según la distribución), actualizarlo y desinstalarlo, en la [guía del cliente](checkpoint-client/README.md#instalación). `checkpoint-client update` actualiza el cliente a la última versión estable (Linux con pipx; Windows con el instalador de la Release, en modo «Solo cliente» silencioso); `status` y el vigilante avisan cuando hay una versión nueva.

## Seguridad

- Cambia el usuario y la contraseña del `.env` y restringe sus permisos (`chmod 600 .env`).
- No expongas el servicio a Internet sin un proxy inverso con TLS (activa `CHECKPOINT_COOKIE_SECURE=1` y `CHECKPOINT_TRUST_PROXY=1`).
- **Límite de intentos** en el login y en `/api/hook/*`, por IP de origen y en memoria: los 2 primeros fallos seguidos no esperan, el 3.º bloquea 5 s y cada nuevo fallo duplica la espera hasta 15 min, con `429` y `Retry-After`. Tras un proxy, `CHECKPOINT_TRUST_PROXY=1` hace que cuente la IP real (la última entrada de `X-Forwarded-For`): el proxy debe añadir esa cabecera y el hub no debe ser accesible sin pasar por él. Sin la variable, todos los clientes comparten la IP del proxy; con ella y sin proxy delante, un cliente podría falsear su IP.
- La clave privada vive en `keys/`; no la compartas ni la subas a un repositorio. Si cambia la huella de un dispositivo, la conexión falla: revisa `keys/known_hosts` antes de borrar la entrada.
- Las API keys se guardan cifradas en `data/`; su secreto, `hub.secret`, vive junto a `config.yaml`, fuera de `data/`. Trata las keys como contraseñas, regenera la que se filtre y excluye `hub.secret` de las copias de seguridad (ver [`docs/api.md`](docs/api.md)).
- **Copias en la nube**: se suben sin cifrado propio, así que quien tenga acceso al contenedor puede leerlas. Usa un contenedor privado y unas claves limitadas a él. Las claves se guardan cifradas en `cloud.json`, junto a `config.yaml`, y la web no las vuelve a mostrar.
- Usa una cuenta limitada en los dispositivos. «Este equipo» da acceso al sistema de ficheros de quien ejecuta Checkpoint: no lo ejecutes como administrador o root; sin Docker, `serve` solo escucha en `127.0.0.1` hasta que lo abras a la red.

## Más documentación

| Documento | Contenido |
|---|---|
| [`docs/guide.md`](docs/guide.md) | Sincronización automática, nuevas versiones, un solo dispositivo, desactivar un juego, datos sin dispositivo, copias en la nube, conflictos, cierre automático, idioma, perfil y PWA |
| [`docs/configuration.md`](docs/configuration.md) | Variables de entorno, carpetas y `config.yaml` |
| [`docs/api.md`](docs/api.md) | API keys, vinculación, Steam, OpenAPI, hooks y dispositivos `http` |
| [`docs/development.md`](docs/development.md) | Pruebas, lint, auditorías, publicación de versiones y componentes de UI |
| [`docs/structure.md`](docs/structure.md) | Estructura del código, reglas de dependencia y plugin de Steam Deck |
| [`checkpoint-deck/README.md`](checkpoint-deck/README.md) | Plugin de Steam Deck |
| [`CHANGELOG.md`](CHANGELOG.md) | Historial de cambios |

## Licencia

MIT. Ver [`LICENSE`](LICENSE).
