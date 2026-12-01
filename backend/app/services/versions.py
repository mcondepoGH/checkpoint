"""Versiones (copias) de los saves de un juego: listado, límite y restauración. Sin FastAPI."""

import logging

from app.shared.config.models import Config
from app.core import settings
from app.core.errors import ApiError, describe_code
from app.shared.sync import locking
from app.shared.sync.engine import (
    SyncAbort,
    count_versions,
    current_state,
    latest_version,
    list_versions,
    restore_version,
)
from app.shared.sync.versions import prune_versions

api_log = logging.getLogger("checkpoint.api")  # DEBUG: detalle por endpoint (sin secretos)


def versions_of(cfg: Config, game: str):
    """Versiones del juego (`game` ya es el id interno)."""
    res = list_versions(settings.DATA_DIR, game, {k: d.name for k, d in cfg.devices.items()})
    api_log.debug("versions: juego=%s entradas=%d", game, len(res) if hasattr(res, "__len__") else -1)
    return res


def limit_of(cfg: Config, game: str) -> dict:
    out = {
        "max": cfg.versions_limit(game),
        "count": count_versions(settings.DATA_DIR, game),
        "override": cfg.games[game].keep_versions is not None,
        "latest": latest_version(settings.DATA_DIR, game),  # cambia con cada versión nueva aunque `count` no (rotación)
        "current": current_state(settings.DATA_DIR, game),  # estado actual del hub (solo stat) o None si no hay datos
    }
    api_log.debug("versions limit: juego=%s %s", game, out)
    return out


def prune_all(cfg: Config) -> None:
    """Poda cada juego a su límite vigente (0 = sin límite). Se llama tras guardar la config: bajar `max_versions` o
    `keep_versions` aplica ya, sin esperar a una sincronización. Con el lock de cada juego; si está ocupado se omite
    (la próxima sincronización lo poda)."""
    for game in cfg.games:
        keep = cfg.versions_limit(game)
        if keep <= 0:
            continue
        try:
            handle = locking.acquire(settings.DATA_DIR / "locks" / f"{game}.lock")
        except locking.LockBusy:
            api_log.debug("poda tras guardar la config: juego=%s ocupado, se omite", game)
            continue
        try:
            prune_versions(settings.DATA_DIR, game, keep, api_log.info)
        finally:
            handle.release()


def restore(cfg: Config, game: str, body: dict) -> dict:
    """Restaura la versión `body["version"]` en `body["source"]`. 400 `err.main.restore_failed` si el motor aborta."""
    try:
        res = restore_version(cfg, game, str(body.get("version", "")), str(body.get("source", "")), settings.DATA_DIR)
    except SyncAbort as e:
        api_log.debug(
            "restaurar versión: juego=%s versión=%r origen=%r falló código=%s",
            game,
            body.get("version"),
            body.get("source"),
            e.code,
        )
        raise ApiError(400, "err.main.restore_failed", cause=e.body()) from e
    api_log.debug(
        "restaurar versión: juego=%s versión=%r origen=%r correcto", game, body.get("version"), body.get("source")
    )
    return {"ok": True, "message": describe_code(res["code"], res["params"]), **res}
