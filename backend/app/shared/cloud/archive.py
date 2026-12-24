"""Zip de una copia (una carpeta de partidas) para la nube, y su extracción segura.

Dentro: `files/<ruta>` y `manifest.json` con la fecha exacta (ns), el tamaño y el sha256 de cada fichero. Los enlaces
no se siguen ni se guardan, igual que en la sincronización; las carpetas vacías tampoco. `extract` no se fía de nada:
el zip viene de fuera."""

import hashlib
import json
import os
import re
import shutil
import stat
import time
import zipfile
import zlib
from pathlib import Path
from typing import Iterator, Optional, Tuple

from app.shared.sync.fingerprint import ManifestError, fingerprint_from_manifest

FORMAT = 1
MANIFEST = "manifest.json"
_PREFIX = "files/"
_MAX_MANIFEST = 64 << 20
_CHUNK = 1 << 20
# Lo que Windows no admite o cambia al crear el fichero («a.» acaba siendo «a»; «nul» no es un fichero)
_WINDOWS_BAD = re.compile(r'[<>:"|?*\x00-\x1f]|[. ]$|^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)', re.IGNORECASE)


class ArchiveError(Exception):
    """No se puede comprimir, o el zip no es una copia válida."""


def _files(root: Path) -> Iterator[Tuple[str, Path, os.stat_result]]:
    """(ruta relativa, fichero, stat) de los ficheros normales de `root`. Un error de lectura se propaga: una copia a
    medias no puede pasar por completa."""
    pending = [("", Path(root))]
    while pending:
        prefix, folder = pending.pop()
        with os.scandir(folder) as entries:
            found = list(entries)
        for e in found:
            if e.is_symlink() or e.is_junction():
                continue
            if e.is_dir(follow_symlinks=False):
                pending.append((f"{prefix}{e.name}/", Path(e.path)))
            elif e.is_file(follow_symlinks=False):
                yield prefix + e.name, Path(e.path), os.stat(e.path, follow_symlinks=False)


def total_size(root: Path) -> int:
    return sum(st.st_size for _, _, st in _files(root))


def signature(root: Path) -> Optional[str]:
    """Huella barata (nombres, tamaños y fechas, sin leer contenido); None si no hay ningún fichero."""
    if not Path(root).is_dir():
        return None
    lines = sorted(f"{rel}\0{st.st_size}\0{st.st_mtime_ns}" for rel, _, st in _files(root))
    return hashlib.sha256("\n".join(lines).encode("utf-8", "surrogatepass")).hexdigest() if lines else None


def copy_tree(src: Path, dst: Path) -> None:
    """Copia los ficheros normales de `src` en `dst`, que no existe todavía, con sus fechas."""
    dst.mkdir(parents=True)
    for rel, path, _ in _files(src):
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target, follow_symlinks=False)


def _check_path(rel) -> str:
    """Ruta relativa que se queda dentro de la carpeta en cualquier sistema; si no, ArchiveError."""
    if not isinstance(rel, str) or "\\" in rel or "\0" in rel or re.match(r"[A-Za-z]:", rel):
        raise ArchiveError("ruta no válida")
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ArchiveError("ruta no válida")
    if os.name == "nt" and any(_WINDOWS_BAD.search(p) for p in parts):
        raise ArchiveError("ruta no válida en Windows")
    return rel


def pack(src: Path, target: Path) -> str:
    """Comprime `src` en `target` y devuelve la huella del contenido: la misma de la sincronización."""
    files = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, path, st in sorted(_files(src)):
            _check_path(rel)  # lo que no se podría extraer se dice ahora, no el día que haga falta
            date = min(max(time.localtime(max(st.st_mtime, 0))[:6], (1980, 1, 1, 0, 0, 0)), (2107, 12, 31, 23, 59, 58))
            info = zipfile.ZipInfo(_PREFIX + rel, date)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (stat.S_IFREG | 0o600) << 16
            info.file_size = st.st_size  # con él, zipfile decide si la entrada necesita zip64
            digest, size = hashlib.sha256(), 0
            try:
                with open(path, "rb") as f, z.open(info, "w") as out:
                    while chunk := f.read(_CHUNK):
                        digest.update(chunk)
                        size += len(chunk)
                        out.write(chunk)
            except UnicodeEncodeError:
                raise ArchiveError("nombre que no es Unicode") from None
            files.append({"path": rel, "size": size, "sha256": digest.hexdigest(), "mtime_ns": st.st_mtime_ns})
        digest = _digest(files)
        z.writestr(MANIFEST, json.dumps({"format": FORMAT, "hash": digest, "files": files}, ensure_ascii=False))
    return digest


