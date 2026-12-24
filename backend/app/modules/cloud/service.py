"""Conexión de «Copias en la nube»: estado, probar, guardar, activar y política al borrar. Las claves nunca salen."""

from app.shared.cloud import client, settings

_MAX_KEY = 256


def _configured(s: settings.CloudSettings) -> bool:
    return bool(s.endpoint and s.bucket and s.access_key and s.secret_key)


def _state(s: settings.CloudSettings) -> dict:
    return {
        "enabled": s.enabled,
        "endpoint": s.endpoint,
        "region": s.region,
        "bucket": s.bucket,
        "on_delete": s.on_delete,
        "has_keys": bool(s.access_key and s.secret_key),
        "configured": _configured(s),
    }


def public_state() -> dict:
    return _state(settings.load())


def _invalid() -> client.CloudError:
    return client.CloudError("err.cloud.body_invalid")


def _key(body: dict, name: str) -> str:
    value = body.get(name)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > _MAX_KEY:
        raise _invalid()
    value = value.strip()
    if value and not all("!" <= c <= "~" for c in value):  # `encrypt` y las cabeceras exigen ASCII
        raise client.CloudError("err.cloud.bad_keys")
    return value


def _connection(body: dict) -> "tuple[client.Connection, str]":
    """Conexión pedida (con las claves guardadas si se omiten) y el id del hub."""
    endpoint, region, bucket = body.get("endpoint"), body.get("region", ""), body.get("bucket")
    if not (isinstance(endpoint, str) and isinstance(region, str) and isinstance(bucket, str)):
        raise _invalid()
    access, secret = _key(body, "access_key"), _key(body, "secret_key")
    endpoint = client.normalize_endpoint(endpoint)
    saved = settings.load()
    if endpoint == saved.endpoint:  # con otra dirección no se envían las claves guardadas a otro host
        access, secret = access or saved.access_key or "", secret or saved.secret_key or ""
    if not (access and secret):
        raise client.CloudError("err.cloud.keys_required")
    return client.Connection(endpoint, region.strip(), bucket.strip(), access, secret), saved.hub_id


def test_connection(body: dict) -> client.Connection:
    conn, hub_id = _connection(body)
    client.CloudClient(conn).probe(hub_id)
    return conn


def save_connection(body: dict) -> dict:
    conn = test_connection(body)  # si falla, no se guarda nada
    return _state(
        settings.update(
            endpoint=conn.endpoint,
            region=conn.region,
            bucket=conn.bucket,
            access_key=conn.access_key,
            secret_key=conn.secret_key,
        )
    )


def set_enabled(body: dict) -> dict:
    enabled = body.get("enabled")
    if not isinstance(enabled, bool):
        raise _invalid()
    if enabled and not _configured(settings.load()):
        raise client.CloudError("err.cloud.not_configured")
    return _state(settings.update(enabled=enabled))


def set_on_delete(body: dict) -> dict:
    on_delete = body.get("on_delete")
    if on_delete not in settings.ON_DELETE:
        raise _invalid()
    return _state(settings.update(on_delete=on_delete))
