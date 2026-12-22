import json
import logging
import re
from pathlib import Path

import pywebpush
from push_helpers import sub_body
from test_api import client, login  # noqa: F401  (fixture `client`)

from app.modules.notifications import service, webpush


def test_requires_session(client):
    assert client.get("/api/notifications").status_code == 401
    assert client.put("/api/notifications", json={}).status_code == 401
    assert client.post("/api/notifications/test").status_code == 401
    assert client.post("/api/notifications/subscriptions", json=sub_body()).status_code == 401
    assert client.delete("/api/notifications/subscriptions/x").status_code == 401


def test_get_defaults(client):
    login(client)
    r = client.get("/api/notifications")
    assert r.status_code == 200
    assert r.json() == {
        "events": list(service.EVENTS),
        "vapid_public_key": webpush.public_key_b64url(),
        "devices": [],
        "last_result": None,
    }


def test_put_events(client):
    login(client)
    r = client.put("/api/notifications", json={"events": ["error", "recovery"]})
    assert r.status_code == 200 and r.json()["events"] == ["error", "recovery"]
    assert client.get("/api/notifications").json()["events"] == ["error", "recovery"]
    for body in ({"events": ["zz"]}, {"events": "error"}):
        r = client.put("/api/notifications", json=body)
        assert r.status_code == 422 and r.json()["detail"] == {"code": "err.notify.events_invalid", "params": {}}
    assert client.put("/api/notifications", content="[1]").status_code == 400


def test_subscribe_list_delete_never_leaks(client, caplog):
    login(client)
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/notifications/subscriptions", json=sub_body(1, "Móvil"))
        g = client.get("/api/notifications")
    assert r.status_code == 200 and r.json()["id"] and r.json()["devices"][0]["label"] == "Móvil"
    for resp in (r, g):
        assert "secret-endpoint" not in resp.text and "p256dh" not in resp.text
    assert "secret-endpoint" not in caplog.text and sub_body(1)["subscription"]["keys"]["auth"] not in caplog.text
    sid = r.json()["id"]
    d = client.delete(f"/api/notifications/subscriptions/{sid}")
    assert d.status_code == 200 and d.json()["devices"] == []
    d = client.delete(f"/api/notifications/subscriptions/{sid}")
    assert d.status_code == 404 and d.json()["detail"]["code"] == "err.notify.device_missing"


def test_subscribe_errors(client):
    login(client)
    r = client.post("/api/notifications/subscriptions", json={"subscription": {"endpoint": "http://x/y"}})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "err.notify.subscription_invalid"
    for n in range(20):
        assert client.post("/api/notifications/subscriptions", json=sub_body(n)).status_code == 200
    r = client.post("/api/notifications/subscriptions", json=sub_body(99))
    assert r.status_code == 422 and r.json()["detail"]["code"] == "err.notify.too_many"
    assert client.post("/api/notifications/subscriptions", content="[1]").status_code == 400


def test_test_endpoint_without_devices(client):
    login(client)
    r = client.post("/api/notifications/test")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "err.notify.no_devices"


def test_test_endpoint_ok_and_failure(client, monkeypatch):
    from push_helpers import Pushes

    p = Pushes()
    monkeypatch.setattr(pywebpush, "webpush", p)
    login(client)
    client.post("/api/notifications/subscriptions", json=sub_body(1))
    r = client.post("/api/notifications/test")
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["last_result"]["sent"] == 1
    assert p.payload()["title"] in ("Aviso de prueba", "Test notification") and p.payload()["tag"] == "checkpoint"
    assert client.get("/api/notifications").json()["last_result"]["ok"] is True
    p.status = 503
    r = client.post("/api/notifications/test")
    assert r.status_code == 200 and r.json()["ok"] is False
    assert r.json()["last_result"]["failed"] == 1 and r.json()["last_result"]["error"] == {"status": 503}
    p.status = 410
    r = client.post("/api/notifications/test")
    assert r.json()["ok"] is False and r.json()["last_result"]["removed"] == 1
    assert client.get("/api/notifications").json()["devices"] == []


def test_codes_in_locales():
    root = Path(__file__).parents[3]
    src = "".join(
        (root / f"app/modules/notifications/{f}").read_text(encoding="utf-8") for f in ("service.py", "router.py")
    )
    codes = set(re.findall(r'"(err\.notify\.[a-z_]+)"', src))
    assert len(codes) >= 5, codes
    for lang in ("es", "en"):
        d = json.loads((root.parent / f"frontend/src/shared/locales/{lang}.json").read_text(encoding="utf-8"))
        for c in codes:
            v = d
            for p in c.split("."):
                v = v.get(p) if isinstance(v, dict) else None
            assert isinstance(v, str), (lang, c)
