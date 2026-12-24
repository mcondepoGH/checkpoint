"""Registro de lo subido, en `DATA_DIR/cloud/uploaded.json`: evita volver a subirlo y da los totales sin tocar la red.

Vale solo para un servicio, un contenedor y un id de hub. Es prescindible: si falta, está dañado o es de otro destino,
se rehace con `rebuild` a partir del listado de la nube."""

import json
import os
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from app.shared.cloud import index
from app.shared.cloud.client import RemoteObject
from app.shared.sync.trash import plain_name
from app.shared.sync.versions import VERSION_RE
from app.shared.time import iso_z

FILE = "uploaded.json"
FORMAT = 1
_lock = threading.Lock()  # en Windows no se puede reemplazar un fichero que otro hilo está leyendo


@dataclass
class Registry:
    """Las claves son relativas a `<hub>/`."""

    target: str
    # {clave: {"size"} y, si lo subió este hub: "hash" del contenido, "etag" y "sig" (huella barata) de la actual}.
    # Con "redo" sigue ocupando sitio en la nube, pero ya no vale como copia subida
    copies: "dict[str, dict]" = field(default_factory=dict)
    index: Optional[dict] = None  # el índice tal como está en la nube
    rescued: "dict[str, str]" = field(default_factory=dict)  # {clave: etag desconocido ya guardado como versión}
    stale: "dict[str, str]" = field(default_factory=dict)  # {clave: versión vigente}: quedan ocultas por limpiar
    last_upload: Optional[str] = None

    def has(self, key: str) -> bool:
        """¿Está subida esa copia?"""
        return key in self.copies and not self.copies[key].get("redo")

    def redo(self, key: str) -> None:
        """Lo que haya en la nube en esa clave deja de valer: si la copia está en local, hay que volver a subirla."""
        if key in self.copies:
            self.copies[key] = {"size": self.copies[key]["size"], "redo": True}


def load(data_dir: Path, wanted: str) -> Optional[Registry]:
    """El registro de ese destino, o None si no hay uno válido."""
    try:
        with _lock:
            data = json.loads((Path(data_dir) / "cloud" / FILE).read_text(encoding="utf-8"))
        if data.pop("format") != FORMAT or data["target"] != wanted:
            return None
        reg = Registry(**data)
        ok = all(isinstance(d, dict) for d in (reg.copies, reg.rescued, reg.stale))
        if not ok or any(type(c["size"]) is not int for c in reg.copies.values()):
            return None
        if reg.index is not None and index.parse(index.dump(reg.index)) != reg.index:
            return None
        return reg
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def save(data_dir: Path, reg: Registry) -> None:
    d = Path(data_dir) / "cloud"
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{FILE}.tmp"  # solo escribe quien tiene `worker.lock`
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"format": FORMAT, **asdict(reg)}, f)
        f.flush()
        os.fsync(f.fileno())
    with _lock:
        os.replace(tmp, d / FILE)


def is_copy(rel: str) -> bool:
    """¿Es la clave (relativa a `<hub>/`) de una copia?"""
    if not rel.endswith(".zip"):
        return False
    kind, *parts = rel.removesuffix(".zip").split("/")
    if not all(plain_name(p) for p in parts):
        return False
    return (kind == "current" and len(parts) == 1) or (
        kind == "versions" and len(parts) == 3 and bool(VERSION_RE.match(parts[1]))
    )


def rebuild(wanted: str, prefix: str, objects: Iterable[RemoteObject]) -> Registry:
    """Registro a partir del listado de `prefix`. Las versiones se dan por subidas por su nombre: son inmutables."""
    reg = Registry(wanted)
    dates: "list[datetime]" = []
    for o in objects:
        rel = o.key.removeprefix(prefix)
        if is_copy(rel):
            reg.copies[rel] = {"size": o.size}
            if o.modified:
                dates.append(o.modified)
    if dates:
        reg.last_upload = iso_z(max(dates))
    return reg
