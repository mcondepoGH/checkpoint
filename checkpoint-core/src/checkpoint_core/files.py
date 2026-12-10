"""Operaciones de ficheros comunes a la sincronización: borrar sin seguir enlaces y sha256 + tamaño de un fichero."""

import hashlib
import os
import shutil
from typing import Tuple

from checkpoint_core.manifest import BLOCK


def remove_path(path: str) -> None:
    """Borra un fichero, enlace o carpeta (sin seguir enlaces)."""
    if os.path.islink(path) or not os.path.isdir(path):
        os.unlink(path)
    else:
        shutil.rmtree(path)


def sha_size(path: str) -> Tuple[str, int]:
    """(sha256 en hexadecimal, tamaño en bytes) del contenido de `path`, leído por bloques."""
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(BLOCK), b""):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n
