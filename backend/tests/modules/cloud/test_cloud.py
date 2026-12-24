"""API de «Copias en la nube»: estado, probar, guardar, activar y política al borrar."""

import logging
import time
from unittest.mock import ANY

import pytest
from fastapi.testclient import TestClient

from app.core import settings as core
from app.main import create_app
from app.shared.api.auth import Auth
from app.shared.cloud import client
from app.shared.cloud import settings as cloud
from cloud_fakes import ACCESS, SECRET, ErrorPool, MotoPool, make_bucket, start_moto

PW = "secreto-de-prueba"


@pytest.fixture(scope="module")
def endpoint():
    server, url = start_moto()
    yield url
    server.stop()


@pytest.fixture
def anon(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "CONFIG_PATH", tmp_path / "config" / "config.yaml")
    monkeypatch.setattr(core, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(core, "STATIC_DIR", tmp_path / "static")
    monkeypatch.setattr(client, "new_pool", MotoPool)
    return TestClient(create_app(Auth("admin", PW, 1, rounds=4)))


@pytest.fixture
def api(anon):
    assert anon.post("/api/login", json={"user": "admin", "password": PW}).status_code == 200
    return anon


@pytest.fixture
def conn(endpoint):
    return {
        "endpoint": endpoint,
        "region": "auto",
        "bucket": make_bucket(endpoint),
        "access_key": ACCESS,
        "secret_key": SECRET,
    }


NOTHING = {"count": 0, "size": 0, "last_upload": None, "done": 0, "total": 0, "pending": 0, "error": None}

NO_RECOVERY = {"state": "idle", "done": 0, "total": 0, "damaged": 0, "error": None}


def code(r):
    return r.json()["detail"]["code"]


def stored():
    return cloud.path().read_bytes()


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/cloud"),
        ("post", "/api/cloud/test"),
        ("put", "/api/cloud/connection"),
        ("put", "/api/cloud/enabled"),
        ("put", "/api/cloud/on-delete"),
        ("post", "/api/cloud/retry"),
        ("get", "/api/cloud/recovery"),
        ("post", "/api/cloud/recovery"),
    ],
)
def test_sin_sesion_401(anon, method, path):
    assert getattr(anon, method)(path).status_code == 401


def test_estado_inicial(api):
    assert api.get("/api/cloud").json() == {
        "enabled": False,
        "endpoint": "",
        "region": "",
        "bucket": "",
        "on_delete": "delete",
        "has_keys": False,
        "configured": False,
        "status": {"state": "unconfigured", **NOTHING},
        "recovery": NO_RECOVERY,
    }


def test_probar_no_guarda(api, conn):
    api.get("/api/cloud")
    before = stored()
    r = api.post("/api/cloud/test", json=conn)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert stored() == before


def test_guardar_sin_devolver_ni_registrar_las_claves(api, conn, caplog):
    caplog.set_level(logging.DEBUG)
    r = api.put("/api/cloud/connection", json=conn)
    assert r.status_code == 200
    assert r.json() == {
        "enabled": False,
        "endpoint": conn["endpoint"],
        "region": "auto",
        "bucket": conn["bucket"],
        "on_delete": "delete",
        "has_keys": True,
        "configured": True,
        "status": {"state": "off", **NOTHING},
        "recovery": NO_RECOVERY,
    }
    for text in (r.text, api.get("/api/cloud").text, caplog.text, stored().decode()):
        assert ACCESS not in text and SECRET not in text


def test_claves_omitidas_usan_las_guardadas(api, conn):
    assert api.put("/api/cloud/connection", json=conn).status_code == 200
    short = {k: v for k, v in conn.items() if not k.endswith("_key")}
    assert api.post("/api/cloud/test", json=short).status_code == 200
    assert api.put("/api/cloud/connection", json={**short, "access_key": "", "secret_key": None}).status_code == 200
    assert cloud.load().secret_key == SECRET


def test_cambiar_de_direccion_exige_las_claves(api, conn, monkeypatch):
    assert api.put("/api/cloud/connection", json=conn).status_code == 200
    before = stored()
    pool = MotoPool()
    monkeypatch.setattr(client, "new_pool", lambda: pool)
    body = {"endpoint": "https://otro.example.com", "region": "auto", "bucket": conn["bucket"]}
    for extra in ({}, {"access_key": ACCESS}, {"secret_key": SECRET}):
        for method, path in (("post", "/api/cloud/test"), ("put", "/api/cloud/connection")):
            r = getattr(api, method)(path, json={**body, **extra})
            assert r.status_code == 422 and code(r) == "err.cloud.keys_required"
    assert pool.calls == [] and stored() == before


def test_sin_claves_guardadas_hay_que_darlas(api, conn):
    r = api.post("/api/cloud/test", json={k: v for k, v in conn.items() if not k.endswith("_key")})
    assert r.status_code == 422 and code(r) == "err.cloud.keys_required"


def test_http_rechazado(api, conn):
    for method, path in (("post", "/api/cloud/test"), ("put", "/api/cloud/connection")):
        r = getattr(api, method)(path, json={**conn, "endpoint": "http://s3.example.com"})
        assert r.status_code == 422 and code(r) == "err.cloud.https_only"


