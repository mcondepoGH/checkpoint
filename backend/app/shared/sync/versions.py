"""Versiones guardadas en data/versions/<juego>/ y reemplazo casi atómico de directorios."""

import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Union

from app.shared.cloud import devices as cloud_devices, pause as cloud_pause, queue as cloud_queue
from app.shared.sync.fingerprint import tree_stats

VERSION_RE = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{6}(-[0-9]+)?\Z"
)  # \Z y [0-9]: sin «\n» final ni dígitos Unicode


def _fmt(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else "-"


def _version_key(name: str):
    """Orden cronológico por el nombre (AAAA-MM-DD_HHMMSS[-n]); el sufijo -n se compara como número."""
    stamp, _, n = name[:17], name[17:18], name[18:]
    return (stamp, int(n) if n.isdigit() else 0)


def list_versions(data_dir: Path, game: str, names: Optional[Dict[str, str]] = None) -> List[dict]:
    """Versiones guardadas de `game` (id). `names` ({id de origen: nombre}) añade el nombre visible a cada origen y,
    si se pasa, marca `unknown: True` en los orígenes que ya no son un dispositivo de la config (borrado o con el nombre
    antiguo; `hub` nunca lo es): se siguen pudiendo restaurar al hub. De los recuperados de otro hub sale su nombre."""
    marks = names is not None
    names = names or {}
    shown = {**cloud_devices.load(data_dir), **names} if marks else {}
    base = Path(data_dir) / "versions" / game
    out = []
    if base.is_dir():
        for d in sorted(base.iterdir(), key=lambda d: _version_key(d.name), reverse=True):
            if d.is_dir() and VERSION_RE.match(d.name):
                sources = []
                for s in sorted(d.iterdir()):
                    if s.is_dir():
                        files, mtime = tree_stats(s)
                        item = {
                            "source": s.name,
                            "name": shown.get(s.name, s.name),
                            "files": files,
                            "mtime": _fmt(mtime),
                        }
                        if marks and s.name != "hub" and s.name not in names:
                            item["unknown"] = True
                        sources.append(item)
                out.append({"version": d.name, "sources": sources})
    return out


def count_versions(data_dir: Path, game: str) -> int:
    base = Path(data_dir) / "versions" / game
    if not base.is_dir():
        return 0
    # Una carpeta de versión vacía (sin orígenes) no cuenta: no hay nada que restaurar.
    return sum(
        1 for d in base.iterdir() if d.is_dir() and not d.is_symlink() and VERSION_RE.match(d.name) and any(d.iterdir())
    )


def latest_version(data_dir: Path, game: str) -> Optional[str]:
    """Id de la versión más reciente de `game` (orden cronológico), o None si no hay. Barato: solo lista nombres."""
    base = Path(data_dir) / "versions" / game
    if not base.is_dir():
        return None
    names = [d.name for d in base.iterdir() if d.is_dir() and not d.is_symlink() and VERSION_RE.match(d.name)]
    return max(names, key=_version_key) if names else None


def current_state(data_dir: Path, game: str) -> Optional[dict]:
    """Estado actual del hub de `game` ({id, mtime, files, size}) o None si no tiene ficheros. Solo `stat` (nada de
    hashes ni lecturas): lo usa el `/limit` que se consulta cada ~15 s. `id` cambia con cualquier subida (mtime máximo,
    nº de ficheros y tamaño) y sirve para saber si hay que recargar; `mtime` es la fecha de la última modificación."""
    root = Path(data_dir) / "hub" / game
    if not root.is_dir():
        return None
    mt = size = files = 0
    for p in root.rglob("*"):
        if p.is_symlink() or not p.is_file():
            continue
        st = p.stat()
        files += 1
        size += st.st_size
        mt = max(mt, int(st.st_mtime))
    if not files:
        return None
    return {"id": f"{mt}-{files}-{size}", "mtime": _fmt(mt), "files": files, "size": size}


def has_files(path: Path) -> bool:
    """¿Es una carpeta real con algún fichero? Sin él no hay copia que guardar en la nube."""
    if path.is_symlink():
        return False
    return any(not os.path.islink(os.path.join(d, f)) for d, _, files in os.walk(path) for f in files)


def cloud_keys(game: str, version: str, vdir: Path) -> List[str]:
    """Claves en la nube de las copias que hay en la carpeta `vdir` de una versión."""
    try:
        return [cloud_queue.version_key(game, version, s.name) for s in sorted(vdir.iterdir()) if has_files(s)]
    except OSError:
        return []


def prune_versions(
    data_dir: Path, game: str, keep: int, log=lambda m: None, protect: Union[str, Iterable[str], None] = None
) -> List[str]:
    """Borra las versiones MÁS ANTIGUAS de `game` hasta dejar `keep` (0 = sin límite: no borra nada).

    Orden por el nombre de la versión (no por mtime). Nunca borra `protect` (la recién creada, o un conjunto de nombres, p. ej. las restauradas de la papelera) ni deja
    menos de 1. Solo toca directorios reales dentro de data/versions/<slug>/ (symlinks se ignoran).
    Devuelve los nombres borrados. El llamador debe tener el lock del juego. Mientras se recuperan copias de la nube no
    borra nada: lo hará la siguiente.
    """
    if keep <= 0:
        return []
    if cloud_pause.active(data_dir):
        log(f"poda (máx. {keep}): se deja para después, se están recuperando copias de la nube")
        return []
    protected = {protect} if isinstance(protect, str) else set(protect or ())
    base = Path(data_dir) / "versions" / game
    root = (Path(data_dir) / "versions").resolve()
    if base.is_symlink() or not base.is_dir() or base.resolve().parent != root:
        return []
    base = base.resolve()
    dirs = sorted(
        (d for d in base.iterdir() if d.is_dir() and not d.is_symlink() and VERSION_RE.match(d.name)),
        key=lambda d: _version_key(d.name),
    )
    done: List[str] = []
    gone: List[str] = []
    left = len(dirs)
    for d in dirs:  # de la más antigua a la más reciente; si un borrado falla se sigue con la siguiente
        if left <= keep:
            break
        if d.name in protected or d.resolve().parent != base:
            continue
        keys = cloud_keys(game, d.name, d)
        try:
            shutil.rmtree(d)
        except OSError as e:
            log(f"no se pudo eliminar la versión {d.name}: {e}")
            continue
        done.append(d.name)
        gone += keys
        left -= 1
    cloud_queue.delete(data_dir, gone)
    if done:
        log(f"poda (máx. {keep}): eliminadas {len(done)} versiones antiguas: {', '.join(done)}")
    if left > keep:
        log(f"poda (máx. {keep}): no se alcanzó el límite, quedan {left} versiones")
    return done


def _new_version_dir(data_dir: Path, game: str, create: bool = True) -> Path:
    base = Path(data_dir) / "versions" / game
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    # El nombre nuevo debe ordenar DESPUÉS de todas las existentes: si la poda borró `stamp` pero quedan
    # `stamp-1`... (mismo segundo), reutilizarlo lo dejaría como la más antigua (y protegida de la poda).
    last = max(
        (_version_key(x.name) for x in base.iterdir() if x.is_dir() and VERSION_RE.match(x.name)),
        default=None,
    )
    i = 0
    if last and last[0] >= stamp:
        stamp, i = last[0], last[1] + 1
    d = base / (stamp if i == 0 else f"{stamp}-{i}")
    while d.exists():
        i += 1
        d = base / f"{stamp}-{i}"
    if create:  # sin crear: el llamador renombra ahí un temporal (en Windows os.rename no pisa un directorio)
        d.mkdir()
    return d


def _replace_dir(src: Path, dst: Path, move: bool = False):
    """Sustituye dst por copia de src de forma casi atómica. Con move=True mueve src (mismo sistema de ficheros)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    new = dst.with_name(dst.name + ".new")
    old = dst.with_name(dst.name + ".old")
    for t in (new, old):
        if t.exists():
            shutil.rmtree(t)
    if move:
        os.rename(src, new)
    else:
        shutil.copytree(src, new)
    if dst.exists():
        os.rename(dst, old)
    os.rename(new, dst)
    if old.exists():
        shutil.rmtree(old)
