"""Validación de rutas. La ruta de la carpeta del juego y el manifiesto que da el hub son DATOS NO CONFIABLES.

- `validate_game_path` (Linux): absoluta, sin `..`, sin NUL; nunca el directorio personal ni un padre suyo, carpetas del
  sistema, carpetas de usuario como `~/.config` (sí sus subcarpetas) ni las carpetas protegidas (p. ej. la config del
  cliente); la carpeta del juego no puede ser un enlace simbólico ni apuntar a una carpeta prohibida.
- `validate_rel` y `parse_hub_manifest`: cada ruta relativa del manifiesto del hub se valida ANTES de escribir nada.
- `validate_windows_game_path`: lo mismo para rutas de Windows (`C:/...` o con barras invertidas). Es puro texto (sin
  tocar el disco ni `pathlib`): funciona y se prueba en cualquier sistema. Solo letra de unidad; UNC y los prefijos
  de dispositivo (`//?/`, `//./`) se rechazan.
- `validate_for_platform`: único punto que elige el validador según la plataforma (`sys.platform`, o la que se le pase
  en las pruebas). En Windows aplica `validate_windows_game_path` con el perfil del usuario y las carpetas protegidas,
  y además, si la ruta existe, rechaza enlaces simbólicos y uniones (junctions) y vuelve a validar la ruta real
  (así un enlace o un nombre corto 8.3 no esquivan las carpetas del sistema). `under_for_platform`: contención de
  rutas con la misma regla (en Windows sin distinguir mayúsculas ni `\\`/`/`).
"""

import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Set

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_REL = 1024
MAX_COMPONENT = 255

SYSTEM_EXACT = {
    "/", "/home", "/run", "/usr", "/etc", "/var", "/tmp", "/opt", "/boot", "/dev", "/proc", "/sys", "/bin", "/sbin",
    "/lib", "/lib64", "/root", "/mnt", "/media", "/srv", "/run/media",
}  # fmt: skip
SYSTEM_TREES = ("/usr", "/etc", "/boot", "/dev", "/proc", "/sys", "/bin", "/sbin", "/lib", "/lib64")
HOME_KEEP = (  # carpetas del usuario que nunca pueden ser (ni contener) la carpeta de un juego; sus subcarpetas sí
    ".local", ".local/share", ".config", ".var", ".var/app", ".steam", ".cache",
)  # fmt: skip


class PathNotAllowed(ValueError):
    """La ruta del hub no es aceptable («ruta no permitida»)."""


class BadManifest(ValueError):
    """El manifiesto del hub no es válido o no es seguro."""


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


def validate_game_path(raw: Any, home: Path, protected: Sequence[Path] = ()) -> Path:
    """Ruta real (resuelta) de la carpeta del juego, o PathNotAllowed. No crea nada."""
    p = _clean(raw)
    homes = {str(home), os.path.realpath(home)}
    keep_around = [f"{h}/{k}" for h in homes for k in HOME_KEEP]
    keep_inside = [str(x) for x in protected] + [os.path.realpath(x) for x in protected]
    if _forbidden(p, homes, keep_inside, keep_around):
        raise PathNotAllowed("carpeta protegida")
    if os.path.islink(p):
        raise PathNotAllowed("enlace simbólico")
    real = os.path.realpath(p)
    if real != p and _forbidden(real, homes, keep_inside, keep_around):
        raise PathNotAllowed("la ruta real es una carpeta protegida")
    return Path(real)


WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):/")
WIN_BAD_CHARS = set('<>:"|?*')
WIN_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
WIN_SYSTEM_EXACT = {"", "windows", "program files", "program files (x86)", "programdata", "users", "$recycle.bin",
                    "system volume information", "recovery", "boot", "documents and settings"}  # fmt: skip
WIN_SYSTEM_TREES = {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
                    "system volume information", "recovery", "boot"}  # fmt: skip
WIN_HOME_KEEP = ("appdata", "appdata/local", "appdata/roaming", "appdata/locallow")  # el perfil y estas, nunca


def _win_clean(raw: Any) -> str:
    """Ruta absoluta normalizada (`X:/a/b`, unidad en mayúscula, sin `.` ni `//`) o PathNotAllowed."""
    if not isinstance(raw, str) or not raw or len(raw) > MAX_REL or any(ord(c) < 32 for c in raw):
        raise PathNotAllowed("no absoluta")
    r = raw.replace("\\", "/")
    if r.startswith("//"):  # UNC, `\\?\` y `\\.\`
        raise PathNotAllowed("UNC o prefijo de dispositivo")
    m = WIN_DRIVE_RE.match(r)
    if not m:
        raise PathNotAllowed("no absoluta")
    parts = [p for p in r[3:].split("/") if p not in ("", ".")]
    for p in parts:
        if p == "..":
            raise PathNotAllowed("con `..`")
        if WIN_BAD_CHARS & set(p) or p[-1] in ". " or p.split(".")[0].rstrip(" ").lower() in WIN_RESERVED:
            raise PathNotAllowed("nombre no válido en Windows")
    return m.group(1).upper() + ":/" + "/".join(parts)