def test_claves_no_ascii(api, conn):
    r = api.put("/api/cloud/connection", json={**conn, "secret_key": "contraseña"})
    assert r.status_code == 422 and code(r) == "err.cloud.bad_keys"


@pytest.mark.parametrize(
    "body", [{}, {"endpoint": 1, "bucket": "b"}, {"endpoint": "https://a", "bucket": "b", "access_key": 5}]
)
def test_cuerpo_no_valido(api, body):
    r = api.post("/api/cloud/test", json=body)
    assert r.status_code == 400 and code(r) == "err.cloud.body_invalid"


def test_si_la_prueba_falla_el_fichero_no_cambia(api, conn, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    assert api.put("/api/cloud/connection", json=conn).status_code == 200
    before = stored()
    monkeypatch.setattr(client, "new_pool", lambda: ErrorPool(403, "InvalidAccessKeyId"))
    r = api.put("/api/cloud/connection", json={**conn, "access_key": "otra", "secret_key": "clave"})
    assert r.status_code == 422 and code(r) == "err.cloud.bad_keys"
    assert stored() == before and SECRET not in r.text + caplog.text


def test_secreto_cambiado_dice_sin_claves_y_admite_nuevas(api, conn):
    assert api.put("/api/cloud/connection", json=conn).status_code == 200
    (core.CONFIG_PATH.parent / "hub.secret").write_text("0" * 64, encoding="utf-8")
    state = api.get("/api/cloud").json()
    assert state["has_keys"] is False and state["configured"] is False
    assert api.put("/api/cloud/connection", json=conn).json()["has_keys"] is True


def test_activar_exige_conexion(api, conn):
    r = api.put("/api/cloud/enabled", json={"enabled": True})
    assert r.status_code == 409 and code(r) == "err.cloud.not_configured"
    assert api.put("/api/cloud/enabled", json={"enabled": False}).status_code == 200
    api.put("/api/cloud/connection", json=conn)
    assert api.put("/api/cloud/enabled", json={"enabled": True}).json()["enabled"] is True
    assert api.put("/api/cloud/enabled", json={"enabled": False}).json()["enabled"] is False
    assert code(api.put("/api/cloud/enabled", json={"enabled": "si"})) == "err.cloud.body_invalid"


def test_politica_al_borrar(api):
    assert api.put("/api/cloud/on-delete", json={"on_delete": "keep"}).json()["on_delete"] == "keep"
    assert api.get("/api/cloud").json()["on_delete"] == "keep"
    r = api.put("/api/cloud/on-delete", json={"on_delete": "x"})
    assert r.status_code == 400 and code(r) == "err.cloud.body_invalid"


def test_fichero_danado_es_error_visible(api):
    cloud.path().parent.mkdir(parents=True, exist_ok=True)
    cloud.path().write_text("{roto", encoding="utf-8")
    r = api.get("/api/cloud")
    assert r.status_code == 500 and code(r) == "err.cloud.settings_unreadable"
    r = api.put("/api/cloud/on-delete", json={"on_delete": "keep"})
    assert r.status_code == 500 and cloud.path().read_text(encoding="utf-8") == "{roto"


def wait_for(api, state):
    end = time.monotonic() + 10
    while (st := api.get("/api/cloud").json()["status"])["state"] != state:
        assert time.monotonic() < end, st
        time.sleep(0.02)
    return st


def test_activar_sube_lo_que_hay_y_reintentar_despierta(api, conn, monkeypatch):
    save = core.DATA_DIR / "hub/g1/s.sav"
    save.parent.mkdir(parents=True)
    save.write_text("uno", encoding="utf-8")
    with api:  # con el arranque y la parada del servidor
        assert api.put("/api/cloud/connection", json=conn).json()["status"]["state"] == "off"
        # recién activada no puede decir «al día»
        assert api.put("/api/cloud/enabled", json={"enabled": True}).json()["status"]["state"] == "uploading"
        st = wait_for(api, "idle")
        assert st["count"] == 1 and st["size"] > 0 and st["last_upload"].endswith("Z") and st["pending"] == 0

        monkeypatch.setattr(client, "new_pool", lambda: ErrorPool(403, "AccessDenied"))
        save.write_text("dos, distinto", encoding="utf-8")
        r = api.post("/api/cloud/retry")
        assert r.status_code == 200 and r.json()["status"]["state"] == "uploading"
        st = wait_for(api, "error")
        assert st["error"] == {"code": "err.cloud.forbidden", "params": {}} and st["pending"] == 1

        monkeypatch.setattr(client, "new_pool", MotoPool)
        api.post("/api/cloud/retry")
        assert wait_for(api, "idle")["error"] is None
        assert api.put("/api/cloud/enabled", json={"enabled": False}).json()["status"] == {
            **NOTHING,
            "state": "off",  # sigue diciendo lo que hay en la nube
            "count": 1,
            "size": ANY,
            "last_upload": ANY,
        }


def test_reintentar_apagada_no_arranca_nada(api):
    with api:
        assert api.post("/api/cloud/retry").json()["status"]["state"] == "unconfigured"
        assert api.app.state.ctx.cloud._thread is None
