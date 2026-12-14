"""Vinculación de dispositivos por solicitud y código: endpoint público (`POST /api/pairing/requests`), consulta con el
secreto de la solicitud, y listar/aceptar/rechazar con sesión. Solicitudes en memoria, reloj controlable."""

import copy
import logging
import re

import pytest
import yaml
from fastapi.testclient import TestClient

from app.shared.api.auth import Auth
from app.shared.config.models import validate_config
from app.core import settings
from app.main import create_app
from app.modules.pairing import service as pairing
from app.shared.users import apikey
from test_hook_fingerprint import PW, Env

CFG = {
    "devices": {
        "pc": {"name": "PC", "host": "192.0.2.10", "user": "u", "os": "linux"},
        "deck": {"name": "Steam Deck", "http": True, "os": "linux"},
    },
    "games": {"g1": {"name": "Mi Juego", "devices": ["deck", "pc"], "paths": {"deck": "/d", "pc": "/p"}}},
}
PAIRING_HDR = "X-Pairing-Secret"


class Hub:
    pass


@pytest.fixture
def hub(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CONFIG_PATH", tmp_path / "config" / "config.yaml")
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(settings, "STATIC_DIR", tmp_path / "static")
    Env(tmp_path, copy.deepcopy(CFG))
    h = Hub()
    h.tmp = tmp_path
    h.clock = [1000.0]
    h.auth = Auth("admin", PW, 1, clock=lambda: h.clock[0], rounds=4)
    h.app = create_app(h.auth)
    h.session = TestClient(h.app)
    assert h.session.post("/api/login", json={"user": "admin", "password": PW}).status_code == 200
    h.anon = TestClient(h.app)  # sin cookie: el dispositivo
    return h


def ask(hub, name="Deck nueva", os_="linux", client=None, agent=None, **kw):
    body = {"name": name, "os": os_}
    if agent is not None:
        body["agent"] = agent
    return (client or hub.anon).post("/api/pairing/requests", json=body, **kw)


def poll(hub, req, secret=None, client=None):
    s = req["secret"] if secret is None else secret
    return (client or hub.anon).get(f"/api/pairing/requests/{req['id']}", headers={PAIRING_HDR: s})


def code(r):
    return r.json()["detail"]["code"]


def accept(hub, req, c=None, **kw):
    body = {"code": req["code"]} if c is None else {"code": c}
    return hub.session.post(f"/api/pairing/pending/{req['id']}/accept", json=body, **kw)


def new(hub, **kw):
    r = ask(hub, **kw)
    assert r.status_code == 201, r.text
    return r.json()


# ---- crear solicitud (público) ----
def test_request_ok_shape_and_no_store(hub):
    r = ask(hub)
    assert r.status_code == 201
    assert r.headers["cache-control"] == "no-store"
    j = r.json()
    assert set(j) == {"id", "code", "secret", "expires_in"}
    assert re.fullmatch(r"\d{6}", j["code"])
    assert len(j["secret"]) >= 43  # >= 32 bytes en base64 urlsafe
    assert j["secret"] != j["id"] and j["expires_in"] == 600


def test_request_needs_no_session_nor_key_but_is_not_in_the_session_only_list(hub):
    assert ask(hub).status_code == 201  # `anon` no tiene cookie ni key


def test_codes_and_secrets_differ_and_use_secrets_module(hub, monkeypatch):
    a, b = new(hub, name="A"), new(hub, name="B")
    assert a["secret"] != b["secret"] and a["id"] != b["id"] and a["code"] != b["code"]
    calls = []
    real = pairing.secrets.randbelow
    monkeypatch.setattr(pairing.secrets, "randbelow", lambda n: calls.append(n) or real(n))
    new(hub, name="C")
    assert calls == [1_000_000]


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "os": "linux"},
        {"name": "  x", "os": "linux"},
        {"name": "x" * 65, "os": "linux"},
        {"name": "a/b", "os": "linux"},
        {"name": "a\x00b", "os": "linux"},
        {"name": "...", "os": "linux"},
        {"name": 5, "os": "linux"},
        {"os": "linux"},
    ],
)
def test_invalid_name_is_400(hub, body):
    r = hub.anon.post("/api/pairing/requests", json=body)
    assert r.status_code == 400 and code(r) == "err.pairing.name_invalid"
    assert "code" in r.json()["detail"]["params"]["cause"]


@pytest.mark.parametrize("os_", ["macos", "", None, 3, "LINUX"])
def test_invalid_os_is_400(hub, os_):
    r = hub.anon.post("/api/pairing/requests", json={"name": "Deck", "os": os_})
    assert r.status_code == 400 and code(r) == "err.pairing.os_invalid"


def test_body_must_be_json_object_and_small(hub):
    r = hub.anon.post("/api/pairing/requests", content=b"no json")
    assert r.status_code == 400 and code(r) == "err.main.json_body_required"
    r = hub.anon.post("/api/pairing/requests", json=["x"])
    assert r.status_code == 400 and code(r) == "err.main.json_body_required"
    r = hub.anon.post("/api/pairing/requests", json={"name": "x", "os": "linux", "pad": "y" * 5000})
    assert r.status_code == 413 and code(r) == "err.pairing.body_too_large"


def test_no_pending_listed_for_failed_request(hub):
    hub.anon.post("/api/pairing/requests", json={"name": "", "os": "linux"})
    assert hub.session.get("/api/pairing/pending").json() == []


