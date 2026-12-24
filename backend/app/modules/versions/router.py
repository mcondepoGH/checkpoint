"""Versiones (copias) de los saves de un juego."""

from fastapi import Depends, Request
from fastapi.concurrency import run_in_threadpool

from app.modules.versions import service as versions_svc
from app.context import AppContext
from app.shared.api.deps import body_json, get_ctx, internal_router

router = internal_router()


@router.get("/api/versions/{game}")
def versions(game: str, ctx: AppContext = Depends(get_ctx)):
    cfg = ctx.cfg()
    game = ctx.game_id(game)
    return versions_svc.versions_of(cfg, game)


@router.get("/api/versions/{game}/limit")
def versions_limit(game: str, ctx: AppContext = Depends(get_ctx)):
    cfg = ctx.cfg()
    game = ctx.game_id(game)
    return versions_svc.limit_of(cfg, game)


@router.post("/api/versions/{game}/restore")
async def restore(game: str, request: Request, ctx: AppContext = Depends(get_ctx)):
    body = await body_json(request)
    cfg = ctx.cfg()
    return await run_in_threadpool(versions_svc.restore, cfg, game, body)  # puede esperar el lock del juego


@router.delete("/api/versions/{game}/{version}")
def delete_version(game: str, version: str, ctx: AppContext = Depends(get_ctx)):
    """Mueve la versión a la papelera (no borra: se recupera desde Ajustes generales › Papelera)."""
    cfg = ctx.cfg()
    game = ctx.game_id(game)
    return versions_svc.to_trash(cfg, game, version)
