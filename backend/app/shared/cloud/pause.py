"""Mientras se recuperan copias de la nube no se poda ninguna versión, tampoco desde otro proceso (`cli.py sync`).

`cloud/recovery.lock` lo tiene quien recupera, y se libera solo si muere. El marcador `recovery.pause`, que solo existe
mientras tanto, evita que cada poda tenga que probar el lock."""

import time
from contextlib import suppress
from pathlib import Path
from typing import Callable

from app.shared.sync import locking

_WAIT = 1.0  # s: una poda prueba el lock un instante si encuentra el marcador de un proceso que murió


def _files(data_dir: Path) -> "tuple[Path, Path]":
    d = Path(data_dir) / "cloud"
    return d / "recovery.lock", d / "recovery.pause"


def take(data_dir: Path) -> Callable[[], None]:
    """Empieza la pausa y devuelve cómo terminarla. LockBusy si ya se está recuperando."""
    lock, marker = _files(data_dir)
    end = time.monotonic() + _WAIT
    while True:
        try:
            handle = locking.acquire(lock)
            break
        except locking.LockBusy:
            if time.monotonic() > end:
                raise
            time.sleep(0.05)
    try:
        marker.touch()
    except BaseException:
        handle.release()
        raise

    def release() -> None:
        with suppress(OSError):
            marker.unlink()
        handle.release()

    return release


def active(data_dir: Path) -> bool:
    lock, marker = _files(data_dir)
    if not marker.exists():
        return False
    try:
        handle = locking.acquire(lock)
    except (locking.LockBusy, OSError):
        return True
    with suppress(OSError):  # lo dejó un proceso que murió
        marker.unlink()
    handle.release()
    return False