# ---- límites del endpoint público ----
def test_per_ip_request_rate_limit(hub, monkeypatch):
    monkeypatch.setattr(pairing, "MAX_PENDING_PER_IP", 100)
    monkeypatch.setattr(pairing, "MAX_PENDING", 100)
    for i in range(pairing.MAX_REQUESTS_PER_IP):
        assert ask(hub, name=f"D{i}").status_code == 201
    r = ask(hub, name="otra")
    assert r.status_code == 429 and code(r) == "err.pairing.too_many_requests"
    assert int(r.headers["retry-after"]) > 0 and r.json()["detail"]["params"]["seconds"] > 0
    hub.clock[0] += pairing.WINDOW_S + 1  # pasada la ventana, vuelve a admitir
    assert ask(hub, name="otra").status_code == 201


def test_pending_cap_per_ip(hub, monkeypatch):
    monkeypatch.setattr(pairing, "MAX_REQUESTS_PER_IP", 100)
    for i in range(pairing.MAX_PENDING_PER_IP):
        new(hub, name=f"D{i}")
    r = ask(hub, name="otra")
    assert r.status_code == 429 and code(r) == "err.pairing.too_many_pending"


def test_pending_cap_per_hub_is_503(hub, monkeypatch):
    monkeypatch.setattr(settings, "TRUST_PROXY", True)
    for i in range(pairing.MAX_PENDING):
        assert ask(hub, name=f"D{i}", headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code == 201
    r = ask(hub, name="otra", headers={"X-Forwarded-For": "10.0.1.1"})
    assert r.status_code == 503 and code(r) == "err.pairing.busy" and int(r.headers["retry-after"]) > 0


def test_expired_requests_free_their_slot(hub, monkeypatch):
    monkeypatch.setattr(pairing, "MAX_REQUESTS_PER_IP", 100)
    for i in range(pairing.MAX_PENDING_PER_IP):
        new(hub, name=f"D{i}")
    hub.clock[0] += 601
    assert ask(hub, name="otra").status_code == 201


def test_blocked_ip_gets_429_on_public_endpoints(hub):
    req = new(hub)
    for _ in range(3):
        assert poll(hub, req, secret="x" * 43).status_code == 404
    r = poll(hub, req)  # ni el secreto bueno pasa mientras dura el bloqueo
    assert r.status_code == 429 and code(r) == "err.main.too_many_attempts" and int(r.headers["retry-after"]) > 0
    assert ask(hub, name="otra").status_code == 429


# ---- caducidad ----
def test_expires_after_10_minutes(hub):
    req = new(hub)
    hub.clock[0] += 599
    assert poll(hub, req).json()["status"] == "pending"
    assert len(hub.session.get("/api/pairing/pending").json()) == 1
    hub.clock[0] += 2
    r = poll(hub, req)
    assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"
    assert hub.session.get("/api/pairing/pending").json() == []
    assert accept(hub, req).status_code == 404


def test_expired_cannot_be_accepted(hub):
    req = new(hub)
    hub.clock[0] += 601
    r = accept(hub, req)
    assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"
    assert sorted(yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))["devices"]) == [
        "deck",
        "pc",
    ]


def test_scheduler_maintenance_purges_expired(hub):
    new(hub)
    hub.clock[0] += 601
    assert hub.app.state.ctx.pairing.purge in hub.app.state.ctx.scheduler.maintenance
    hub.app.state.ctx.pairing.purge()
    assert hub.app.state.ctx.pairing.count() == 0


# ---- listar / aceptar / rechazar: solo con sesión ----
def test_session_endpoints_need_session(hub):
    req = new(hub)
    for method, path, kw in [
        ("get", "/api/pairing/pending", {}),
        ("post", f"/api/pairing/pending/{req['id']}/accept", {"json": {"code": req["code"]}}),
        ("post", f"/api/pairing/pending/{req['id']}/reject", {}),
    ]:
        r = getattr(hub.anon, method)(path, **kw)
        assert r.status_code == 401 and code(r) == "err.main.session_required", path
    # una key no sustituye a la sesión
    key = hub.session.post("/api/profile/apikey").json()["key"]
    r = hub.anon.get("/api/pairing/pending", headers={"Authorization": f"Bearer {key}"})
    assert r.status_code == 401
    assert hub.session.get("/api/pairing/pending").json()  # sigue pendiente


def test_session_writes_check_origin(hub):
    req = new(hub)
    bad = {"Origin": "http://evil.example"}
    r = hub.session.post(f"/api/pairing/pending/{req['id']}/accept", json={"code": req["code"]}, headers=bad)
    assert r.status_code == 403 and code(r) == "err.main.origin_forbidden"
    assert hub.session.post(f"/api/pairing/pending/{req['id']}/reject", headers=bad).status_code == 403
    assert len(hub.session.get("/api/pairing/pending").json()) == 1


def test_list_pending_shape_no_secret_no_store(hub):
    req = new(hub, name="Deck uno", os_="windows")
    r = hub.session.get("/api/pairing/pending")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    (item,) = r.json()
    assert set(item) == {"id", "name", "os", "code", "ip", "expires_in", "existing"}
    assert item["id"] == req["id"] and item["name"] == "Deck uno" and item["os"] == "windows"
    assert item["code"] == req["code"] and item["existing"] == "none" and 0 < item["expires_in"] <= 600
    assert req["secret"] not in r.text


def test_list_flags_existing_device(hub):
    new(hub, name="steam deck")  # mismo nombre que un http existente (sin distinguir mayúsculas)
    new(hub, name="PC")  # existente no-http
    items = {i["name"]: i["existing"] for i in hub.session.get("/api/pairing/pending").json()}
    assert items == {"steam deck": "http", "PC": "other"}


