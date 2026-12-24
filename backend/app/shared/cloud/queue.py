"""Cola de «Copias en la nube» en `DATA_DIR/cloud/queue/`: un fichero por aviso, con nombre único y escrito de forma
atómica, así que sirve entre procesos (`cli.py sync` corre aparte del servidor) sin ningún lock.

Hoy solo hay un aviso, `{"op": "changed", "game": id}`: las copias de ese juego cambiaron y hay que compararlas. Quien
lee la cola deja en su sitio los `op` que no conoce."""

import json
import logging
import os
import uuid
from pathlib import Path

from app.shared.cloud import settings

log = logging.getLogger("checkpoint.sync")
CHANGED = "changed"


def _dir(data_dir: Path) -> Path:
    return Path(data_dir) / "cloud" / "queue"


def mark(data_dir: Path, *games: str) -> None:
    """Apunta que las copias de `games` cambiaron. Con la función apagada no hace nada. Nunca lanza: un fallo de la
    nube no puede hacer fallar una sincronización, y el repaso periódico recoge lo que no se apunte."""
    try:
        if not settings.is_enabled():
            return
        d = _dir(data_dir)
        d.mkdir(parents=True, exist_ok=True)
        for game in games:
            name = uuid.uuid4().hex
            tmp = d / f".{name}.tmp"
            tmp.write_text(json.dumps({"op": CHANGED, "game": game}), encoding="utf-8")
            os.replace(tmp, d / f"{name}.json")
    except Exception as e:
        log.warning("nube: no se pudo apuntar el cambio de un juego (%s)", type(e).__name__)


def waiting(data_dir: Path) -> bool:
    """¿Queda algún aviso sin recoger?"""
    return any(_dir(data_dir).glob("*.json"))


def take(data_dir: Path) -> "set[str]":
    """Recoge (y quita) los avisos de juegos que cambiaron."""
    games = set()
    for f in list(_dir(data_dir).glob("*.json")):
        try:
            item = json.loads(f.read_text(encoding="utf-8"))
            if item["op"] != CHANGED:
                continue
            games.add(str(item["game"]))
        except (ValueError, KeyError, TypeError):
            log.warning("nube: aviso dañado en la cola; se descarta")
        except OSError:
            continue
        try:
            f.unlink(missing_ok=True)
        except OSError as e:
            log.debug("nube: no se pudo quitar un aviso (%s)", type(e).__name__)
    return games
