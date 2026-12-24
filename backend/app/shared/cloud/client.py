"""Envoltorio de `minio` para un servicio compatible con S3: solo https con verificación TLS, tiempos límite y pocos
reintentos. Los fallos salen como `CloudError` (`err.cloud.*`) sin la excepción de origen: nunca llevan las claves."""

import io
import logging
import os
import re
import secrets
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

import certifi
import urllib3
from minio import Minio
from minio.error import S3Error, ServerError
from minio.helpers import check_bucket_name

api_log = logging.getLogger("checkpoint.api")

CONNECT_TIMEOUT = 5  # s
READ_TIMEOUT = 30  # s sin recibir nada
PROBE_DEADLINE = 60  # s en total para la prueba (un servidor que gotea datos no vence `READ_TIMEOUT`)
_HOST = re.compile(r"[a-z0-9.-]+|[0-9a-f:]+")
_REGION = re.compile(r"[a-z0-9-]{1,63}")
_CODES = {
    "err.cloud.bad_keys": ("InvalidAccessKeyId", "SignatureDoesNotMatch", "InvalidToken", "Unauthorized"),
    "err.cloud.no_bucket": ("NoSuchBucket", "InvalidBucketName"),
    "err.cloud.forbidden": ("AccessDenied", "AllAccessDisabled"),
    "err.cloud.no_space": ("QuotaExceeded", "XMinioStorageFull", "XMinioAdminBucketQuotaExceeded", "StorageFull"),
}
_NO_VERSIONS = ("NotImplemented", "MethodNotAllowed")  # servicios sin versionado (R2)


class CloudError(Exception):
    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code = code
        self.params = params
        self.never_connected = False  # la petición no llegó a salir: resolución, conexión, TLS o connect timeout


@dataclass(frozen=True)
class Connection:
    endpoint: str
    region: str
    bucket: str
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)


@dataclass(frozen=True)
class RemoteObject:
    key: str
    size: int


def normalize_endpoint(raw: str) -> str:
    """`https://host[:puerto]`, sin credenciales, ruta, query ni fragmento."""
    text = raw.strip()
    if not text.lower().startswith("https://"):
        raise CloudError("err.cloud.https_only")
    try:
        url = urlsplit(text)
        port = url.port
    except ValueError:
        raise CloudError("err.cloud.invalid_address") from None
    host = url.hostname or ""
    if "@" in url.netloc or url.path not in ("", "/") or "?" in text or "#" in text or not _HOST.fullmatch(host):
        raise CloudError("err.cloud.invalid_address")
    if ":" in host:
        host = f"[{host}]"
    return f"https://{host}" if port in (None, 443) else f"https://{host}:{port}"


def new_pool() -> urllib3.PoolManager:
    """Transporte del producto. Sin redirecciones: podrían llevar la petición firmada a otro sitio o a http."""
    return urllib3.PoolManager(
        timeout=urllib3.Timeout(connect=CONNECT_TIMEOUT, read=READ_TIMEOUT),
        cert_reqs="CERT_REQUIRED",
        ca_certs=os.environ.get("SSL_CERT_FILE") or certifi.where(),
        retries=urllib3.Retry(
            total=1,
            redirect=False,
            backoff_factor=0.2,
            status_forcelist=[500, 502, 503, 504],
            raise_on_status=False,
            respect_retry_after_header=False,  # un 503 con horas de espera dormiría el hilo
        ),
    )


def _never_connected(e: Exception) -> bool:
    cause = e.reason if isinstance(e, urllib3.exceptions.MaxRetryError) else e
    return isinstance(cause, (urllib3.exceptions.ConnectTimeoutError, urllib3.exceptions.SSLError))


