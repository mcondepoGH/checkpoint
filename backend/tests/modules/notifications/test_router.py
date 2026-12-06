import json
import logging

from test_api import PW, client, login  # noqa: F401  (fixture `client`)

from app.modules.notifications import service

SECRET = "https://h.example/super-secret-token"


def test_requires_session(client):
    assert client.get("/api/notifications").status_code == 401
    assert client.put("/api/notifications", json={}).status_code == 401
    assert client.post("/api/notifications/test").status_code == 401


def test_get_defaults(client):
    login(client)
    r = client.get("/api/notifications")
    assert r.status_code == 200
    assert r.json() == {
        "enabled": False,
        "format": "generic",
        "events": list(service.EVENTS),
        "url_set": False,
        "url_masked": "",
        "last_result": None,
    }


def test_put_get_never_leaks_url(client, caplog):
    login(client)
    with caplog.at_level(logging.DEBUG):
        r = client.put(
            "/api/notifications",
            json={"enabled": True, "format": "ntfy", "events": ["error", "recovery"], "url": SECRET},
        )
        g = client.get("/api/notifications")
    for resp in (r, g):
        assert resp.status_code == 200 and "super-secret-token" not in resp.text
        assert resp.json()["url_masked"] == "https://h.example/…" and resp.json()["url_set"] is True
        assert resp.json()["events"] == ["error", "recovery"] and resp.json()["format"] == "ntfy"
    assert "super-secret-token" not in caplog.text
    # conservar y borrar
    assert client.put("/api/notifications", json={"enabled": True, "url": ""}).json()["url_set"] is True
    r = client.put("/api/notifications", json={"enabled": False, "url": None})
    assert r.json()["url_set"] is False


def test_put_errors_422(client):
    login(client)
    for body, code in [
        ({"url": "ftp://x/y"}, "err.notify.url_invalid"),
        ({"enabled": True}, "err.notify.url_missing"),
        ({"format": "zz"}, "err.notify.format_invalid"),
        ({"events": ["zz"]}, "err.notify.events_invalid"),
        ({"enabled": 1}, "err.notify.bool_required"),
    ]:
        r = client.put("/api/notifications", json=body)
        assert r.status_code == 422 and r.json()["detail"] == {"code": code, "params": {}}
    assert client.put("/api/notifications", content="[1]").status_code == 400


def test_test_endpoint_without_url(client):
    login(client)
    r = client.post("/api/notifications/test")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "err.notify.url_missing"


def test_test_endpoint_ok_and_failure(client, hub):
    login(client)
    client.put("/api/notifications", json={"url": hub.url})
    r = client.post("/api/notifications/test")
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["last_result"]["ok"] is True
    assert hub.json()["title"] == "Checkpoint: aviso de prueba"
    assert client.get("/api/notifications").json()["last_result"]["ok"] is True
    hub.status = 503
    r = client.post("/api/notifications/test")
    assert r.status_code == 200 and r.json()["ok"] is False
    assert r.json()["last_result"]["code"] == "err.notify.send_failed"
    assert r.json()["last_result"]["params"] == {"status": 503}


def test_codes_in_locales():
    import re
    from pathlib import Path

    root = Path(__file__).parents[3]
    src = (root / "app/modules/notifications/service.py").read_text(encoding="utf-8")
    codes = set(re.findall(r'"(err\.notify\.[a-z_]+)"', src))
    assert len(codes) >= 6, codes
    for lang in ("es", "en"):
        d = json.loads((root.parent / f"frontend/src/shared/locales/{lang}.json").read_text(encoding="utf-8"))
        for c in codes:
            v = d
            for p in c.split("."):
                v = v.get(p) if isinstance(v, dict) else None
            assert isinstance(v, str), (lang, c)