def _digest(files) -> str:
    try:
        return fingerprint_from_manifest({**f, "mtime": 0} for f in files).hash or ""
    except ManifestError:
        raise ArchiveError("manifiesto no válido") from None


def _manifest(z: zipfile.ZipFile) -> "dict[str, dict]":
    """Ficheros del manifiesto por ruta, ya validados y contrastados con las entradas del zip."""
    info = z.getinfo(MANIFEST)
    if info.file_size > _MAX_MANIFEST:
        raise ArchiveError("manifiesto demasiado grande")
    with z.open(info) as f:
        raw = f.read(_MAX_MANIFEST + 1)
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("files"), list):
        raise ArchiveError("formato desconocido")
    files = {}
    seen = set()
    for f in data["files"]:
        rel = _check_path(f["path"])
        if any(type(f[k]) is not int for k in ("size", "mtime_ns")) or f["size"] < 0:
            raise ArchiveError("manifiesto no válido")
        name = os.path.normcase(rel)  # en Windows «A» y «a» son el mismo fichero
        if name in seen:
            raise ArchiveError("fichero duplicado")
        seen.add(name)
        files[rel] = f
    _digest(data["files"])
    members = [i for i in z.infolist() if i.filename != MANIFEST]
    if len(members) != len(files) or len(z.infolist()) != len(members) + 1:
        raise ArchiveError("el contenido no es el del manifiesto")
    for i in members:
        # `orig_filename`: zipfile corta `filename` en el primer NUL y cambia los separadores en Windows
        rel = i.orig_filename.removeprefix(_PREFIX)
        kind = stat.S_IFMT(i.external_attr >> 16)
        if rel == i.orig_filename or rel not in files or files[rel]["size"] != i.file_size:
            raise ArchiveError("el contenido no es el del manifiesto")
        if kind not in (0, stat.S_IFREG) or i.flag_bits & 0x1:
            raise ArchiveError("enlace, fichero especial o cifrado")
    return files


def _write(z: zipfile.ZipFile, rel: str, item: dict, dest: Path) -> None:
    target = dest / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    digest, left = hashlib.sha256(), item["size"]
    with z.open(_PREFIX + rel) as f, open(target, "xb") as out:
        while chunk := f.read(_CHUNK):
            left -= len(chunk)
            if left < 0:
                raise ArchiveError("trae más de lo que declara")
            digest.update(chunk)
            out.write(chunk)
    if left or digest.hexdigest() != item["sha256"]:
        raise ArchiveError("contenido dañado")
    os.utime(target, ns=(item["mtime_ns"], item["mtime_ns"]))


def extract(source: Path, dest: Path) -> None:
    """Extrae en `dest`, que no debe existir, una copia hecha con `pack`. Comprueba rutas, tamaños, espacio libre y
    sha256; ante cualquier fallo borra `dest` y lanza ArchiveError."""
    dest = Path(dest)
    try:
        dest.mkdir(parents=True)
    except OSError as e:
        raise ArchiveError(f"no se puede crear la carpeta ({type(e).__name__})") from None
    try:
        with zipfile.ZipFile(source) as z:
            files = _manifest(z)
            if sum(f["size"] for f in files.values()) > shutil.disk_usage(dest).free:
                raise ArchiveError("no hay espacio libre")
            for rel, item in files.items():
                _write(z, rel, item, dest)
    except BaseException as e:
        shutil.rmtree(dest, ignore_errors=True)
        known = (zipfile.BadZipFile, zlib.error, OSError, EOFError, ValueError, KeyError, TypeError, AttributeError)
        if isinstance(e, (*known, OverflowError, RuntimeError, NotImplementedError)):
            raise ArchiveError(f"zip no válido ({type(e).__name__})") from None
        raise