def test_accept_creates_http_device_and_key_works(hub):
    req = new(hub, name="Deck nueva", os_="linux")
    r = accept(hub, req)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    j = r.json()
    assert set(j) == {"id", "device", "name", "created"} and j["created"] is True and j["name"] == "Deck nueva"
    assert re.fullmatch(r"deck-nueva-[0-9a-f]{8}", j["device"])
    cfg = yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert cfg["devices"][j["device"]] == {"name": "Deck nueva", "http": True, "os": "linux"}
    assert validate_config(cfg)[1] == {}
    assert j["id"] == req["id"] and "key" not in j and req["secret"] not in r.text
    got = poll(hub, req)
    assert got.status_code == 200 and got.headers["cache-control"] == "no-store"
    g = got.json()
    assert g["status"] == "accepted" and g["device"] == j["device"]
    assert g["key"].startswith("ckd_") and apikey.is_well_formed_device(g["key"])
    # la key funciona en un endpoint http y solo ve los juegos del dispositivo (ninguno aún)
    r = hub.anon.get("/api/games", headers={"Authorization": f"Bearer {g['key']}"})
    assert r.status_code == 200 and r.json() == []
    assert (
        hub.anon.get("/api/hook/ping", headers={"Authorization": f"Bearer {g['key']}"}).json()["device"] == j["device"]
    )


def test_retry_gets_same_key_one_device_one_key(hub, monkeypatch):
    """Un sondeo repetido (el cliente agotó el tiempo y reintenta) recibe la MISMA key: sin dispositivo ni key extra."""
    calls = []
    real = apikey.device_create
    monkeypatch.setattr(apikey, "device_create", lambda u, d: calls.append(d) or real(u, d))
    req = new(hub)
    dev = accept(hub, req).json()["device"]
    a, b = poll(hub, req), poll(hub, req)
    assert a.status_code == b.status_code == 200
    assert a.json() == b.json() and a.json()["key"].startswith("ckd_") and a.json()["device"] == dev
    assert calls == [dev]  # una sola key generada
    cfg = yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert sum(1 for d in cfg["devices"].values() if d["name"] == "Deck nueva") == 1
    r = hub.anon.get("/api/games", headers={"Authorization": f"Bearer {b.json()['key']}"})
    assert r.status_code == 200
    assert hub.session.get("/api/pairing/pending").json() == []


def test_retry_after_grace_is_404(hub):
    req = new(hub)
    accept(hub, req)
    assert poll(hub, req).status_code == 200
    hub.clock[0] += pairing.GRACE_S - 1
    assert poll(hub, req).status_code == 200
    hub.clock[0] += 2
    r = poll(hub, req)
    assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"


def test_unpicked_accepted_request_expires_with_ttl(hub):
    req = new(hub)
    accept(hub, req)
    hub.clock[0] += pairing.TTL_S + 1
    assert poll(hub, req).status_code == 404


def test_grace_never_extends_past_ttl(hub):
    req = new(hub)
    accept(hub, req)
    hub.clock[0] += pairing.TTL_S - 5
    assert poll(hub, req).status_code == 200
    hub.clock[0] += 6
    assert poll(hub, req).status_code == 404


def test_wrong_secret_still_fails_after_delivery(hub):
    req = new(hub)
    accept(hub, req)
    assert poll(hub, req).status_code == 200
    r = poll(hub, req, secret="z" * 43)
    assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"


def test_accept_does_not_hold_lock_during_slow_write(hub, monkeypatch):
    ctx = hub.app.state.ctx
    req = new(hub)
    seen = []
    real = ctx.pairing._ensure_device

    def spy(*a):
        seen.append(ctx.pairing._lock.locked())
        return real(*a)

    monkeypatch.setattr(ctx.pairing, "_ensure_device", spy)
    assert accept(hub, req).status_code == 200
    assert seen == [False]


def test_failed_accept_leaves_request_pending(hub, monkeypatch):
    ctx = hub.app.state.ctx
    req = new(hub)
    real = ctx.pairing._ensure_device
    monkeypatch.setattr(ctx.pairing, "_ensure_device", lambda *a: (_ for _ in ()).throw(RuntimeError("disco")))
    with pytest.raises(RuntimeError):
        accept(hub, req)
    monkeypatch.setattr(ctx.pairing, "_ensure_device", real)
    assert accept(hub, req).status_code == 200


def test_key_is_not_kept_in_pairing_memory_after_grace(hub):
    req = new(hub)
    accept(hub, req)
    ctx = hub.app.state.ctx
    key = poll(hub, req).json()["key"]
    assert key in [r.key for r in ctx.pairing._reqs.values()]  # durante la gracia, para los reintentos
    hub.clock[0] += pairing.GRACE_S + 1
    ctx.pairing.purge()
    assert not ctx.pairing._reqs


def test_pending_status_before_accept(hub):
    req = new(hub)
    j = poll(hub, req).json()
    assert j == {"status": "pending", "expires_in": 600}
    hub.clock[0] += 100
    assert poll(hub, req).json()["expires_in"] == 500


def test_wrong_secret_is_uniform_404_and_counts_failure(hub):
    req = new(hub)
    r_bad = poll(hub, req, secret="z" * 43)
    r_missing = hub.anon.get(f"/api/pairing/requests/{req['id']}")
    r_nonexistent = hub.anon.get("/api/pairing/requests/nope", headers={PAIRING_HDR: req["secret"]})
    for r in (r_bad, r_missing, r_nonexistent):
        assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"
    assert r_bad.json() == r_missing.json() == r_nonexistent.json()
    assert hub.auth.pair_fails["testclient"][0] == 3
    assert poll(hub, req).status_code == 429  # bloqueado tras 3 fallos


def test_good_poll_resets_failures(hub):
    req = new(hub)
    poll(hub, req, secret="z" * 43)
    assert poll(hub, req).status_code == 200
    assert hub.auth.pair_fails == {}


