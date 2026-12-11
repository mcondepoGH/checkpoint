"""Validación de la carpeta de un juego (POSIX). La ruta que da el hub es un DATO NO CONFIABLE.

- `validate_game_path`: absoluta, sin `..`, sin NUL; nunca el directorio personal ni un padre suyo, carpetas del
  sistema, carpetas de usuario como `~/.config`, `~/Documents` y las de `user-dirs.dirs` (sí sus subcarpetas), las
  rutas de `keep_around` (sí sus subcarpetas; p. ej. las raíces y bibliotecas de Steam que pasa el plugin) ni las
  carpetas protegidas (ni lo de dentro); la carpeta del juego no puede ser un enlace simbólico y su ruta real se vuelve
  a validar.
- `validate_rel`: ruta relativa de un fichero del manifiesto del hub, validada ANTES de escribir nada.
"""

import os
import re
from pathlib import Path
from typing import Any, List, Sequence, Set

from checkpoint_core.manifest import BadManifest

MAX_REL = 1024
MAX_COMPONENT = 255

SYSTEM_EXACT = {
    "/", "/home", "/run", "/usr", "/etc", "/var", "/tmp", "/opt", "/boot", "/dev", "/proc", "/sys", "/bin", "/sbin",
    "/lib", "/lib64", "/root", "/mnt", "/media", "/srv", "/run/media",
}  # fmt: skip
SYSTEM_TREES = ("/usr", "/etc", "/boot", "/dev", "/proc", "/sys", "/bin", "/sbin", "/lib", "/lib64")
HOME_KEEP = (  # carpetas del usuario que nunca pueden ser (ni contener) la carpeta de un juego; sus subcarpetas sí
    ".local", ".local/share", ".config", ".var", ".var/app", ".steam", ".cache", "homebrew",
    "Documents", "Desktop", "Downloads", "Music", "Pictures", "Videos", "Templates", "Public",  # XDG en inglés
)  # fmt: skip
# shortcut: solo comillas dobles y sin escapes \" (lo que escribe xdg-user-dirs-update); ampliar si aparece otro formato
_XDG_LINE = re.compile(r'^\s*XDG_[A-Z_]+_DIR\s*=\s*"([^"]*)"')


def _xdg_user_dirs(home: str) -> List[str]:
    """Carpetas de `<home>/.config/user-dirs.dirs` dentro del home (sin el propio home); [] si falta o no se lee."""
    try:
        with open(os.path.join(home, ".config", "user-dirs.dirs"), encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        m = _XDG_LINE.match(line)
        if not m:
            continue
        v = m.group(1)
        v = home + v[5:] if v == "$HOME" or v.startswith("$HOME/") else v
        if "\0" in v or not v.startswith("/"):
            continue
        v = os.path.normpath(v)
        if v != home and v.startswith(home.rstrip("/") + "/"):
            out.append(v)
    return out


class PathNotAllowed(ValueError):
    """La ruta del hub no es aceptable («ruta no permitida»)."""


def under(p: str, base: str) -> bool:
    return p == base or p.startswith(base.rstrip("/") + "/")


def _clean(raw: Any) -> str:
    if not isinstance(raw, str) or not raw or "\0" in raw or not raw.startswith("/"):
        raise PathNotAllowed("no absoluta")
    parts = raw.split("/")
    if ".." in parts:
        raise PathNotAllowed("con `..`")
    return "/" + "/".join(p for p in parts if p not in ("", "."))


def _forbidden(p: str, homes: Set[str], keep_inside: List[str], keep_around: List[str]) -> bool:
    """`keep_inside`: ni ellas, ni padres, ni lo de dentro. `keep_around`: ni ellas ni sus padres."""
    if p in SYSTEM_EXACT or any(under(p, t) for t in SYSTEM_TREES):
        return True
    if os.path.dirname(p) == "/home":  # el directorio personal de cualquier usuario
        return True
    for item in homes | set(keep_around):
        if under(item, p):
            return True
    for item in keep_inside:
        if under(item, p) or under(p, item):
            return True
    return False


def validate_game_path(raw: Any, home: Path, protected: Sequence[Path] = (), keep_around: Sequence[Path] = ()) -> Path:
    """Ruta real (resuelta) de la carpeta del juego, o PathNotAllowed. No crea nada.

    `protected`: ni ellas, ni sus padres, ni lo de dentro. `keep_around`: ni ellas ni sus padres (sí lo de dentro)."""
    p = _clean(raw)
    homes = {str(home), os.path.realpath(home)}
    around = [f"{h}/{k}" for h in homes for k in HOME_KEEP]
    around += [d for h in homes for d in _xdg_user_dirs(h)]
    around += [os.path.realpath(x) for x in around]  # destino de enlaces simbólicos (~/Documents -> /data/Docs)
    around += [str(x) for x in keep_around] + [os.path.realpath(x) for x in keep_around]
    keep_inside = [str(x) for x in protected] + [os.path.realpath(x) for x in protected]
    if _forbidden(p, homes, keep_inside, around):
        raise PathNotAllowed("carpeta protegida")
    if os.path.islink(p):
        raise PathNotAllowed("enlace simbólico")
    real = os.path.realpath(p)
    if real != p and _forbidden(real, homes, keep_inside, around):
        raise PathNotAllowed("la ruta real es una carpeta protegida")
    return Path(real)


def validate_rel(rel: Any) -> str:
    """Ruta relativa segura de un fichero del manifiesto del hub (`\\` -> `/`), o BadManifest."""
    if not isinstance(rel, str) or not rel or "\0" in rel or len(rel) > MAX_REL:
        raise BadManifest("ruta inválida")
    r = rel.replace("\\", "/")
    parts = r.split("/")
    if (
        r.startswith("/")
        or any(x in ("", ".", "..") for x in parts)
        or any(len(x.encode()) > MAX_COMPONENT for x in parts)
    ):
        raise BadManifest("ruta inválida")
    return r
