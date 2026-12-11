"""Regla pura: ¿el entorno de un proceso es el de este juego? (Steam por appid, Lutris por prefijo de Wine)."""

import os
from typing import Mapping, Optional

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