def test_code_alone_cannot_collect_before_expiry(hub):
    req = new(hub)
    accept(hub, req)
    r = hub.anon.get(f"/api/pairing/requests/{req['id']}", headers={PAIRING_HDR: req["code"]})
    assert r.status_code == 404 and "key" not in r.text
    assert poll(hub, req).json()["key"]  # el dueño del secreto sí (si no está bloqueado)


def test_secret_not_accepted_in_query_or_authorization(hub):
    req = new(hub)
    r = hub.anon.get(f"/api/pairing/requests/{req['id']}?secret={req['secret']}")
    assert r.status_code == 404
    hub.clock[0] += 4000
    r = hub.anon.get(f"/api/pairing/requests/{req['id']}", headers={"Authorization": f"Bearer {req['secret']}"})
    assert r.status_code == 404


def test_reject(hub):
    req = new(hub)
    r = hub.session.post(f"/api/pairing/pending/{req['id']}/reject")
    assert r.status_code == 200 and r.json() == {"id": req["id"], "rejected": True}
    assert hub.session.get("/api/pairing/pending").json() == []
    g = poll(hub, req)
    assert g.status_code == 200 and g.json() == {"status": "rejected"} and "key" not in g.text
    assert poll(hub, req).status_code == 404  # se entrega una vez y se borra
    cfg = yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert sorted(cfg["devices"]) == ["deck", "pc"]  # nada creado


def test_reject_and_accept_unknown_request(hub):
    for path, kw in [("accept", {"json": {"code": "123456"}}), ("reject", {})]:
        r = hub.session.post(f"/api/pairing/pending/inexistente/{path}", **kw)
        assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"


def test_accept_wrong_code_is_refused_and_locks_after_3(hub):
    req = new(hub)
    wrong = "000000" if req["code"] != "000000" else "111111"
    for left in (2, 1):
        r = accept(hub, req, c=wrong)
        assert r.status_code == 400 and code(r) == "err.pairing.code_mismatch"
        assert r.json()["detail"]["params"] == {"remaining": left}
    r = accept(hub, req, c=wrong)
    assert r.status_code == 400 and r.json()["detail"]["params"] == {"remaining": 0}
    assert hub.session.get("/api/pairing/pending").json() == []  # solicitud anulada
    assert accept(hub, req).status_code == 409  # anulada: ya no está pendiente
    assert poll(hub, req).json() == {"status": "rejected"}
    cfg = yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert sorted(cfg["devices"]) == ["deck", "pc"]


@pytest.mark.parametrize("body", [{}, {"code": 123456}, {"code": None}, {"code": ""}])
def test_accept_requires_code_in_body(hub, body):
    req = new(hub)
    r = hub.session.post(f"/api/pairing/pending/{req['id']}/accept", json=body)
    assert r.status_code == 400 and code(r) == "err.pairing.code_mismatch"


def test_accept_twice_is_409(hub):
    req = new(hub)
    assert accept(hub, req).status_code == 200
    r = accept(hub, req)
    assert r.status_code == 409 and code(r) == "err.pairing.not_pending"
    assert hub.session.post(f"/api/pairing/pending/{req['id']}/reject").status_code == 409


def test_accept_existing_non_http_name_is_409(hub):
    req = new(hub, name="pc")
    r = accept(hub, req)
    assert r.status_code == 409 and code(r) == "err.pairing.device_not_http"
    assert r.json()["detail"]["params"] == {"name": "pc"}
    cfg = yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert sorted(cfg["devices"]) == ["deck", "pc"] and cfg["devices"]["pc"]["user"] == "u"
    assert len(hub.session.get("/api/pairing/pending").json()) == 1  # sigue pendiente: se puede rechazar


def test_accept_existing_http_device_is_reused_and_key_regenerated_on_pickup(hub):
    old = hub.session.post("/api/devices/deck/apikey").json()["key"]
    req = new(hub, name="STEAM DECK", os_="windows")
    j = accept(hub, req).json()
    assert j["device"] == "deck" and j["created"] is False and j["name"] == "Steam Deck"
    cfg = yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert cfg["devices"]["deck"] == {"name": "Steam Deck", "http": True, "os": "linux"}  # config intacta
    assert sorted(cfg["devices"]) == ["deck", "pc"]
    # hasta que el dispositivo recoge, la key vieja sigue valiendo
    assert hub.anon.get("/api/games", headers={"Authorization": f"Bearer {old}"}).status_code == 200
    new_key = poll(hub, req).json()["key"]
    assert new_key != old
    anon2 = TestClient(hub.app)
    assert anon2.get("/api/games", headers={"Authorization": f"Bearer {new_key}"}).status_code == 200
    assert anon2.get("/api/games", headers={"Authorization": f"Bearer {old}"}).status_code == 401


def _cfg(hub):
    return yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))


def test_accept_windows_request_creates_windows_device_that_accepts_drive_paths(hub):
    req = new(hub, name="PC Windows", os_="windows")
    dev = accept(hub, req).json()["device"]
    assert _cfg(hub)["devices"][dev] == {"name": "PC Windows", "http": True, "os": "windows"}
    for raw in ("C:/Prueba", "C:\\Prueba"):
        cfg = _cfg(hub)
        cfg["games"] = {"w": {"name": f"W{len(raw)}", "devices": [dev], "paths": {dev: raw}}}
        cfg_ok, errs = validate_config(cfg)
        assert errs == {}, errs
        assert cfg_ok.games["w"].paths[dev] == "C:/Prueba"


