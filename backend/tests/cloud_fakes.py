"""Apoyo de las pruebas de «Copias en la nube»: servidor S3 de moto y transportes falsos.

El producto solo habla https; aquí se sustituye el transporte (`client.new_pool`) por uno que lleva las peticiones al
servidor http local de moto, o que responde con errores S3 fijos."""

import io
import uuid

import urllib3
from minio import Minio
from minio.commonconfig import ENABLED
from minio.versioningconfig import VersioningConfig

ACCESS = "AKIAFAKEACCESS0001"
SECRET = "fakeSecretKey/0123456789+abcdefgh"


class MotoPool(urllib3.PoolManager):
    """Lleva `https://127.0.0.1:...` al servidor http de moto y anota las peticiones."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.calls = []

    def urlopen(self, method, url, redirect=True, **kw):
        self.calls.append((method, url))
        return super().urlopen(method, url.replace("https://", "http://", 1), redirect=redirect, **kw)


class ErrorPool(MotoPool):
    """Como `MotoPool`, pero las peticiones que cumplan `match` reciben un error S3."""

    def __init__(self, status, code, match=lambda method, url: True, **kw):
        super().__init__(**kw)
        self.status, self.code, self.match = status, code, match

    def urlopen(self, method, url, redirect=True, **kw):
        if not self.match(method, url):
            return super().urlopen(method, url, redirect=redirect, **kw)
        self.calls.append((method, url))
        body = f"<Error><Code>{self.code}</Code><Message>{SECRET}</Message></Error>".encode()
        return urllib3.HTTPResponse(
            body=io.BytesIO(body),
            headers={"content-type": "application/xml"},
            status=self.status,
            preload_content=kw.get("preload_content", True),
        )


def admin(endpoint):
    """Cliente directo contra moto para preparar y mirar el contenedor."""
    return Minio(endpoint.split("://")[1], ACCESS, SECRET, secure=True, region="us-east-1", http_client=MotoPool())


def make_bucket(endpoint, versioned=False):
    name = f"b-{uuid.uuid4().hex[:12]}"
    m = admin(endpoint)
    m.make_bucket(name)
    if versioned:
        m.set_bucket_versioning(name, VersioningConfig(ENABLED))
    return name


def all_versions(endpoint, bucket):
    return [o.object_name for o in admin(endpoint).list_objects(bucket, recursive=True, include_version=True)]


def start_moto():
    from moto.server import ThreadedMotoServer

    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    return server, f"https://{host}:{port}"
