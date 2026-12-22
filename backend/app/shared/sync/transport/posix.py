"""Transporte SSH + rsync hacia dispositivos POSIX."""

import re
import shlex
import subprocess
from typing import Dict, List, Optional

from checkpoint_core.gameproc import KEYS

from app.core import settings
from app.shared.config.models import PROC_RE, Device
from app.shared.sync.transport import base
from app.shared.sync.transport.base import Transport, TransportError, _ensure_host_key, _fail, _ssh_base, log
from app.shared.sync.transport.shared import MASTER_CMD, close_master, open_master


# Comando fijo (sin datos del juego): del entorno de cada proceso solo salen las claves de gameproc, nunca el resto
# (tokens). `sh` POSIX/busybox; `@@` separa los procesos que tienen alguna. Un solo `grep -l` prefiltra los ficheros
# para no lanzar `tr | grep` por cada pid en cada sondeo.
ENV_CMD = (
    "for f in $(grep -laE 'SteamAppId=|SteamOverlayGameId=|GAME_NAME=|WINEPREFIX=' /proc/[0-9]*/environ 2>/dev/null); "
    "do { tr '\\0' '\\n' < \"$f\" | "
    "grep -aE '^(SteamAppId|SteamOverlayGameId|GAME_NAME|WINEPREFIX)=' && echo @@; } 2>/dev/null; done; true"
)


def parse_envs(out: str) -> List[Dict[str, str]]:
    envs, cur = [], {}
    for line in out.splitlines():
        if line == "@@":
            if cur:
                envs.append(cur)
            cur = {}
            continue
        k, sep, v = line.partition("=")
        if sep and k in KEYS:
            cur[k] = v
    return envs + ([cur] if cur else [])


# Un socket UNIX admite 104 bytes con el NUL final (macOS; Linux, 108) y ssh lo crea con un sufijo temporal de 17.
MAX_SOCKET = 104 - 1 - 17
# ssh interpreta espacios, comillas, `%` y `${}` en ControlPath: con una ruta rara no se comparte.
SOCKET_RE = re.compile(r"[A-Za-z0-9_./-]{1,%d}" % MAX_SOCKET)
SOCKET_ERRORS = (b"unix_listener", b"ControlPath", b"ControlSocket", b"muxserver")


class PosixTransport(Transport):
    _socket: Optional[str] = None  # con valor, las órdenes comparten la conexión que abre check()
    _master: Optional[subprocess.Popen] = None  # proceso de esa conexión

    def __init__(self, dev: Device):
        self.dev = dev

    def share_connection(self, socket):
        if SOCKET_RE.fullmatch(socket):
            self._socket = socket

    def close_connection(self):
        if self._master:
            master, self._master = self._master, None
            close_master(master)

    def _ssh_args(self, master=False) -> List[str]:
        args = _ssh_base(self.dev)
        if self._socket:
            # ControlMaster=no: si la conexión principal ya no está, ssh conecta directamente.
            mode = ["ControlMaster=yes", "ControlPersist=no"] if master else ["ControlMaster=no"]
            args[-1:-1] = [a for o in [*mode, f"ControlPath={self._socket}"] for a in ("-o", o)]
        return args

    def _ssh(self, remote_cmd: str, timeout=60):
        log.debug("ssh %s:%s ejecuta %r", self.dev.host, self.dev.port, remote_cmd)
        return base._run(self._ssh_args() + [remote_cmd], timeout=timeout)

    def _check_shared(self) -> bool:
        """Comprueba la conexión dejándola abierta para las demás órdenes. False: hay que comprobar sin compartir."""
        log.debug("ssh %s:%s ejecuta %r", self.dev.host, self.dev.port, MASTER_CMD)
        self._master, p = open_master(self._ssh_args(master=True) + [MASTER_CMD], settings.SSH_TIMEOUT + 10)
        if self._master:
            return True
        # 255 es un fallo del propio ssh; otro código, que conectó pero el remoto no ejecutó la orden.
        if p.returncode == 255 and not any(m in p.stderr for m in SOCKET_ERRORS):
            raise _fail("err.transport.ssh_failed", p, self.dev)
        log.debug("no se puede compartir la conexión: se repite sin compartir")
        self._socket = None
        return False

    def check(self):
        self.first_use = _ensure_host_key(self.dev)
        if self._socket and self._check_shared():
            return
        p = self._ssh("true", timeout=settings.SSH_TIMEOUT + 10)
        if p.returncode != 0:
            raise _fail("err.transport.ssh_failed", p, self.dev)

    def exists(self, path):
        p = self._ssh(f"test -d {shlex.quote(path)}")
        if p.returncode == 0:
            return True
        if p.returncode == 1:
            return False
        raise _fail("err.transport.ssh_failed", p, self.dev)

    def _rsh(self) -> str:
        return " ".join(shlex.quote(a) for a in self._ssh_args()[:-1])

    def pull(self, path, dest):
        dest.mkdir(parents=True, exist_ok=True)
        p = base._run(
            ["rsync", "-a", "--delete", "-s", "-e", self._rsh(), f"{self.dev.user}@{self.dev.host}:{path}/", f"{dest}/"]
        )
        if p.returncode != 0:
            raise _fail("err.transport.rsync_pull_failed", p, self.dev)

    def push(self, src, path, extras=()):
        p = self._ssh(f"mkdir -p {shlex.quote(path)}")
        if p.returncode != 0:
            raise _fail("err.transport.mkdir_failed", p, self.dev)
        # --delay-updates/--delete-delay: los ficheros se colocan al final de la transferencia (casi atómico).
        p = base._run(
            [
                "rsync",
                "-a",
                "--delete-delay",
                "--delay-updates",
                "-s",
                "-e",
                self._rsh(),
                f"{src}/",
                f"{self.dev.user}@{self.dev.host}:{path}/",
            ]
        )
        if p.returncode != 0:
            raise _fail("err.transport.rsync_push_failed", p, self.dev)

    def process_running(self, name):
        if not PROC_RE.match(name):
            raise TransportError("err.transport.process_invalid")
        # [x]yz evita que pgrep -f coincida con su propia línea de comandos.
        pat = "[" + re.escape(name[0]) + "]" + re.escape(name[1:])
        p = self._ssh(f"pgrep -f -- {shlex.quote(pat)}")
        if p.returncode == 0:
            return True
        if p.returncode == 1:
            return False
        raise _fail("err.transport.pgrep_failed", p, self.dev)

    def game_envs(self):
        p = self._ssh(ENV_CMD, timeout=30)
        if p.returncode != 0:
            raise _fail("err.transport.pgrep_failed", p, self.dev)
        return parse_envs(p.stdout.decode("utf-8", "replace"))