def test_accept_existing_http_device_without_games_updates_os(hub):
    cfg = _cfg(hub)
    cfg["devices"]["vacio"] = {"name": "Vacio", "http": True, "os": "linux"}
    (hub.tmp / "config" / "config.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    req = new(hub, name="vacio", os_="windows")
    j = accept(hub, req).json()
    assert j["device"] == "vacio" and j["created"] is False
    cfg = _cfg(hub)
    assert cfg["devices"]["vacio"] == {"name": "Vacio", "http": True, "os": "windows"}
    assert validate_config(cfg)[1] == {}


def test_accept_existing_http_device_keeps_os_if_game_paths_would_become_invalid(hub):
    # `deck` es linux y su juego usa «/d»: pasar a windows invalidaría la ruta, así que no se toca
    req = new(hub, name="Steam Deck", os_="windows")
    assert accept(hub, req).status_code == 200
    cfg = _cfg(hub)
    assert cfg["devices"]["deck"]["os"] == "linux" and cfg["games"]["g1"]["paths"]["deck"] == "/d"
    assert validate_config(cfg)[1] == {}


@pytest.mark.parametrize("agent", ["client", "deck"])
def test_accept_new_device_stores_agent(hub, agent):
    req = new(hub, name="Nuevo", agent=agent)
    dev = accept(hub, req).json()["device"]
    assert _cfg(hub)["devices"][dev] == {"name": "Nuevo", "http": True, "os": "linux", "agent": agent}
    assert validate_config(_cfg(hub))[1] == {}


def test_accept_new_device_without_agent_has_none_and_is_not_serialized(hub):
    req = new(hub, name="Viejo")
    dev = accept(hub, req).json()["device"]
    assert "agent" not in _cfg(hub)["devices"][dev]
    cfg, errs = validate_config(_cfg(hub))
    assert errs == {} and cfg.devices[dev].agent is None


@pytest.mark.parametrize("agent", ["macos", "", 3, "CLIENT", ["client"]])
def test_invalid_agent_is_400(hub, agent):
    r = hub.anon.post("/api/pairing/requests", json={"name": "Deck", "os": "linux", "agent": agent})
    assert r.status_code == 400 and code(r) == "err.pairing.agent_invalid"


def test_explicit_null_agent_is_accepted(hub):
    r = hub.anon.post("/api/pairing/requests", json={"name": "Deck", "os": "linux", "agent": None})
    assert r.status_code == 201


def test_rebind_existing_http_device_updates_agent(hub):
    assert accept(hub, new(hub, name="Steam Deck", agent="deck")).status_code == 200
    assert _cfg(hub)["devices"]["deck"]["agent"] == "deck"
    assert accept(hub, new(hub, name="Steam Deck", agent="client")).status_code == 200
    assert _cfg(hub)["devices"]["deck"]["agent"] == "client"
    assert validate_config(_cfg(hub))[1] == {}


def test_rebind_without_agent_keeps_existing(hub):
    assert accept(hub, new(hub, name="Steam Deck", agent="deck")).status_code == 200
    assert accept(hub, new(hub, name="Steam Deck")).status_code == 200
    assert _cfg(hub)["devices"]["deck"]["agent"] == "deck"


def test_rebind_updates_agent_even_if_os_cannot_change(hub):
    # os windows invalidaría la ruta «/d»: el os se conserva pero el agent sí se actualiza
    assert accept(hub, new(hub, name="Steam Deck", os_="windows", agent="client")).status_code == 200
    d = _cfg(hub)["devices"]["deck"]
    assert d["os"] == "linux" and d["agent"] == "client"


def test_rebind_changes_os_and_agent_in_one_save(hub, monkeypatch):
    cfg = _cfg(hub)
    cfg["devices"]["vacio"] = {"name": "Vacio", "http": True, "os": "linux"}
    (hub.tmp / "config" / "config.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    from app.shared.config.store import ConfigStore

    calls = []
    real = ConfigStore.save
    monkeypatch.setattr(ConfigStore, "save", lambda self, base, c: calls.append(1) or real(self, base, c))
    assert accept(hub, new(hub, name="vacio", os_="windows", agent="client")).status_code == 200
    assert len(calls) == 1
    assert _cfg(hub)["devices"]["vacio"] == {"name": "Vacio", "http": True, "os": "windows", "agent": "client"}


def test_accept_existing_http_device_same_os_changes_nothing(hub):
    before = _cfg(hub)
    req = new(hub, name="Steam Deck", os_="linux")
    assert accept(hub, req).status_code == 200
    assert _cfg(hub) == before


def test_pickup_after_device_removed_from_config_is_404(hub):
    req = new(hub)
    dev = accept(hub, req).json()["device"]
    snap = hub.app.state.ctx.store.snapshot()
    cfg = snap.cfg.model_copy(deep=True)
    del cfg.devices[dev]
    hub.app.state.ctx.store.save(snap.version, cfg)
    r = poll(hub, req)
    assert r.status_code == 404 and not list((hub.tmp / "data" / "profile").rglob(f"devices/{dev}.enc"))


def test_two_requests_same_new_name_second_accept_reuses(hub):
    a, b = new(hub, name="Nueva"), new(hub, name="nueva")
    ja = accept(hub, a).json()
    jb = accept(hub, b).json()
    assert ja["created"] is True and jb["created"] is False and jb["device"] == ja["device"]


def test_pending_codes_are_unique(hub, monkeypatch):
    seq = iter([5, 5, 5, 7])
    monkeypatch.setattr(pairing.secrets, "randbelow", lambda n: next(seq))
    a = new(hub, name="A")
    b = new(hub, name="B")
    assert a["code"] == "000005" and b["code"] == "000007"


def test_id_is_ascii_prefix_plus_salt_and_not_reserved(hub):
    req = new(hub, name="Cubierta de Vapor ñandú")
    dev = accept(hub, req).json()["device"]
    assert re.fullmatch(r"cubierta-de-vapor-nandu-[0-9a-f]{8}", dev)
    req = new(hub, name="日本語")
    dev = accept(hub, req).json()["device"]
    assert re.fullmatch(r"device-[0-9a-f]{8}", dev)


def test_accept_keeps_comments_and_other_edits_work(hub):
    path = hub.tmp / "config" / "config.yaml"
    path.write_text("# mi config\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
    ctx = hub.app.state.ctx
    base = ctx.store.snapshot().version
    req = new(hub)
    accept(hub, req)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# mi config") and "Deck nueva" in text
    snap = hub.session.get("/api/config").json()
    assert snap["version"] != base and any(d["name"] == "Deck nueva" for d in snap["config"]["devices"].values())
    # la edición con la versión antigua choca (409 normal); con la nueva pasa
    cfg = snap["config"]
    r = hub.session.put("/api/config", json={"base_version": base, "config": cfg})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "err.main.config_changed"
    cfg["max_versions"] = 7
    r = hub.session.put("/api/config", json={"base_version": snap["version"], "config": cfg})
    assert r.status_code == 200
    assert (
        "Deck nueva" in path.read_text(encoding="utf-8")
        and yaml.safe_load(path.read_text(encoding="utf-8"))["max_versions"] == 7
    )
    assert list(ctx.store.list_backups())  # se hizo copia de seguridad antes de escribir


def test_accept_with_invalid_config_file_is_500(hub):
    req = new(hub)
    (hub.tmp / "config" / "config.yaml").write_text("devices: [", encoding="utf-8")
    r = accept(hub, req)
    assert r.status_code == 500 and code(r) == "err.main.config_file_invalid"
    assert len(hub.session.get("/api/pairing/pending").json()) == 1


def test_accept_retries_on_concurrent_config_change(hub, monkeypatch):
    from app.shared.config.store import Conflict, ConfigStore

    real = ConfigStore.save
    n = [0]

    def flaky(self, base, cfg):
        n[0] += 1
        if n[0] == 1:
            raise Conflict("otra")
        return real(self, base, cfg)

    monkeypatch.setattr(ConfigStore, "save", flaky)
    assert accept(hub, new(hub)).status_code == 200 and n[0] == 2


def test_accept_gives_409_if_config_keeps_changing(hub, monkeypatch):
    from app.shared.config.store import Conflict, ConfigStore

    def always(self, base, cfg):
        raise Conflict("otra")

    monkeypatch.setattr(ConfigStore, "save", always)
    r = accept(hub, new(hub))
    assert r.status_code == 409 and code(r) == "err.main.config_changed"


# ---- secretos fuera de logs y errores ----
def test_no_secrets_in_logs_or_error_bodies(hub, caplog):
    caplog.set_level(logging.DEBUG)
    req = new(hub)
    bad = poll(hub, req, secret="s" * 43)
    accept(hub, req, c="000000" if req["code"] != "000000" else "111111")
    acc = accept(hub, req)
    key = poll(hub, req).json()["key"]
    poll(hub, req)
    hub.session.get("/api/pairing/pending")
    logs = "\n".join(r.getMessage() for r in caplog.records)
    for secret in (req["secret"], key, "s" * 43):
        assert secret not in logs
    assert req["secret"] not in bad.text and req["secret"] not in acc.text and key not in acc.text


def test_no_secrets_in_validation_errors(hub):
    r = hub.anon.post("/api/pairing/requests", json={"name": "", "os": "linux", "secret": "abc123"})
    assert "abc123" not in r.text


# ---- tokens de vinculación de un solo uso (web -> `checkpoint-client link <URL> --token <t>`) ----
TOKEN_HDR = "X-Pairing-Token"


def mint(hub, name="Portátil", client=None, **kw):
    return (client or hub.session).post("/api/pairing/pending/tokens", json={"name": name}, **kw)


def new_token(hub, **kw):
    r = mint(hub, **kw)
    assert r.status_code == 201, r.text
    return r.json()


def redeem(hub, token, os_="linux", agent=None, client=None):
    body = {"os": os_}
    if agent is not None:
        body["agent"] = agent
    headers = {} if token is None else {TOKEN_HDR: token}
    return (client or hub.anon).post("/api/pairing/redeem", json=body, headers=headers)


def token_status(hub, tok, client=None):
    return (client or hub.session).get(f"/api/pairing/pending/tokens/{tok['id']}")


def test_token_create_shape_and_no_store(hub):
    r = mint(hub)
    assert r.status_code == 201 and r.headers["cache-control"] == "no-store"
    j = r.json()
    assert set(j) == {"id", "token", "expires_in"} and j["expires_in"] == 600
    assert len(j["token"]) >= 43 and j["token"] != j["id"]
    assert token_status(hub, j).json() == {"status": "pending", "name": "Portátil", "expires_in": 600}


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "a/b"}, {"name": 5}, {}])
def test_token_invalid_name_is_400(hub, body):
    r = hub.session.post("/api/pairing/pending/tokens", json=body)
    assert r.status_code == 400 and code(r) == "err.pairing.name_invalid"


