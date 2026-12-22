"""Acceso a dispositivos por SSH. Siempre listas de argumentos (sin shell local).

En el extremo remoto, ssh entrega una cadena al shell del servidor: las rutas
ya vienen validadas por config.normalize_path (lista blanca) y además se
entrecomillan (shlex.quote en POSIX, comillas dobles en cmd.exe).

Aquí: errores, interfaz `Transport` y utilidades compartidas por los transportes.
"""

import logging
import subprocess
import time
from pathlib import Path
from typing import Iterable, List, Mapping, Optional

from checkpoint_core import gameproc

from app.core import bootstrap, settings
from app.core.errors import describe_code, error_body
from app.shared.config.models import PATH_CHARS_RE, Device

log = logging.getLogger(
    "checkpoint.transport"
)  # DEBUG: duración de cada comando ssh/rsync (nunca args, claves ni contenidos)


class TransportError(RuntimeError):
    """Contrato i18n: `code` (`err.transport.<causa>` o `err.bootstrap.<causa>`) + `params`. El stderr de
    ssh/rsync/tar no se traduce: va en el param `detail`. `str(e)` es técnico (logs)."""

    def __init__(self, code: str, **params):
        super().__init__(describe_code(code, params))
        self.code, self.params = code, params

    def body(self) -> dict:
        return error_body(self.code, **self.params)


class Transport:
    """Interfaz. Rutas ya normalizadas."""

    def check(self) -> None: ...
    def exists(self, path: str) -> bool: ...
    def pull(self, path: str, dest: Path) -> None: ...
    def push(self, src: Path, path: str, extras: Iterable[str] = ()) -> None: ...
    def process_running(self, name: str) -> bool: ...

    # Compartir una conexión entre las órdenes de una sincronización; sin soporte: nada que hacer.
    def share_connection(self, socket: str) -> None: ...
    def close_connection(self) -> None: ...

    def game_envs(self) -> Iterable[Mapping[str, str]]:
        """Entornos (solo las claves de gameproc) de los procesos del dispositivo; sin soporte: ninguno."""
        return []

    # Windows: Steam anota en el registro el appid del juego abierto (sin `process` no hace falta escanear entornos).
    steam_registry = False

    def steam_running_appid(self) -> Optional[int]:
        """Solo con `steam_registry`: appid de `RunningAppID`; None = ningún juego de Steam abierto."""
        return None

    def game_running(self, process, appid, save_path) -> bool:
        """¿Está el juego abierto? Manda `process` si existe; si no, el registro de Steam (Windows) o el entorno de los procesos (Linux)."""
        if process:
            return self.process_running(process)
        if self.steam_registry:
            if not appid:  # en Windows los juegos de solo ruta no se detectan
                return False
            try:
                return self.steam_running_appid() == appid
            except TransportError as e:
                log.warning("lectura del registro de Steam fallida, se asume juego cerrado: %s", e)
                return False
        if appid or save_path:
            try:
                envs = self.game_envs()
            except TransportError as e:
                # Sin `process` el escaneo es una ayuda: si falla no se aborta el sync (antes ni se consultaba).
                log.warning("escaneo de entornos fallido, se asume juego cerrado: %s", e)
                return False
            return any(gameproc.is_game_env(env, appid, save_path) for env in envs)
        return False


def _ssh_base(dev: Device) -> List[str]:
    return [
        "ssh",
        "-p",
        str(dev.port),
        "-i",
        settings.SSH_KEY,
        "-o",
        "BatchMode=yes",
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        f"UserKnownHostsFile={settings.KNOWN_HOSTS}",
        "-o",
        f"ConnectTimeout={settings.SSH_TIMEOUT}",
        "-o",
        "ServerAliveInterval=15",
        f"{dev.user}@{dev.host}",
    ]


def _run(args: List[str], timeout=600, stdin=None) -> subprocess.CompletedProcess:
    t0 = time.monotonic()
    try:
        p = subprocess.run(args, capture_output=True, timeout=timeout, stdin=stdin)
        log.debug("%s: rc=%s en %.0f ms", args[0], p.returncode, (time.monotonic() - t0) * 1000)
        return p
    except subprocess.TimeoutExpired as e:
        log.debug("%s: timeout tras %.0f ms (límite %ss)", args[0], (time.monotonic() - t0) * 1000, timeout)
        raise TransportError("err.transport.timeout") from e
    except FileNotFoundError as e:
        raise TransportError("err.transport.missing_binary", binary=e.filename) from e


def _err(p: subprocess.CompletedProcess) -> str:
    return (p.stderr or b"").decode("utf-8", "replace").strip()[-300:]


def _fail(code: str, p: subprocess.CompletedProcess, dev: Optional[Device] = None) -> TransportError:
    """Error de un comando ssh/rsync: stderr como `detail`; si es un cambio de host key, su propio código."""
    txt = _err(p)
    if dev and bootstrap.host_key_changed(txt):
        return TransportError(bootstrap.HOST_KEY_CHANGED, host=dev.host, port=dev.port)
    return TransportError(code, detail=txt)


def _ensure_host_key(dev: Device) -> bool:
    """TOFU antes de conectar; el fallo se reporta como TransportError. True si guardó una huella nueva."""
    try:
        # solo llegan transportes SSH: config exige `host` si el dispositivo no es `local` ni `http`
        return bootstrap.ensure_host_key(dev.host, dev.port)  # pyright: ignore[reportArgumentType]
    except bootstrap.BootstrapError as e:
        raise TransportError(e.code, **e.params) from e


def _safe_rel(rel: str) -> bool:
    return bool(PATH_CHARS_RE.match(rel)) and ".." not in rel.split("/") and not rel.startswith("/")
