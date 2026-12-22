"""Transporte Web Push (VAPID): clave privada del hub (`DATA_DIR/vapid_private.pem`, 0600) y envío cifrado con
`pywebpush`. Los `endpoint` de las suscripciones son URL-capacidad (quien las conoce puede enviar): nunca van a logs ni a
resultados; solo el id de la suscripción."""

import base64
import json
import logging
import os
import threading
from typing import Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.core import settings
from app.core.redact import redact

KEY_FILE = "vapid_private.pem"
VAPID_SUB = "https://github.com"  # py-vapid solo admite https://host sin ruta. Apple rechaza `sub` con dominios tipo localhost (BadJwtToken)
TTL = 86400
TIMEOUT = 10.0
log = logging.getLogger("checkpoint.notifications")
_lock = threading.RLock()


def _path():
    return settings.DATA_DIR / KEY_FILE


def _write_key(key: ec.EllipticCurvePrivateKey) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    tmp = p.with_name(f".{p.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def _key() -> ec.EllipticCurvePrivateKey:
    """Carga la clave P-256 o la genera la primera vez (hilos seguros: una sola creación)."""
    with _lock:
        try:
            k = serialization.load_pem_private_key(_path().read_bytes(), password=None)
            if isinstance(k, ec.EllipticCurvePrivateKey):
                return k
        except (OSError, ValueError, TypeError):
            pass
        k = ec.generate_private_key(ec.SECP256R1())
        _write_key(k)
        return k


def public_key_b64url() -> str:
    """Punto público sin comprimir (65 bytes) en base64url sin relleno: el `applicationServerKey` del navegador."""
    raw = _key().public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def send(subscription: dict, payload: dict, urgency: str = "normal", sub_id: str = "") -> dict:
    """Un intento. Devuelve `{ok: True}` o `{ok: False, gone: bool, status?|type?}`. Nunca lanza ni deja el endpoint en logs."""
    # Import tardío: el hub no paga `pywebpush` (memoria y arranque) si nadie usa avisos. Fuera del `try`: el `except` lo usa.
    import pywebpush

    try:
        _key()
        pywebpush.webpush(
            subscription_info={"endpoint": subscription["endpoint"], "keys": dict(subscription["keys"])},
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=str(_path()),
            vapid_claims={"sub": VAPID_SUB},
            ttl=TTL,
            timeout=TIMEOUT,
            headers={"Urgency": urgency},
        )
        return {"ok": True, "gone": False}
    except pywebpush.WebPushException as e:
        status: Optional[int] = e.status_code
        if status in (404, 410):
            log.info("suscripción caducada: %s", sub_id)
            return {"ok": False, "gone": True, "status": status}
        res = {"ok": False, "gone": False}
        res.update({"status": status} if status else {"type": type(e).__name__})
        log.warning(redact(f"aviso no enviado ({sub_id}): {res}"))
        return res
    except Exception as e:
        log.warning(redact(f"aviso no enviado ({sub_id}): {type(e).__name__}"))
        return {"ok": False, "gone": False, "type": type(e).__name__}