def test_token_redeem_creates_device_with_web_name_and_key_works(hub):
    tok = new_token(hub, name="Portátil salón")
    r = redeem(hub, tok["token"], os_="windows", agent="client")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    j = r.json()
    assert set(j) == {"device", "name", "key"} and re.fullmatch(r"portatil-salon-[0-9a-f]{8}", j["device"])
    assert j["name"] == "Portátil salón"
    assert j["key"].startswith("ckd_") and apikey.is_well_formed_device(j["key"])
    cfg = yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert cfg["devices"][j["device"]] == {"name": "Portátil salón", "http": True, "os": "windows", "agent": "client"}
    ping = hub.anon.get("/api/hook/ping", headers={"Authorization": f"Bearer {j['key']}"})
    assert ping.json()["device"] == j["device"]
    assert hub.auth.pair_fails == {}
    s = token_status(hub, tok).json()
    assert s["status"] == "linked" and s["name"] == "Portátil salón" and s["expires_in"] == 600


def test_token_redeem_reuses_existing_http_device(hub):
    tok = new_token(hub, name="steam deck")
    j = redeem(hub, tok["token"]).json()
    assert j["device"] == "deck" and j["name"] == "steam deck" and apikey.is_well_formed_device(j["key"])
    old = j["key"]
    new_key = redeem(hub, new_token(hub, name="steam deck")["token"]).json()["key"]
    ping = lambda k: hub.anon.get("/api/hook/ping", headers={"Authorization": f"Bearer {k}"})  # noqa: E731
    assert ping(old).status_code in (401, 403)
    assert ping(new_key).status_code == 200


