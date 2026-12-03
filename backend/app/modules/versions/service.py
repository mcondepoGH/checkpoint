"""Versiones (copias) de los saves de un juego: listado, límite y restauración. Sin FastAPI."""

import logging
import shutil
from datetime import datetime, timezone

from app.shared.config.models import Config
from app.core import settings
from app.core.errors import ApiError, describe_code
from app.shared.sync import locking, trash
from app.shared.sync.trash import TrashError
from app.shared.sync.engine import (
    SyncAbort,
    count_versions,
    current_state,
    latest_version,
    list_versions,
    restore_version,
)
from app.shared.sync.versions import VERSION_RE, prune_versions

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
        "trash_ttl_days": settings.TRASH_TTL_DAYS,  # días que la papelera guarda una versión eliminada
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


def _undo(data, entry, done) -> list:
    """Devuelve a su sitio lo ya movido (de atrás adelante). Devuelve las rutas que NO se pudieron devolver."""
    left = []
    for m in reversed(done):
        try:
            trash.restore_moves(data, entry, [(m["from"], m["to"])])
        except (OSError, TrashError):
            left.append(m["from"])
    return left


def to_trash(cfg: Config, game: str, version: str) -> dict:
    """Mueve la versión `version` (carpeta entera, con todos sus orígenes) a la papelera de datos. Devuelve
    `{ok, entry}` (`entry` = nombre de la entrada, `None` si la versión estaba vacía y solo se quitó la carpeta).
    El manifiesto es el de la papelera de Ajustes generales › Papelera (`kind` "version"): se ve ahí y se restaura a
    `data/versions/<juego>/<versión>/`. Errores `err.versions.*`: invalid 400, not_found 404, unsafe 400, busy 409,
    move_failed 500 (si algo falla, lo movido vuelve a su sitio)."""
    if not isinstance(version, str) or not VERSION_RE.match(version):
        raise ApiError(400, "err.versions.invalid")
    data = settings.DATA_DIR
    vroot = data / "versions"
    gdir = vroot / game
    vdir = gdir / version
    try:
        handle = locking.acquire(data / "locks" / f"{game}.lock")
    except locking.LockBusy:
        raise ApiError(409, "err.versions.busy") from None
    try:
        # Nada de enlaces simbólicos en el camino (data/versions, versions/<juego>, la versión) ni fuera de su sitio.
        if (
            any(p.is_symlink() for p in (data, vroot, gdir, vdir))
            or gdir.resolve().parent != vroot.resolve()
            or vroot.resolve().parent != data.resolve()
            or (vdir.exists() and not vdir.resolve().is_relative_to(gdir.resolve()))
        ):
            raise ApiError(400, "err.versions.unsafe")
        if not vdir.is_dir():
            raise ApiError(404, "err.versions.not_found")
        children = sorted(vdir.iterdir(), key=lambda p: p.name)
        if any(c.is_symlink() or not trash.plain_name(c.name) for c in children):
            raise ApiError(400, "err.versions.unsafe")
        if not children:
            vdir.rmdir()
            api_log.info("versión vacía eliminada: juego=%s", game)
            return {"ok": True, "entry": None}
        files, size, _ = trash.tree_stats(vdir)
        stamp = f"{version[:10]} {version[11:13]}:{version[13:15]}:{version[15:17]}"
        rels = [f"versions/{game}/{version}/{c.name}" for c in children]
        entry = trash.new_entry(data)
        done: list = []
        try:
            # Manifiesto ANTES de mover: si algo falla después, lo movido se puede restaurar desde la papelera.
            trash.write_manifest(
                entry,
                datetime.now(timezone.utc),
                [
                    {
                        "kind": "version",
                        "game": game,
                        "source": version,
                        "size": size,
                        "files": files,
                        "versions": 1,
                        "oldest": stamp,
                        "newest": stamp,
                        "moves": [{"from": r, "to": r} for r in rels],
                        "restored": False,
                    }
                ],
            )
            for rel in rels:
                done.append(trash.move_in(data, entry, rel, rel))
        except (OSError, TrashError) as e:
            left = _undo(data, entry, done)
            if left:  # no se pudo devolver todo: la entrada se queda (con su manifiesto) para restaurarla a mano
                api_log.warning(
                    "versión a la papelera: falló (%s) y no se pudo devolver %s; queda en la papelera (%s)",
                    e.__class__.__name__,
                    left,
                    entry.name,
                )
            else:
                api_log.warning("versión a la papelera: falló (%s); se ha deshecho", e.__class__.__name__)
                shutil.rmtree(entry, ignore_errors=True)  # solo quedan carpetas vacías y el manifiesto
            raise ApiError(500, "err.versions.move_failed") from None
        try:
            vdir.rmdir()  # sin dejar una carpeta de versión vacía que cuente para el límite
        except OSError as e:
            api_log.warning("versión a la papelera: no se pudo quitar la carpeta vacía (%s)", e.__class__.__name__)
    finally:
        handle.release()
    api_log.info("versión movida a la papelera: juego=%s versión=%s", game, version)
    return {"ok": True, "entry": entry.name}
