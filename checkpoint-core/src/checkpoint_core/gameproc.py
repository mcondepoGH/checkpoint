"""Regla pura: ¿el entorno de un proceso es el de este juego? (Steam por appid, Lutris por prefijo de Wine)."""

import os
import re
import sys
from typing import Any, Mapping, Optional

from checkpoint_core.paths import under

KEYS = ("SteamAppId", "SteamOverlayGameId", "GAME_NAME", "WINEPREFIX")


def norm_prefix(path: str) -> str:
    p = os.path.realpath(path)
    while p.endswith("/pfx") or (len(p) > 1 and p.endswith("/")):
        p = p[:-4] if p.endswith("/pfx") else p.rstrip("/")
    return p


def _num(raw: Optional[str]) -> Optional[int]:
    raw = (raw or "").strip()
    return int(raw) if raw.isdigit() and int(raw) > 0 else None


def steam_appid(env: Mapping[str, str]) -> Optional[int]:
    appid = _num(env.get("SteamAppId"))
    if appid:
        return appid
    gid = _num(env.get("SteamOverlayGameId"))
    # El GameID de 64 bits lleva el appid en los 32 bits bajos y tipo/mod arriba.
    return (gid & 0xFFFFFFFF) or None if gid else None


def is_game_env(env: Mapping[str, str], appid: Optional[int], save_path: Optional[str]) -> bool:
    effective = steam_appid(env)
    if appid and effective == appid:
        return True
    wine = env.get("WINEPREFIX") or ""
    if save_path and effective is None and env.get("GAME_NAME") and wine:
        return under(norm_prefix(save_path), norm_prefix(wine))
    return False


_REG_APPID = re.compile(r"^\s*RunningAppID\s+REG_DWORD\s+(0x[0-9a-f]+)\s*$", re.IGNORECASE | re.MULTILINE)


def parse_reg_appid(text: str) -> Optional[int]:
    """Appid de la salida de `reg query HKCU\\Software\\Valve\\Steam /v RunningAppID`; None si es 0x0 o no hay línea."""
    m = _REG_APPID.search(text.replace("\r", ""))
    return (int(m.group(1), 16) or None) if m else None


def running_appid(winreg_module: Any = None) -> Optional[int]:
    """Appid que Steam marca como en ejecución en Windows; None = ninguno o no se puede saber."""
    if winreg_module is None:
        if sys.platform != "win32":
            return None
        import winreg as winreg_module  # tarde: solo existe en Windows
    try:
        with winreg_module.OpenKey(winreg_module.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value = winreg_module.QueryValueEx(key, "RunningAppID")[0]
    except OSError:
        return None
    return value if isinstance(value, int) and value > 0 else None
