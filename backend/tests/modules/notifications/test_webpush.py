import base64
import json
import logging
import os
import stat
import subprocess
import sys
import threading
from pathlib import Path

import pytest
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from push_helpers import FakeResponse, client_keys, sub_body

from app.modules.notifications import webpush


def _b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def test_importing_app_does_not_load_pywebpush():
    """Proceso aparte: en este ya lo han cargado otros tests."""
    code = "import sys; import app.main; sys.exit('pywebpush' in sys.modules)"
    backend = Path(__file__).resolve().parents[3]
    r = subprocess.run([sys.executable, "-c", code], cwd=backend, capture_output=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr or "pywebpush se ha cargado al importar app.main"


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_key_created_0600_and_reused(data_dir):
    path = data_dir / webpush.KEY_FILE
    assert not path.exists()
    a = webpush.public_key_b64url()
    assert path.exists() and stat.S_IMODE(path.stat().st_mode) == 0o600
    pem = path.read_bytes()
    assert isinstance(serialization.load_pem_private_key(pem, password=None), ec.EllipticCurvePrivateKey)
    assert webpush.public_key_b64url() == a and path.read_bytes() == pem
    assert not list(data_dir.glob(".*.tmp"))


def test_public_key_is_uncompressed_point_b64url(data_dir):
    k = webpush.public_key_b64url()
    assert "=" not in k and "+" not in k and "/" not in k
    raw = _b64d(k)
    assert len(raw) == 65 and raw[0] == 4


def test_corrupt_key_is_regenerated(data_dir):
    data_dir.mkdir(parents=True)
    (data_dir / webpush.KEY_FILE).write_text("basura", encoding="utf-8")
    assert len(_b64d(webpush.public_key_b64url())) == 65
    assert serialization.load_pem_private_key((data_dir / webpush.KEY_FILE).read_bytes(), password=None)


def test_key_creation_is_thread_safe(data_dir):
    out = []
    ts = [threading.Thread(target=lambda: out.append(webpush.public_key_b64url())) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(set(out)) == 1 and len(out) == 8


def _real_send(monkeypatch, status=201):
    """Capa HTTP falsa bajo el `pywebpush.webpush` real: así se ejercita cifrado y firma VAPID de verdad."""
    seen = []

    def post(url, data=None, headers=None, timeout=None, **kw):
        seen.append({"url": url, "data": data, "headers": dict(headers), "timeout": timeout})
        r = requests.Response()
        r.status_code = status
        return r

    monkeypatch.setattr(requests, "post", post)
    return seen


def test_real_encryption_and_vapid_headers(data_dir, monkeypatch):
    seen = _real_send(monkeypatch)
    sub = sub_body()["subscription"]
    r = webpush.send(sub, {"title": "T", "body": "B"}, "high", "id1")
    assert r == {"ok": True, "gone": False}
    req = seen[0]
    assert req["url"] == sub["endpoint"] and req["timeout"] == webpush.TIMEOUT == 10.0
    h = {k.lower(): v for k, v in req["headers"].items()}
    assert h["content-encoding"] == "aes128gcm"
    assert h["ttl"] == str(webpush.TTL) == "86400"
    assert h["urgency"] == "high"
    auth = h["authorization"]
    assert auth.startswith("vapid t=") and ",k=" in auth
    assert auth.split(",k=")[1] == webpush.public_key_b64url()
    assert isinstance(req["data"], bytes) and len(req["data"]) > 86


def test_real_payload_decrypts_with_client_key(data_dir, monkeypatch):
    import http_ece

    seen = _real_send(monkeypatch)
    priv, keys = client_keys()
    webpush.send({"endpoint": "https://push.example/x", "keys": keys}, {"title": "Zelda: error", "tag": "Zelda"})
    plain = http_ece.decrypt(seen[0]["data"], private_key=priv, auth_secret=_b64d(keys["auth"]), version="aes128gcm")
    assert json.loads(plain) == {"title": "Zelda: error", "tag": "Zelda"}


@pytest.mark.parametrize("status", [404, 410])
def test_gone_status(data_dir, monkeypatch, status):
    _real_send(monkeypatch, status)
    r = webpush.send(sub_body()["subscription"], {"title": "t"}, "normal", "id1")
    assert r == {"ok": False, "gone": True, "status": status}


def test_other_status_and_exceptions_never_leak_endpoint(data_dir, monkeypatch, caplog):
    sub = sub_body()["subscription"]
    _real_send(monkeypatch, 503)
    with caplog.at_level(logging.DEBUG):
        r = webpush.send(sub, {"title": "t"}, "normal", "id1")
        assert r == {"ok": False, "gone": False, "status": 503}

        def boom(url, **kw):
            raise requests.ConnectionError(f"fallo conectando a {url}")

        monkeypatch.setattr(requests, "post", boom)
        r = webpush.send(sub, {"title": "t"}, "normal", "id2")
    assert r == {"ok": False, "gone": False, "type": "ConnectionError"}
    assert "secret-endpoint" not in caplog.text and "push.example" not in caplog.text
    assert "id1" in caplog.text and "id2" in caplog.text
    assert "secret-endpoint" not in json.dumps(r)


def test_send_bad_subscription_keys_does_not_raise(data_dir, monkeypatch):
    _real_send(monkeypatch)
    r = webpush.send({"endpoint": "https://push.example/x", "keys": {"p256dh": "zz", "auth": "zz"}}, {"a": 1})
    assert r["ok"] is False and r["gone"] is False and r["type"]


def test_fake_response_helper():
    assert FakeResponse(201).status_code == 201
