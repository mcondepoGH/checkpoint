"""Avisos Web Push: ajustes, dispositivos suscritos y envío de prueba (los endpoints y claves de las suscripciones
nunca salen de la API ni van a logs)."""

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
    api_log.debug("avisos actualizados: campos=%s", sorted(body))
    return res


@router.post("/api/notifications/subscriptions")
async def post_subscription(request: Request):
    body = await body_json(request)
    try:
        res = service.subscribe(body)
    except service.NotifyError as e:
        api_log.debug("avisos suscribir: inválido (%s)", e.code)
        return error_response(422, e.code)
    api_log.debug("avisos: dispositivo %s suscrito", res["id"])
    return res


@router.delete("/api/notifications/subscriptions/{sid}")
def delete_subscription(sid: str):
    try:
        res = service.unsubscribe(sid)
    except service.NotifyError as e:
        return error_response(404, e.code)
    api_log.debug("avisos: dispositivo %s dado de baja", sid)
    return res


@router.post("/api/notifications/test")
async def test_notification():
    if not service.load()["subscriptions"]:
        return error_response(422, "err.notify.no_devices")
    res = await run_in_threadpool(service.send_and_record, service.test_message())
    return {"ok": res["ok"], "last_result": res}