def _win_under(p: str, base: str) -> bool:
    return p == base or p.startswith(base + "/")


def validate_windows_game_path(raw: Any, home: Any = None, protected: Sequence[Any] = ()) -> str:
    """Ruta normalizada (`C:/…`) de la carpeta de un juego en Windows, o PathNotAllowed.

    `home`: perfil del usuario (`C:\\Users\\Ana`); ni él, ni sus padres, ni `AppData`, `AppData/Local`, `AppData/Roaming`
    o `AppData/LocalLow`. `protected`: ni ellas, ni sus padres, ni lo de dentro. Sin distinguir mayúsculas. No toca el disco.
    """
    p = _win_clean(raw)
    low = p.lower()
    rest = low[3:]  # sin `x:/`
    if rest in WIN_SYSTEM_EXACT or rest.split("/")[0] in WIN_SYSTEM_TREES:
        raise PathNotAllowed("carpeta protegida")
    keep_around = []
    if home:
        h = _win_clean(home).lower()
        keep_around = [h] + [f"{h}/{k}" for k in WIN_HOME_KEEP]
    for item in keep_around:
        if _win_under(item, low):
            raise PathNotAllowed("carpeta protegida")
    for x in protected:
        item = _win_clean(x).lower()
        if _win_under(item, low) or _win_under(low, item):
            raise PathNotAllowed("carpeta protegida")
    return p


_win_realpath = os.path.realpath  # ganchos de las pruebas (en Linux no hay rutas de Windows reales)
_win_islink = os.path.islink


def _win_isjunction(p: str) -> bool:
    f = getattr(os.path, "isjunction", None)  # Python 3.12+
    return bool(f and f(p))


def _is_windows(platform: Any) -> bool:
    return (sys.platform if platform is None else platform) == "win32"


def _win_real(p: str) -> str:
    r = str(_win_realpath(p))
    if r.startswith("\\\\?\\") and WIN_DRIVE_RE.match(r[4:].replace("\\", "/")):
        r = r[4:]  # `\\?\C:\...` que devuelve realpath: es la misma ruta con unidad
    return r


def validate_for_platform(raw: Any, home: Path, protected: Sequence[Path] = (), platform: Any = None) -> Path:
    """Ruta de la carpeta del juego validada con las reglas de la plataforma (`platform` solo en pruebas), o
    PathNotAllowed. En Linux, `validate_game_path`; en Windows, ver el docstring del módulo."""
    if not _is_windows(platform):
        return validate_game_path(raw, home, protected)
    p = validate_windows_game_path(raw, str(home), [str(x) for x in protected])
    if _win_islink(p) or _win_isjunction(p):
        raise PathNotAllowed("enlace simbólico")
    real = _win_real(p)
    if real.replace("\\", "/").lower() != p.lower():  # la ruta real difiere: se valida otra vez con el perfil real
        homes = {str(home), _win_real(str(home))}
        prot = [str(x) for x in protected] + [_win_real(str(x)) for x in protected]
        for h in homes:
            validate_windows_game_path(real, h, prot)
        p = _win_clean(real)
    return Path(p)


def under_for_platform(p: str, base: str, platform: Any = None) -> bool:
    """¿`p` es `base` o está dentro? En Windows sin distinguir mayúsculas ni el tipo de barra; ruta no válida: False."""
    if not _is_windows(platform):
        return under(p, base)
    try:
        return _win_under(_win_clean(p).lower(), _win_clean(base).lower())
    except PathNotAllowed:
        return False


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


def parse_hub_manifest(raw: Any, max_files: int, max_file_bytes: int) -> List[Dict[str, Any]]:
    """Entradas normalizadas {path, sha256, size, mtime} o BadManifest. Sin duplicados ni choques fichero/carpeta."""
    if not isinstance(raw, list) or not raw:
        raise BadManifest("vacío")
    if len(raw) > max_files:
        raise BadManifest("demasiados ficheros")
    out, seen, dirs = [], set(), set()
    for e in raw:
        if not isinstance(e, dict):
            raise BadManifest("entrada")
        rel = validate_rel(e.get("path"))
        sha, size, mtime = e.get("sha256"), e.get("size"), e.get("mtime")
        sha = sha.lower() if isinstance(sha, str) else ""
        if not SHA_RE.match(sha):
            raise BadManifest("sha256")
        if not (isinstance(size, int) and not isinstance(size, bool) and 0 <= size <= max_file_bytes):
            raise BadManifest("tamaño")
        if not (isinstance(mtime, (int, float)) and not isinstance(mtime, bool) and 0 <= mtime < 2**40):
            raise BadManifest("mtime")
        if rel in seen:
            raise BadManifest("repetida")
        seen.add(rel)
        parts = rel.split("/")
        dirs.update("/".join(parts[:i]) for i in range(1, len(parts)))
        out.append({"path": rel, "sha256": sha, "size": size, "mtime": int(mtime)})
    if seen & dirs:
        raise BadManifest("fichero y carpeta con el mismo nombre")
    return out
