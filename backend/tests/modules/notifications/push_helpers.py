"""Ayudas de los tests de avisos: claves de cliente, suscripciones y `pywebpush.webpush` falso."""

import base64
import json

import pywebpush
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def client_keys():
    """Par de claves de un navegador: (clave privada, `keys` de la suscripción)."""
    k = ec.generate_private_key(ec.SECP256R1())
    pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return k, {"p256dh": b64(pub), "auth": b64(b"0123456789abcdef")}


def sub_body(n=1, label="Móvil"):
    """Cuerpo válido de `subscribe`; `n` distingue endpoints."""
    return {
        "subscription": {"endpoint": f"https://push.example/secret-endpoint-{n}", "keys": client_keys()[1]},
        "label": label,
    }


class FakeResponse:
    def __init__(self, status):
        self.status_code, self.reason, self.text, self.headers = status, "x", "", {}


class Pushes:
    """Sustituye a `pywebpush.webpush`: registra llamadas y responde con `status` (por endpoint si está en `by_endpoint`)."""

    def __init__(self):
        self.calls = []
        self.status = 201
        self.by_endpoint = {}
        self.raises = None

    def __call__(self, **kw):
        self.calls.append(kw)
        if self.raises:
            raise self.raises
        status = self.by_endpoint.get(kw["subscription_info"]["endpoint"], self.status)
        if status > 202:
            raise pywebpush.WebPushException(f"Push failed: {status}", response=FakeResponse(status))
        return FakeResponse(status)

    def payload(self, i=-1):
        return json.loads(self.calls[i]["data"])