def test_token_is_not_linked_until_the_key_exists(hub, monkeypatch):
    tok = new_token(hub)
    seen = []
    real = apikey.device_create

    def spy(user, device):
        seen.append(token_status(hub, tok).json()["status"])
        return real(user, device)

    monkeypatch.setattr(apikey, "device_create", spy)
    assert redeem(hub, tok["token"]).status_code == 200
    assert seen == ["pending"]  # mientras se crea la key la web aún no lo ve vinculado
    assert token_status(hub, tok).json()["status"] == "linked"


def test_token_redeem_failure_in_key_creation_leaves_token_redeemable(hub, monkeypatch):
    tok = new_token(hub)
    real = apikey.device_create

    def boom(user, device):
        raise OSError("disco")

    monkeypatch.setattr(apikey, "device_create", boom)
    with pytest.raises(OSError):
        redeem(hub, tok["token"])
    assert token_status(hub, tok).json()["status"] == "pending"
    monkeypatch.setattr(apikey, "device_create", real)
    assert redeem(hub, tok["token"]).status_code == 200


def test_token_cannot_be_redeemed_twice_while_the_key_is_being_created(hub, monkeypatch):
    tok = new_token(hub)
    real = apikey.device_create
    inner = []

    def spy(user, device):
        inner.append(redeem(hub, tok["token"]).status_code)
        return real(user, device)

    monkeypatch.setattr(apikey, "device_create", spy)
    assert redeem(hub, tok["token"]).status_code == 200
    assert inner == [404]


def test_token_redeem_existing_non_http_name_is_409_and_token_survives(hub):
    tok = new_token(hub, name="PC")
    r = redeem(hub, tok["token"])
    assert r.status_code == 409 and code(r) == "err.pairing.device_not_http"
    assert token_status(hub, tok).json()["status"] == "pending"


def test_token_is_single_use(hub):
    tok = new_token(hub)
    assert redeem(hub, tok["token"]).status_code == 200
    r = redeem(hub, tok["token"])
    assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"
    assert hub.auth.pair_fails["testclient"][0] == 1


def test_token_expired_fails_and_status_says_expired(hub):
    tok = new_token(hub)
    hub.clock[0] += 599
    assert token_status(hub, tok).json()["expires_in"] == 1
    hub.clock[0] += 2
    r = redeem(hub, tok["token"])
    assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"
    assert token_status(hub, tok).json() == {"status": "expired", "name": "Portátil", "expires_in": 0}


def test_token_revoked_fails_and_status_is_404(hub):
    tok = new_token(hub)
    r = hub.session.delete(f"/api/pairing/pending/tokens/{tok['id']}")
    assert r.status_code == 204
    assert hub.session.delete(f"/api/pairing/pending/tokens/{tok['id']}").status_code == 204  # idempotente
    assert redeem(hub, tok["token"]).status_code == 404
    r = token_status(hub, tok)
    assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"


def test_token_errors_are_uniform_count_failures_and_block_ip(hub):
    tok = new_token(hub)
    used = new_token(hub, name="Otro")
    redeem(hub, used["token"])
    r_used = redeem(hub, used["token"])
    r_bad = redeem(hub, "z" * 43)
    r_missing = redeem(hub, None)
    for r in (r_used, r_bad, r_missing):
        assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"
    assert r_used.json() == r_bad.json() == r_missing.json()
    assert hub.auth.pair_fails["testclient"][0] == 3
    r = redeem(hub, tok["token"])  # ni el token bueno pasa mientras dura el bloqueo
    assert r.status_code == 429 and code(r) == "err.main.too_many_attempts" and int(r.headers["retry-after"]) > 0
    assert token_status(hub, tok).json()["status"] == "pending"


@pytest.mark.parametrize("body", [{"os": "macos"}, {"os": "linux", "agent": "nope"}, {}])
def test_token_redeem_validates_os_and_agent(hub, body):
    tok = new_token(hub)
    r = hub.anon.post("/api/pairing/redeem", json=body, headers={TOKEN_HDR: tok["token"]})
    assert r.status_code == 400 and code(r) in ("err.pairing.os_invalid", "err.pairing.agent_invalid")
    assert token_status(hub, tok).json()["status"] == "pending"


def test_token_live_cap(hub):
    for i in range(pairing.MAX_PENDING):
        new_token(hub, name=f"D{i}")
    r = mint(hub, name="Uno más")
    assert r.status_code == 503 and code(r) == "err.pairing.busy" and int(r.headers["retry-after"]) > 0
    hub.clock[0] += 601  # caducados: dejan sitio
    assert mint(hub, name="Uno más").status_code == 201


def test_expired_tokens_are_purged_later(hub):
    tok = new_token(hub)
    hub.clock[0] += 2 * pairing.TTL_S + 1
    hub.app.state.ctx.pairing.purge()
    assert token_status(hub, tok).status_code == 404


