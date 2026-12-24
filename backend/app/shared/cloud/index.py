"""`<hub>/indice.json`: el nombre y el appid de Steam de cada juego y el nombre de cada dispositivo, para reconocer las
copias al recuperarlas en un hub vacío. Sin claves, direcciones, rutas ni usuarios."""

import json
from typing import Optional

from app.shared.config.models import Config

FILE = "indice.json"
FORMAT = 1


def build(
    cfg: Config,
    previous: Optional[dict],
    games: "set[str]",
    devices: "set[str]",
    others: "Optional[dict[str, str]]" = None,
) -> dict:
    """Índice de la configuración vigente, más lo que `previous` sabía de los juegos y dispositivos que ya no están en
    ella pero siguen teniendo copias (`games` y `devices`). `others`: nombres de dispositivos de
    otros hubs, para las copias recuperadas de ellos."""
    old = previous or {"games": {}, "devices": {}}
    return {
        "format": FORMAT,
        "games": {
            **{g: v for g, v in old["games"].items() if g in games},
            **{g: {"name": v.name, "steam_appid": v.steam_appid} for g, v in cfg.games.items()},
        },
        "devices": {
            **{d: {"name": name} for d, name in (others or {}).items() if d in devices},
            **{d: v for d, v in old["devices"].items() if d in devices},
            **{d: {"name": v.name} for d, v in cfg.devices.items()},
        },
    }


def dump(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")


def _is_text(value) -> bool:
    """¿Se puede escribir en UTF-8? JSON admite medio par suplente (`\\ud800`), que luego no se puede guardar ni enviar."""
    try:
        return isinstance(value, str) and value.encode("utf-8") is not None
    except UnicodeEncodeError:
        return False


def _named(items) -> dict:
    if not isinstance(items, dict):
        return {}
    return {k: v for k, v in items.items() if _is_text(k) and isinstance(v, dict) and _is_text(v.get("name"))}


def parse(raw: bytes) -> Optional[dict]:
    """Índice leído de disco o de la nube, solo con los campos conocidos; None si no es un índice."""
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return None
    games = {
        g: {"name": v["name"], "steam_appid": v["steam_appid"] if type(v.get("steam_appid")) is int else None}
        for g, v in _named(data.get("games")).items()
    }
    return {
        "format": FORMAT,
        "games": games,
        "devices": {d: {"name": v["name"]} for d, v in _named(data.get("devices")).items()},
    }
