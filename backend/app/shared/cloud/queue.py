"""Cola de «Copias en la nube» en `DATA_DIR/cloud/queue/`: un fichero por aviso, con nombre único y escrito de forma
atómica, así que sirve entre procesos (`cli.py sync` corre aparte del servidor) sin ningún lock.

- `{"op": "changed", "game": id}`: las copias de ese juego cambiaron y hay que compararlas.
- `{"op": "delete", "key": clave, "target": destino}`: esa copia se ha borrado en local a propósito (poda o purga de la
  papelera). Es lo único que borra algo en la nube, y dura hasta que el borrado se confirma o se descarta. Con `new`,
  la copia se ha reubicado: la clave antigua sobra cuando la nueva esté subida (`ready`: ya se ha pedido subirla).

Quien lee la cola deja en su sitio los `op` que no conoce. Apuntar algo nunca lanza."""

import json
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Tuple

from app.shared.cloud import settings

log = logging.getLogger("checkpoint.sync")
CHANGED, DELETE = "changed", "delete"
_policy = threading.Lock()  # entre mirar si hay que apuntar un borrado y apuntarlo no se cuela `forget_deletions`


@dataclass(frozen=True)
class Deletion:
    path: Path  # el fichero del aviso
    key: str
    target: str
    new: str = ""
    ready: bool = False


def current_key(game: str) -> str:
    """Clave de la partida actual, relativa a `<hub>/`."""
    return f"current/{game}.zip"


def version_key(game: str, version: str, source: str) -> str:
    return f"versions/{game}/{version}/{source}.zip"


def _dir(data_dir: Path) -> Path:
    return Path(data_dir) / "cloud" / "queue"


def _write(path: Path, item: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{uuid.uuid4().hex}.tmp")
    tmp.write_text(json.dumps(item), encoding="utf-8")
    os.replace(tmp, path)


def _add(data_dir: Path, item: dict) -> None:
    # La hora va delante: `deletions` los da en el orden en que se apuntaron
    _write(_dir(data_dir) / f"{time.time_ns():020d}-{uuid.uuid4().hex}.json", item)


def mark(data_dir: Path, *games: str) -> None:
    """Apunta que las copias de `games` cambiaron. Con la función apagada no hace nada. Nunca lanza: un fallo de la
    nube no puede hacer fallar una sincronización, y el repaso periódico recoge lo que no se apunte."""
    try:
        if not settings.is_enabled():
            return
        for game in games:
            _add(data_dir, {"op": CHANGED, "game": game})
    except Exception as e:
        log.warning("nube: no se pudo apuntar el cambio de un juego (%s)", type(e).__name__)


def delete(data_dir: Path, keys: Iterable[str]) -> None:
    """Apunta que esas copias se han borrado en local a propósito. Nada si la función está apagada o la política es
    conservarlas. Nunca lanza: como mucho sobra una copia en la nube."""
    delete_moved(data_dir, ((key, "") for key in keys))


def delete_moved(data_dir: Path, pairs: Iterable[Tuple[str, str]]) -> None:
    """Como `delete`, con pares (clave antigua, clave nueva) de copias que han cambiado de sitio."""
    try:
        with _policy:
            if not settings.is_enabled():
                return
            s = settings.load()
            if s.on_delete != "delete":
                return
            for key, new in pairs:
                item = {"op": DELETE, "key": key, "target": s.target}
                _add(data_dir, {**item, "new": new, "ready": False} if new else item)
    except Exception as e:
        log.warning("nube: no se pudo apuntar el borrado de una copia (%s)", type(e).__name__)


def deletions(data_dir: Path) -> "list[Deletion]":
    """Borrados pendientes, del más antiguo al más nuevo: uno posterior puede deshacer otro, y al revés quedaría
    en la nube una copia de más."""
    return [d for d in map(read_deletion, sorted(_dir(data_dir).glob("*.json"))) if d]


def read_deletion(f: Path) -> Optional[Deletion]:
    """El borrado de ese aviso, si lo es y sigue ahí. Los que no se entienden se descartan: ante la duda no se borra
    nada."""
    try:
        item = json.loads(f.read_text(encoding="utf-8"))
        if item["op"] != DELETE:
            return None
        d = Deletion(f, item["key"], item["target"], item.get("new", ""), item.get("ready") is True)
        if not all(isinstance(v, str) for v in (d.key, d.target, d.new)):
            raise TypeError
        return d
    except (ValueError, KeyError, TypeError):
        log.warning("nube: aviso dañado en la cola; se descarta")
        _unlink(f)
    except OSError:
        pass
    return None


def rewrite(d: Deletion) -> None:
    """Cambia un aviso, si sigue ahí."""
    item = {"op": DELETE, "key": d.key, "target": d.target}
    with _policy:
        if d.path.exists():
            _write(d.path, {**item, "new": d.new, "ready": d.ready} if d.new else item)


def forget_deletions(data_dir: Path) -> None:
    """Olvida los borrados pendientes. Se llama con la política «keep» ya guardada: así no se apuntan más."""
    with _policy:
        for d in deletions(data_dir):
            _unlink(d.path)


def drop(d: Deletion) -> None:
    d.path.unlink(missing_ok=True)


def _unlink(f: Path) -> None:
    try:
        f.unlink(missing_ok=True)
    except OSError as e:
        log.debug("nube: no se pudo quitar un aviso (%s)", type(e).__name__)


def waiting(data_dir: Path) -> bool:
    """¿Queda algún juego que cambió sin recoger?"""
    for f in _dir(data_dir).glob("*.json"):
        try:
            if json.loads(f.read_text(encoding="utf-8"))["op"] == CHANGED:
                return True
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return False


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
        _unlink(f)
    return games