def test_token_session_endpoints_need_session_and_origin(hub):
    tok = new_token(hub)
    for method, path, kw in [
        ("post", "/api/pairing/pending/tokens", {"json": {"name": "x"}}),
        ("get", f"/api/pairing/pending/tokens/{tok['id']}", {}),
        ("delete", f"/api/pairing/pending/tokens/{tok['id']}", {}),
    ]:
        r = getattr(hub.anon, method)(path, **kw)
        assert r.status_code == 401 and code(r) == "err.main.session_required", path
    bad = {"Origin": "http://evil.example"}
    assert mint(hub, headers=bad).status_code == 403
    assert hub.session.delete(f"/api/pairing/pending/tokens/{tok['id']}", headers=bad).status_code == 403
    assert token_status(hub, tok).json()["status"] == "pending"


def test_token_never_stored_nor_logged(hub, caplog):
    caplog.set_level(logging.DEBUG)
    tok = new_token(hub)
    bad = redeem(hub, "s" * 43)
    key = redeem(hub, tok["token"]).json()["key"]
    st = token_status(hub, tok)
    logs = "\n".join(r.getMessage() for r in caplog.records)
    for secret in (tok["token"], key, "s" * 43):
        assert secret not in logs
    svc = hub.app.state.ctx.pairing
    assert tok["token"] not in repr(vars(svc)) and key not in repr(vars(svc))
    assert svc._toks
    for t in svc._toks.values():  # _Tok usa __slots__: vars() no los ve
        assert t.token_hash == pairing._hash(tok["token"]) and t.token_hash != tok["token"]
        assert all(getattr(t, a) not in (tok["token"], key) for a in t.__slots__)
    assert tok["token"] not in bad.text and tok["token"] not in st.text


def test_slow_steps_are_timed_in_debug_log(hub, caplog):
    caplog.set_level(logging.DEBUG, logger="checkpoint.api")
    req = new(hub)
    accept(hub, req)
    poll(hub, req)
    text = caplog.text
    for part in (
        "accept espera del cerrojo",
        "copia de seguridad",
        "atomic_write",
        "validate_config",
        "mutate",
        "apikey: cifrado",
        "status _cfg()",
    ):
        assert part in text, part


# ---- concurrencia
def _threads(*fns):
    import threading

    out = [None] * len(fns)

    def run(i, f):
        out[i] = f()

    ts = [threading.Thread(target=run, args=(i, f)) for i, f in enumerate(fns)]
    [t.start() for t in ts]
    [t.join(30) for t in ts]
    return out


def test_concurrent_polls_get_one_key_and_one_device_create(hub, monkeypatch):
    import time

    calls = []
    real = apikey.device_create

    def slow(u, d):
        calls.append(d)
        time.sleep(0.5)
        return real(u, d)

    monkeypatch.setattr(apikey, "device_create", slow)
    req = new(hub)
    accept(hub, req)
    clients = [TestClient(hub.app) for _ in range(3)]
    res = _threads(*[lambda c=c: poll(hub, req, client=c) for c in clients])
    assert [r.status_code for r in res] == [200, 200, 200]
    assert len({r.json()["key"] for r in res}) == 1
    assert len(calls) == 1


def test_concurrent_double_accept_one_200_one_409(hub, monkeypatch):
    import time

    ctx = hub.app.state.ctx
    real = ctx.pairing._ensure_device

    def slow(*a):
        time.sleep(0.5)
        return real(*a)

    monkeypatch.setattr(ctx.pairing, "_ensure_device", slow)
    req = new(hub)
    s2 = TestClient(hub.app)
    assert s2.post("/api/login", json={"user": "admin", "password": PW}).status_code == 200
    body = {"code": req["code"]}
    res = _threads(
        lambda: hub.session.post(f"/api/pairing/pending/{req['id']}/accept", json=body),
        lambda: s2.post(f"/api/pairing/pending/{req['id']}/accept", json=body),
    )
    assert sorted(r.status_code for r in res) == [200, 409]
    cfg = yaml.safe_load((hub.tmp / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert sum(1 for d in cfg["devices"].values() if d["name"] == "Deck nueva") == 1


def test_accept_and_reject_concurrent_one_wins(hub, monkeypatch):
    import time

    ctx = hub.app.state.ctx
    real = ctx.pairing._ensure_device
    monkeypatch.setattr(ctx.pairing, "_ensure_device", lambda *a: (time.sleep(0.5), real(*a))[1])
    req = new(hub)

    def reject():
        time.sleep(0.2)  # accept ya está escribiendo
        return hub.session.post(f"/api/pairing/pending/{req['id']}/reject")

    res = _threads(lambda: accept(hub, req), reject)
    assert [r.status_code for r in res] == [200, 409]
    assert poll(hub, req).json()["status"] == "accepted"


def test_poll_during_accepting_is_pending(hub, monkeypatch):
    import time

    ctx = hub.app.state.ctx
    real = ctx.pairing._ensure_device
    monkeypatch.setattr(ctx.pairing, "_ensure_device", lambda *a: (time.sleep(0.6), real(*a))[1])
    req = new(hub)

    def mid_poll():
        time.sleep(0.2)
        return poll(hub, req)

    res = _threads(lambda: accept(hub, req), mid_poll)
    assert res[0].status_code == 200
    assert res[1].status_code == 200 and res[1].json()["status"] == "pending"


def test_accept_when_request_vanishes_during_write_is_404(hub, monkeypatch):
    ctx = hub.app.state.ctx
    real = ctx.pairing._ensure_device

    def expire(*a):
        out = real(*a)
        hub.clock[0] += pairing.TTL_S + 1  # caduca mientras se escribía
        ctx.pairing.purge()
        return out

    monkeypatch.setattr(ctx.pairing, "_ensure_device", expire)
    req = new(hub)
    r = accept(hub, req)
    assert r.status_code == 404 and code(r) == "err.pairing.request_unknown"
