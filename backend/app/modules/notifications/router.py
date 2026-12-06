"""Ajustes de los avisos por webhook y envío de prueba (la URL nunca sale de la API: solo una versión enmascarada)."""

import logging

from fastapi import Request
from starlette.concurrency import run_in_threadpool

from app.core.errors import error_response
from app.modules.notifications import service
from app.shared.api.deps import body_json, internal_router

api_log = logging.getLogger("checkpoint.api")
router = internal_router()


@router.get("/api/notifications")
def get_notifications():
    return service.public_state()


@router.put("/api/notifications")
async def put_notifications(request: Request):
    body = await body_json(request)
    try:
        res = service.update(body)
    except service.NotifyError as e:
        api_log.debug("avisos actualizar: inválido (%s)", e.code)
        return error_response(422, e.code)
    api_log.debug("avisos actualizados: campos=%s", sorted(k for k in body if k != "url"))
    return res


@router.post("/api/notifications/test")
async def test_notification():
    if not service.load()["url"]:
        return error_response(422, "err.notify.url_missing")
    res = await run_in_threadpool(service.send_and_record, service.test_message())
    return {"ok": res["ok"], "last_result": res}
