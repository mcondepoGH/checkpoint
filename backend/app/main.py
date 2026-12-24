"""API FastAPI. Motivo de FastAPI: pydantic ya valida la config y SSE/streaming vienen incluidos.

Solo monta la app: estado compartido (`context.AppContext`), middleware, routers de cada módulo (`modules/<módulo>/router.py`),
documentación (`shared/api/docs`, con los tags de cada módulo) y SPA (`spa.py`). Puntos de entrada estables: `app.main:app_factory` y `app.cli`."""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.shared.api import docs
from app.shared.api.auth import Auth
from app.shared.api.deps import require
from app.shared.api.middleware import RequestDebugLog
from app import spa
from app.modules.updates import router as updates_router
from app.modules.versions import router as versions
from app.modules.devices import router as devices
from app.modules.orphans import router as orphans
from app.modules.config import router as config
from app.modules.games import docs as games_docs
from app.modules.games import router as games
from app.modules.system import router as system
from app.modules.deck import router as deck
from app.modules.pairing import docs as pairing_docs
from app.modules.pairing import router as pairing
from app.modules.steam import docs as steam_docs
from app.modules.steam import router as steam
from app.modules.hook import docs as hook_docs
from app.modules.hook import router as hook
from app.modules.cloud import router as cloud
from app.modules.notifications import router as notifications
from app.modules.notifications import service as notifications_service
from app.modules.sync import router as sync
from app.modules.session import profile
from app.modules.session import router as session
from app.core import bootstrap, updates
from app.context import AppContext
from app.modules.devices.service import prune_device_keys
from app.shared.users import avatar, history

api_log = logging.getLogger(
    "checkpoint.api"
)  # DEBUG: una línea por petición /api y detalle por endpoint (sin secretos)


def create_app(auth: Optional[Auth] = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app):
        await run_in_threadpool(avatar.migrate_legacy, ctx.auth.user)
        await run_in_threadpool(
            prune_device_keys, ctx.store, ctx.auth.user
        )  # keys de dispositivos borrados con la config editada a mano
        await run_in_threadpool(ctx.hooks.purge_staging)  # staging abandonado de antes del arranque
        await run_in_threadpool(ctx.cloud.start)
        await run_in_threadpool(ctx.recovery.start)
        task = asyncio.create_task(ctx.scheduler.loop())
        try:
            yield
        finally:
            task.cancel()
            await ctx.watcher.cancel_all()
            await run_in_threadpool(ctx.recovery.stop)
            await run_in_threadpool(ctx.cloud.stop)

    # La documentación (/api/docs, /api/openapi.json) la monta `docs.install` con la dependencia de sesión.
    app = FastAPI(
        title=docs.TITLE,
        version=updates.installed_version(),
        description=docs.DESCRIPTION,
        openapi_tags=[
            {"name": hook_docs.TAG, "description": hook_docs.TAG_DESCRIPTION},
            {"name": games_docs.GAMES_TAG, "description": games_docs.GAMES_TAG_DESCRIPTION},
            {"name": pairing_docs.PAIRING_TAG, "description": pairing_docs.PAIRING_TAG_DESCRIPTION},
            {
                "name": pairing_docs.PAIRING_SESSION_TAG,
                "description": pairing_docs.PAIRING_SESSION_TAG_DESCRIPTION,
            },
            {"name": steam_docs.STEAM_TAG, "description": steam_docs.STEAM_TAG_DESCRIPTION},
            {"name": steam_docs.STEAM_SESSION_TAG, "description": steam_docs.STEAM_SESSION_TAG_DESCRIPTION},
        ],
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(RequestDebugLog, logger=api_log)
    if auth is None:
        auth = Auth.from_env()
    ctx = AppContext(auth)
    # `shared` no importa `modules`: el enganche historial -> avisos se hace aquí. Idempotente (varias apps en tests).
    history.add_listener(notifications_service.notify_entry)
    app.state.ctx = ctx
    app.state.watcher = ctx.watcher
    for router in (
        session.router,
        profile.router,
        config.router,
        devices.router,
        updates_router.router,
        system.router,
        sync.router,
        notifications.router,
        cloud.router,
        versions.router,
        orphans.router,
        hook.router,
        games.router,
        deck.router,
        pairing.public,
        pairing.session,
        steam.device,
        steam.session,
    ):
        app.include_router(router)
    # Documentación OpenAPI (solo la API de la API key; con sesión). Antes del catch-all SPA.
    docs.install(app, require)
    app.include_router(spa.router)  # catch-all: siempre el último
    return app


def app_factory():
    bootstrap.startup()
    return create_app()
