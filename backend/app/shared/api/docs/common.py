"""Piezas comunes de la documentación OpenAPI: respuestas de error y de cuerpo, y los nombres de los esquemas de seguridad. Solo describe."""

from app.shared.api.docs.models import ErrorBody

SECURITY_PAIRING = "pairingSecretAuth"  # secreto de la solicitud, cabecera `X-Pairing-Secret`
SECURITY_PAIRING_REDEEM = "pairingTokenAuth"  # token de vinculación de un solo uso, cabecera `X-Pairing-Token`
SECURITY_SESSION = "sessionAuth"  # cookie de sesión de la web
COOKIE_NAME = "checkpoint_session"


def ok(model, description: str, *examples: tuple) -> dict:
    """Respuesta 200 solo para el esquema (no valida ni filtra la respuesta real). examples = (clave, resumen, valor)."""
    ex = {k: {"summary": s, "value": v} for k, s, v in examples}
    return {"model": model, "description": description, "content": {"application/json": {"examples": ex}}}


def err(code: str, params: dict = None) -> dict:
    return {"detail": {"code": code, "params": params or {}}}


def error_response(description: str, *examples: tuple, headers: dict = None) -> dict:
    """Respuesta de error documentada: `examples` = (clave, resumen, código, params)."""
    ex = {k: {"summary": s, "value": err(c, p)} for k, s, c, p in examples}
    out = {"model": ErrorBody, "description": description, "content": {"application/json": {"examples": ex}}}
    if headers:
        out["headers"] = headers
    return out


R401 = error_response(
    "API key ausente, mal formada, inválida, revocada o regenerada (todo es el mismo 401), de una clase que este "
    "endpoint no acepta (la de usuario `ck_...` en un endpoint de dispositivo, o la de dispositivo `ckd_...` en uno de "
    "usuario), de un dispositivo borrado o que ya no es `http`, o se usó la cookie de sesión. Se comprueba antes que "
    "nada: no revela si el juego existe ni qué clase de key era. Cada fallo cuenta para el límite por IP.",
    ("invalid", "Sin key, key inválida, revocada o de otra clase", "err.apikey.invalid", None),
    headers={
        "WWW-Authenticate": {"description": "Siempre `Bearer`.", "schema": {"type": "string", "example": "Bearer"}}
    },
)

R429 = error_response(
    "Demasiados fallos de key seguidos desde esta IP. Tras 3 fallos bloquea 5 s y cada fallo posterior duplica la "
    "espera (10, 20, 40 s...) hasta 900 s (15 min). Mientras dura, responde 429 incluso con una key válida. Es en "
    "memoria y por IP: un acierto reinicia el contador.",
    ("blocked", "IP bloqueada temporalmente", "err.main.too_many_attempts", {"seconds": 5}),
    headers={
        "Retry-After": {
            "description": "Segundos hasta poder reintentar (5 a 900).",
            "schema": {"type": "integer", "example": 5},
        }
    },
)


R401_SESSION = error_response(
    "Falta la sesión web (cookie). Una API key no vale aquí.",
    ("session", "Sin sesión válida", "err.main.session_required", {}),
)
R403_ORIGIN = error_response(
    "En las escrituras, la cabecera `Origin` no coincide con `Host` (protección CSRF).",
    ("origin", "Origin distinto de Host", "err.main.origin_forbidden", {}),
)


def body(model, description, example):
    return {
        "requestBody": {
            "required": True,
            "description": description,
            "content": {
                "application/json": {
                    "schema": model.model_json_schema(),
                    "examples": {"example": {"summary": "Ejemplo", "value": example}},
                }
            },
        }
    }
