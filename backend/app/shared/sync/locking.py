"""Lock por juego portable: no bloqueante, se libera al cerrar o si el proceso muere.

- POSIX: fcntl.flock (igual que siempre).
- Windows: msvcrt.locking sobre 1 byte.
- Sin ninguno de los dos: fichero `<lock>.excl` creado con O_EXCL que contiene el PID; un PID muerto
  (solo comprobable en POSIX) se considera lock huérfano.

Quien solo copia (la subida a la nube) lo toma con `yielding`, que deja al lado `<lock>.yield` («estoy copiando y
cedo»): quien lo necesite de verdad crea `<lock>.want` («lo necesito») y espera un poco a que lo suelte. Vale entre
procesos y con varios esperando a la vez.
"""

import os
import sys
import time
import uuid
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Optional

# Módulos opcionales según el sistema (y los tests los sustituyen): pyright no lo sigue, de ahí los `ignore` puntuales
# de `acquire`. No se cambian por ramas de `sys.platform`, que alterarían qué código se ejecuta.
try:  # POSIX
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None
try:  # Windows
    import msvcrt
except ImportError:
    msvcrt = None


YIELD_SUFFIX = ".yield"
WANT_SUFFIX = ".want"
FILES = ("", ".excl", YIELD_SUFFIX, WANT_SUFFIX)  # lo que puede haber en disco de un lock, tras su ruta
YIELD_WAIT = 5.0  # s como mucho que se espera a que quien copia suelte el lock
YIELD_POLL = 0.02  # s


class LockBusy(Exception):
    """El lock lo tiene otro."""


class Yielded(LockBusy):
    """Quien copiaba lo deja: alguien necesita el lock."""


def _pid_alive(pid: int) -> bool:
    if sys.platform.startswith("win"):
        return True  # no se puede comprobar sin riesgo (os.kill termina procesos en Windows)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class _Handle:
    def __init__(self, release):
        self.release = release


def _beside(path: Path, suffix: str) -> Path:
    return path.with_name(path.name + suffix)


def acquire(path: Path, backend: Optional[str] = None) -> _Handle:
    """Toma el lock en `path` o lanza LockBusy: al momento, salvo que lo tenga quien copia para la nube, al que se le
    pide y se le espera hasta YIELD_WAIT (por eso no se llama desde el bucle asyncio). `backend`: 'flock' | 'msvcrt' |
    'excl' (tests)."""
    path = Path(path)
    marker, want = _beside(path, YIELD_SUFFIX), _beside(path, WANT_SUFFIX)
    # Antes de probar: si no, quien copia puede cederlo y otro que esperaba adelantarse, y al mirar ya no habría marcador
    copying = os.path.lexists(marker)
    try:
        return _try_acquire(path, backend)
    except LockBusy:
        if not copying and not os.path.lexists(marker):
            return _try_acquire(path, backend)  # pudo soltarlo, y quitar el marcador, entre una cosa y otra
    end = time.monotonic() + YIELD_WAIT
    while True:
        with suppress(OSError):  # en cada vuelta: lo quita quien lo consigue, y otros pueden seguir esperando
            want.touch()
        time.sleep(YIELD_POLL)
        try:
            handle = _try_acquire(path, backend)
        except LockBusy:
            if time.monotonic() < end:
                continue
            # Nadie cede: el marcador es de un proceso muerto y no debe costar otra espera. La petición se queda, por
            # si es una copia viva y lenta.
            with suppress(OSError):
                marker.unlink()
            raise
        with suppress(OSError):
            want.unlink()
        return handle


@contextmanager
def yielding(path: Path, backend: Optional[str] = None):
    """Toma el lock dispuesto a cederlo, sin pedir paso a nadie. Da una función que hay que llamar a menudo: lanza
    Yielded en cuanto alguien lo necesita."""
    path = Path(path)
    marker, want = _beside(path, YIELD_SUFFIX), _beside(path, WANT_SUFFIX)
    path.parent.mkdir(parents=True, exist_ok=True)
    with suppress(OSError):  # una petición vieja; quien siga esperando la repite
        want.unlink()
    mine = not os.path.lexists(marker)
    for left in range(10, -1, -1):  # antes de tomarlo: nadie puede encontrarlo ocupado y sin marcador
        try:
            marker.touch()
            break
        except PermissionError:  # Windows: a medio borrar
            if not left:
                raise
            time.sleep(YIELD_POLL)

    def check() -> None:
        if os.path.lexists(want):
            raise Yielded()

    try:
        handle = _try_acquire(path, backend)
        mine = True
        try:
            yield check
        finally:
            handle.release()
    finally:
        if mine:  # si no, es de otro que está copiando
            with suppress(OSError):  # después de soltarlo, por lo mismo
                marker.unlink()


def _try_acquire(path: Path, backend: Optional[str]) -> _Handle:
    path.parent.mkdir(parents=True, exist_ok=True)
    backend = backend or ("flock" if fcntl else "msvcrt" if msvcrt else "excl")
    if backend == "excl":
        return _acquire_excl(path)
    f = open(path, "a+b")
    try:
        if backend == "flock":
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)  # pyright: ignore[reportOptionalMemberAccess]
            except (BlockingIOError, PermissionError):
                raise LockBusy() from None

            def release():
                try:
                    fcntl.flock(f, fcntl.LOCK_UN)  # pyright: ignore[reportOptionalMemberAccess]
                finally:
                    f.close()
        else:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)  # pyright: ignore[reportOptionalMemberAccess, reportAttributeAccessIssue]
            except OSError:
                raise LockBusy() from None

            def release():
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)  # pyright: ignore[reportOptionalMemberAccess, reportAttributeAccessIssue]
                finally:
                    f.close()
    except BaseException:
        f.close()
        raise
    return _Handle(release)


def _acquire_excl(path: Path) -> _Handle:
    lock = path.with_name(path.name + ".excl")
    for _ in range(2):
        # El PID se escribe en un temporal y se publica con os.link (atómico, falla si ya existe): nadie
        # puede ver nunca un fichero de lock a medias.
        tmp = lock.with_name(f"{lock.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
        tmp.write_text(str(os.getpid()), encoding="utf-8")
        try:
            os.link(tmp, lock)
        except FileExistsError:
            try:
                pid = int(lock.read_text(encoding="utf-8").strip() or 0)
            except (OSError, ValueError):
                pid = 0
            tmp.unlink(missing_ok=True)
            if pid and _pid_alive(pid):
                raise LockBusy() from None
            try:  # huérfano (proceso muerto o fichero ilegible): se retira y se reintenta una vez
                lock.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                raise LockBusy() from None
            continue
        except OSError:  # el sistema de ficheros no admite enlaces duros: creación exclusiva directa
            tmp.unlink(missing_ok=True)
            try:
                fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            except OSError:
                raise LockBusy() from None
            with os.fdopen(fd, "w") as f:
                f.write(str(os.getpid()))
        else:
            tmp.unlink(missing_ok=True)

        def release():
            for left in range(50, -1, -1):
                try:
                    lock.unlink(missing_ok=True)
                    return
                except PermissionError:  # Windows: otro lo está leyendo
                    if not left:
                        raise
                    time.sleep(YIELD_POLL)

        return _Handle(release)
    raise LockBusy()


@contextmanager
def locked(path: Path, backend: Optional[str] = None):
    h = acquire(path, backend)
    try:
        yield
    finally:
        h.release()
