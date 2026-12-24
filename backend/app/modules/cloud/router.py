"""API de «Copias en la nube» (solo con sesión). Las claves entran, pero nunca salen de la API ni van a logs."""

import logging
from typing import Optional

from fastapi import Depends, Request
from starlette.concurrency import run_in_threadpool

from app.context import AppContext
from app.core.errors import ApiError
from app.modules.cloud import service
from app.shared.api.deps import body_json, get_ctx, internal_router
from app.shared.cloud.client import CloudError
from app.shared.cloud.settings import SettingsError

api_log = logging.getLogger("checkpoint.api")
router = internal_router()

_STATUS = {"err.cloud.body_invalid": 400, "err.cloud.not_configured": 409, "err.cloud.recover_busy": 409}


async def _run(fn, *args):
    """En un hilo: la prueba toca la red y el fichero, sin bloquear el event loop."""
    try:
        return await run_in_threadpool(fn, *args)
    except CloudError as e:
        api_log.debug("nube: %s", e.code)
        raise ApiError(_STATUS.get(e.code, 422), e.code, **e.params) from None
    except SettingsError as e:
        api_log.warning("nube: no se puede leer o escribir cloud.json (%s)", e)
        raise ApiError(500, "err.cloud.settings_unreadable") from None


async def _state(ctx: AppContext, fn, *args) -> dict:
    """Lo que devuelve `fn`, que es el estado, con el de la recuperación."""
    return {**await _run(fn, ctx.cloud, *args), "recovery": ctx.recovery.state()}


@router.get("/api/cloud")
async def get_cloud(ctx: AppContext = Depends(get_ctx)):
    return await _state(ctx, service.public_state)


@router.post("/api/cloud/test")
async def test_cloud(request: Request):
    await _run(service.test_connection, await body_json(request))
    return {"ok": True}


@router.put("/api/cloud/connection")
async def put_connection(request: Request, ctx: AppContext = Depends(get_ctx)):
    return await _state(ctx, service.save_connection, await body_json(request))


@router.put("/api/cloud/enabled")
async def put_enabled(request: Request, ctx: AppContext = Depends(get_ctx)):
    return await _state(ctx, service.set_enabled, await body_json(request))


@router.put("/api/cloud/on-delete")
async def put_on_delete(request: Request, ctx: AppContext = Depends(get_ctx)):
    return await _state(ctx, service.set_on_delete, await body_json(request))


@router.post("/api/cloud/retry")
async def retry_cloud(ctx: AppContext = Depends(get_ctx)):
    return await _state(ctx, service.retry)


@router.get("/api/cloud/recovery")
async def recovery_plan(hub: Optional[str] = None, ctx: AppContext = Depends(get_ctx)):
    return await _run(lambda: ctx.recovery.plan(ctx.cfg(), hub))


@router.post("/api/cloud/recovery")
async def recover(request: Request, ctx: AppContext = Depends(get_ctx)):
    body = await body_json(request)
    await _run(lambda: ctx.recovery.run(ctx.cfg(), body))
    return await _state(ctx, service.public_state)
