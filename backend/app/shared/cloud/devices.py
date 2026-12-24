"""Nombres de los dispositivos de otros hubs, en `DATA_DIR/cloud/devices.json` ({id: nombre}): las copias recuperadas de
la nube solo llevan su id. Es prescindible, y la configuración manda siempre."""

import json
import os
import uuid
from pathlib import Path

FILE = "devices.json"


def load(data_dir: Path) -> "dict[str, str]":
    try:
        data = json.loads((Path(data_dir) / "cloud" / FILE).read_text(encoding="utf-8"))
        return {k: v for k, v in data.items() if isinstance(v, str)}
    except (OSError, ValueError, AttributeError):
        return {}


def remember(data_dir: Path, names: "dict[str, str]") -> None:
    """Añade o cambia esos nombres."""
    if not names:
        return
    f = Path(data_dir) / "cloud" / FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f".{FILE}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps({**load(data_dir), **names}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, f)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
