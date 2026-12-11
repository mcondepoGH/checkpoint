"""Validación de rutas. La ruta de la carpeta del juego y el manifiesto que da el hub son DATOS NO CONFIABLES.

- Linux: `checkpoint_core.paths.validate_game_path` (fuente única, compartida con el plugin de la Deck); aquí solo se
  usa desde `validate_for_platform`. El manifiesto del hub (`validate_rel`, `parse_hub_manifest`) vive en
  `checkpoint_core.manifest`.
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
from typing import Any, Sequence

from checkpoint_core.paths import MAX_REL, PathNotAllowed, under, validate_game_path

WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):/")
WIN_BAD_CHARS = set('<>:"|?*')
WIN_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
WIN_SYSTEM_EXACT = {"", "windows", "program files", "program files (x86)", "programdata", "users", "$recycle.bin",
                    "system volume information", "recovery", "boot", "documents and settings"}  # fmt: skip
WIN_SYSTEM_TREES = {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
                    "system volume information", "recovery", "boot"}  # fmt: skip
# el perfil y estas, nunca (ni sus padres): AppData y las carpetas personales; sus subcarpetas sí
WIN_HOME_KEEP = ("appdata", "appdata/local", "appdata/roaming", "appdata/locallow", "documents", "desktop",
                 "downloads", "music", "pictures", "videos", "saved games")  # fmt: skip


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

    `home`: perfil del usuario (`C:\\Users\\Ana`); ni él, ni sus padres, ni `AppData`, `AppData/Local`, `AppData/Roaming`,
    `AppData/LocalLow`, `Documents`, `Desktop`, `Downloads`, `Music`, `Pictures`, `Videos` o `Saved Games` (sí sus
    subcarpetas). `protected`: ni ellas, ni sus padres, ni lo de dentro. Sin distinguir mayúsculas. No toca el disco.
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