def _translate(e: Exception) -> CloudError:
    if isinstance(e, S3Error):
        for code, names in _CODES.items():
            if e.code in names:
                return CloudError(code)
        reason = e.code or ""
    elif isinstance(e, ServerError):
        if e.status_code == 507:
            return CloudError("err.cloud.no_space")
        reason = f"HTTP {e.status_code}"
    elif isinstance(e, (urllib3.exceptions.HTTPError, ConnectionError, TimeoutError)):
        return CloudError("err.cloud.unreachable")
    else:
        reason = type(e).__name__
    # el código lo manda el servidor: solo se acepta con forma de código
    return CloudError("err.cloud.failed", reason=reason if re.fullmatch(r"[\w .-]{1,64}", reason) else "?")


@contextmanager
def _errors():
    try:
        yield
    except CloudError:
        raise
    except Exception as e:
        err = _translate(e)
        err.never_connected = _never_connected(e)
        api_log.debug("nube: %s (%s)", err.code, type(e).__name__)
        raise err from None


def _read_probe(response, size: int, deadline: float) -> bytes:
    """Lee como mucho `size` + 1 bytes, comprobando el plazo entre lecturas (`read1`: lo que haya llegado)."""
    got = b""
    while len(got) <= size:
        if time.monotonic() > deadline:
            raise CloudError("err.cloud.unreachable")
        chunk = response.read1(size + 1 - len(got))
        if not chunk:
            break
        got += chunk
    return got


class CloudClient:
    def __init__(self, conn: Connection):
        endpoint = normalize_endpoint(conn.endpoint)
        if conn.region and not _REGION.fullmatch(conn.region):
            raise CloudError("err.cloud.failed", reason="InvalidRegion")
        try:
            check_bucket_name(conn.bucket)
        except ValueError:
            raise CloudError("err.cloud.no_bucket") from None
        self.bucket = conn.bucket
        with _errors():
            self._minio = Minio(
                endpoint.removeprefix("https://"),
                access_key=conn.access_key,
                secret_key=conn.secret_key,
                region=conn.region or None,
                http_client=new_pool(),
            )

    def upload(self, key: str, path: Path) -> None:
        with _errors():
            self._minio.fput_object(self.bucket, key, str(path))

    def download(self, key: str, path: Path) -> None:
        with _errors():
            self._minio.fget_object(self.bucket, key, str(path))

    def list(self, prefix: str) -> "list[RemoteObject]":
        with _errors():
            found = self._minio.list_objects(self.bucket, prefix=prefix, recursive=True)
            return [RemoteObject(o.object_name or "", o.size or 0) for o in found]

    def delete(self, key: str) -> None:
        """Borra TODAS las versiones de esa clave exacta (en B2 un borrado simple solo oculta y se sigue cobrando)."""
        with _errors():
            try:
                found = self._minio.list_objects(self.bucket, prefix=key, recursive=True, include_version=True)
                versions: "list[Optional[str]]" = [o.version_id for o in found if o.object_name == key]
            except S3Error as e:
                if e.code not in _NO_VERSIONS:
                    raise
                versions = []
            for version in versions or [None]:
                self._minio.remove_object(self.bucket, key, version_id=version)

    def probe(self, prefix: str) -> None:
        """Escribe, lee y borra un objeto pequeño de nombre aleatorio bajo `prefix`."""
        key = f"{prefix}/probe-{secrets.token_hex(16)}"
        data = secrets.token_bytes(32)
        deadline = time.monotonic() + PROBE_DEADLINE
        uploaded = False
        try:
            with _errors():
                self._minio.put_object(self.bucket, key, io.BytesIO(data), len(data))
                uploaded = True
                response = self._minio.get_object(self.bucket, key)
                try:
                    if _read_probe(response, len(data), deadline) != data:
                        raise CloudError("err.cloud.failed", reason="ContentMismatch")
                finally:
                    response.close()
                    response.release_conn()
        except CloudError as e:
            # si no llegó ni a conectar no hay nada que limpiar (y reintentarlo alargaría la espera)
            if uploaded or not e.never_connected:
                with suppress(CloudError):
                    self.delete(key)
            raise
        self.delete(key)
