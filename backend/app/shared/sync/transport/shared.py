"""Una sola conexión SSH por dispositivo durante una sincronización (multiplexado de OpenSSH)."""

import logging
import os
import selectors
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from typing import Callable, Iterator, List, Optional, Tuple

from app.shared.sync.transport.base import Transport, TransportError

log = logging.getLogger("checkpoint.transport")

# La conexión principal es un hijo directo del hub que espera en `cat`. Vive lo que viva su stdin: al cerrarlo sale, y
# si el hub muere el sistema cierra la tubería y sale igual. Por eso no hace falta ControlPersist, que además la
# pasaría a segundo plano: en Docker nadie recogería ese proceso huérfano y quedaría un zombi por sincronización.
MASTER_CMD = "echo ok && exec cat"
CLOSE_GRACE = 2  # s que se espera a que salga antes de cada medida más drástica


def open_master(args: List[str], timeout: float) -> Tuple[Optional[subprocess.Popen], subprocess.CompletedProcess]:
    """Lanza la conexión principal y espera su `ok`. Si ssh sale antes, (None, resultado con su código y stderr);
    si se agota el tiempo, TransportError. Solo deja un proceso vivo cuando lo devuelve."""
    t0 = time.monotonic()
    with tempfile.TemporaryFile() as err:  # fichero y no tubería: nadie la leería y, llena, bloquearía a ssh
        try:
            proc = subprocess.Popen(args, bufsize=0, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        except FileNotFoundError as e:
            raise TransportError("err.transport.missing_binary", binary=e.filename) from e
        ready = False
        try:
            rc = _wait_ok(proc, timeout)
            ready = rc is None
            log.debug("%s: rc=%s en %.0f ms", args[0], rc or 0, (time.monotonic() - t0) * 1000)
            if rc is None:
                return proc, subprocess.CompletedProcess(args, 0, b"", b"")
            err.seek(0)
            return None, subprocess.CompletedProcess(args, rc, b"", err.read())
        except subprocess.TimeoutExpired as e:
            proc.kill()
            log.debug("%s: timeout tras %.0f ms (límite %ss)", args[0], (time.monotonic() - t0) * 1000, timeout)
            raise TransportError("err.transport.timeout") from e
        finally:
            if not ready:
                close_master(proc)


def _wait_ok(proc: subprocess.Popen, timeout: float) -> Optional[int]:
    """None cuando llega el `ok`; el código de salida si ssh termina antes."""
    deadline = time.monotonic() + timeout
    tail = b""
    with selectors.DefaultSelector() as sel:
        sel.register(proc.stdout, selectors.EVENT_READ)  # pyright: ignore[reportArgumentType]  # con PIPE nunca es None
        while (left := deadline - time.monotonic()) > 0:
            if not sel.select(left):
                continue
            chunk = proc.stdout.read(4096)  # pyright: ignore[reportOptionalMemberAccess]
            if not chunk:
                return proc.wait(timeout=left)
            *lines, tail = (tail + chunk).split(b"\n")
            # El shell remoto puede saludar antes, incluso sin salto de línea: basta con que la línea acabe en `ok`.
            if any(line.rstrip().endswith(b"ok") for line in lines):
                return None
    raise subprocess.TimeoutExpired(proc.args, timeout)


def close_master(proc: subprocess.Popen) -> None:
    """Cierra la conexión principal y la recoge siempre (sin `wait` quedaría un zombi)."""
    try:
        for stop in (proc.stdin.close, proc.terminate, proc.kill):  # pyright: ignore[reportOptionalMemberAccess]
            stop()
            try:
                proc.wait(timeout=CLOSE_GRACE)
                return
            except subprocess.TimeoutExpired:
                log.debug("la conexión compartida no se cierra en %s s", CLOSE_GRACE)
        proc.wait()
    finally:
        proc.stdout.close()  # pyright: ignore[reportOptionalMemberAccess]


@contextmanager
def shared_connections() -> Iterator[Callable[[Transport], Transport]]:
    """Da una función que prepara un transporte para compartir su conexión; al salir las cierra todas, pase lo que
    pase. Los sockets van en una carpeta privada (0700) de esta sincronización: dos a la vez no comparten nada."""
    folder = None
    if os.name != "nt":  # el ssh de Windows no admite ControlMaster
        try:
            folder = tempfile.mkdtemp(prefix="cp-")
        except OSError as e:
            log.debug("sin carpeta para compartir conexiones: %s", e)
    opened: List[Transport] = []

    def share(t: Transport) -> Transport:
        if folder:
            t.share_connection(f"{folder}/{len(opened)}")
            opened.append(t)
        return t

    try:
        yield share
    finally:
        for t in opened:
            try:
                t.close_connection()
            except Exception as e:  # cerrar es limpieza: no cambia el resultado ni tapa el error en curso
                log.debug("cierre de la conexión compartida fallido: %s", e)
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
