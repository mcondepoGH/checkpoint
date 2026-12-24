"""La copia de una partida grande cede el paso: nada de lo que hace el usuario falla ni se pierde por ella."""

import asyncio
import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core import settings as core
from app.main import create_app
from app.shared.api.auth import Auth
from app.shared.cloud import archive, client
from app.shared.cloud import worker as worker_module
from app.shared.sync import engine, locking
from app.shared.users import history
from fakes import LocalTransport
from test_worker import (  # noqa: F401 (fixtures)
    SEEDED,
    V1,
    V2,
    clock,
    content,
    data,
    endpoint,
    keys,
    mk,
    pool,
    seed,
    status,
    w,
    wait,
)

BIG = "x" * (3 << 20)
OS = "windows" if os.name == "nt" else "linux"


def write_config(tmp_path, devices=("pc", "lap"), games=("g1", "g3")):
    every = {
        "pc": {"name": "PC", "local": True, "os": OS},
        "lap": {"name": "Portátil", "host": "192.0.2.10", "user": "u", "os": "linux"},
        "deck": {"name": "Deck", "http": True, "os": "linux"},
    }
    paths = {"pc": (tmp_path / "pc").as_posix(), "lap": "/l", "deck": "/d"}
    game = {"devices": list(devices), "paths": {d: paths[d] for d in devices}}
    raw = {"devices": {d: every[d] for d in devices}, "games": {g: {"name": g, **game} for g in games}}
    core.CONFIG_PATH.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")


@pytest.fixture
def web(data, tmp_path, monkeypatch):  # noqa: F811
    """La app con un equipo local y otro por SSH, y una partida grande en el hub. Sin su hilo de subida."""
    real = engine.get_transport
    lap = LocalTransport(tmp_path / "lap")
    monkeypatch.setattr(engine, "get_transport", lambda d: real(d) if d.local else lap)
    write_config(tmp_path)
    seed(data)
    for root in (data / "hub/g1", tmp_path / "pc", tmp_path / "lap/l"):
        mk(root, "s.sav", BIG)
    digest = engine.fingerprint(data / "hub/g1").hash
    engine.save_baseline(data, "g1", {"pc": digest, "lap": digest, "deck": digest, "hub": digest})
    c = TestClient(create_app(Auth("admin", "correct horse", 1, rounds=4)))
    assert c.post("/api/login", json={"user": "admin", "password": "correct horse"}).status_code == 200
    return c


@pytest.fixture
def copying(w, data, monkeypatch, tmp_path, clock):  # noqa: F811
    """Dentro del `with`, la copia de la partida grande está parada a mitad. Al salir comprueba que ha cedido, que no
    consta ningún fallo y que en una pasada posterior queda subida y completa."""

    @contextmanager
    def run():
        real, inside, over, calls = archive.copy_tree, threading.Event(), threading.Event(), []

        def parked(src, dst, check):
            seen = []

            def gate():
                check()
                seen.append(1)
                if len(calls) == 1 and len(seen) == 3:  # el fichero y su primer trozo ya han pasado
                    assert 0 < sum(p.stat().st_size for p in dst.rglob("*")) < len(BIG)
                    inside.set()
                    while not over.wait(0.005):
                        check()

            calls.append(src)
            real(src, dst, gate)

        monkeypatch.setattr(archive, "copy_tree", parked)
        t = threading.Thread(target=w.step, daemon=True)
        t.start()
        assert inside.wait(10) and calls == [data / "hub/g1"]
        try:
            yield
            t.join(10)
            assert not t.is_alive(), "la copia no ha cedido"
        finally:
            over.set()
        st = status(w)
        assert st["state"] == "uploading" and st["error"] is None and st["pending"] > 0
        assert "current/g1.zip" not in keys() and not list((data / "cloud").glob("tmp/*"))
        w.step()
        assert calls.count(data / "hub/g1") == 1  # no vuelve a la carga enseguida
        clock.now += worker_module.POLL
        w.step()
        now = (data / "hub/g1/s.sav").read_text(encoding="utf-8")
        assert content("current/g1.zip", tmp_path) == {"s.sav": now} and status(w)["state"] == "idle"

    return run


@pytest.mark.parametrize("device,folder", [("lap", "lap/l"), ("pc", "pc")])
def test_cerrar_el_juego_sincroniza(web, copying, data, tmp_path, device, folder):  # noqa: F811
    mk(tmp_path / folder, "s.sav", "recién jugado")
    with copying():
        asyncio.run(web.app.state.ctx.hooks.close_checkpoint("g1", device))
        wait(history.read)
    assert [(h["trigger"], h["result"]) for h in history.read()] == [("hook_closed", "ok")]
    assert (data / "hub/g1/s.sav").read_text(encoding="utf-8") == "recién jugado"


@pytest.mark.parametrize("route,params", [("manifest", {}), ("files", {"path": "s.sav"})])
def test_abrir_en_un_dispositivo_por_http(web, copying, tmp_path, route, params):
    write_config(tmp_path, devices=("lap", "deck"))
    key = web.post("/api/devices/deck/apikey").json()["key"]
    with copying():
        r = TestClient(web.app).get(
            f"/api/hook/g1/{route}", params={"device": "deck", **params}, headers={"Authorization": f"Bearer {key}"}
        )
    assert r.status_code == 200, r.text
    assert r.text == BIG if route == "files" else "s.sav" in r.text


def test_ciclo_programado(web, copying, tmp_path):
    mk(tmp_path / "pc", "s.sav", "nuevo")
    scheduler = web.app.state.ctx.scheduler
    with copying():
        asyncio.run(scheduler._cycle())
    assert scheduler.last_status["games"]["g1"] == "ok"


def test_sincronizar_desde_la_web(web, copying, tmp_path):
    mk(tmp_path / "pc", "s.sav", "nuevo")
    with copying():
        r = web.post("/api/sync/g1", json={})
        run = web.app.state.ctx.runs.get(r.json()["run_id"])
        wait(lambda: run.done)
    assert run.status["result"] == "ok"


def test_restaurar_una_version(web, copying, data):  # noqa: F811
    with copying():
        r = web.post("/api/versions/g1/restore", json={"version": V1, "source": "pc"})
    assert r.status_code == 200, r.text
    assert (data / "hub/g1/s.sav").read_text(encoding="utf-8") == "vieja pc"


def test_borrar_una_version(web, copying, data):  # noqa: F811
    with copying():
        r = web.delete(f"/api/versions/g1/{V2}")
    assert r.status_code == 200, r.text
    assert not (data / "versions/g1" / V2).exists()


def test_sincronizar_desde_la_cli_en_otro_proceso(web, copying, tmp_path):
    write_config(tmp_path, devices=("pc",))
    mk(tmp_path / "pc", "s.sav", "nuevo")
    with copying():
        r = subprocess.run(
            [sys.executable, "-m", "app.cli", "sync", "g1"],
            cwd=Path(core.__file__).parents[2],
            env={**os.environ, "CHECKPOINT_HOME_DIR": str(tmp_path), "CHECKPOINT_RUNTIME": "native"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
    assert r.returncode == 0, r.stdout + r.stderr


# --- el hilo de subida ---


def test_ceder_mientras_se_compara_tampoco_es_un_fallo(w, data, monkeypatch, clock):  # noqa: F811
    seed(data)
    mk(data, "hub/g2/s.sav", "dos")
    real, asked = archive.signature, []

    def signature(root, check):
        if not asked and "g1" in Path(root).parts:
            asked.append(1)
            (data / "locks/g1.lock.want").touch()  # alguien lo necesita
        return real(root, check)

    monkeypatch.setattr(archive, "signature", signature)
    w.step()
    assert keys() == {"current/g2.zip", "indice.json"}
    assert status(w)["state"] == "uploading" and status(w)["error"] is None
    clock.now += worker_module.POLL
    w.step()
    assert keys() == SEEDED | {"current/g2.zip"} and status(w)["state"] == "idle"


def test_lo_cedido_se_repite_en_la_misma_pasada_si_dura(w, data, monkeypatch, clock):  # noqa: F811
    """Con otras subidas de horas por delante, no espera a que terminen todas."""
    seed(data)
    mk(data, "hub/g2/s.sav", "dos")
    copy, upload, calls = archive.copy_tree, client.CloudClient.upload, []

    def copy_tree(src, dst, check):
        calls.append(src)
        if len(calls) == 1:
            (data / "locks/g1.lock.want").touch()
        copy(src, dst, check)

    def slow(self, key, *a, **k):
        clock.now += worker_module.POLL
        return upload(self, key, *a, **k)

    monkeypatch.setattr(archive, "copy_tree", copy_tree)
    monkeypatch.setattr(client.CloudClient, "upload", slow)
    w.step()
    assert calls[:3] == [data / "hub/g1", data / "hub/g2", data / "hub/g1"]
    assert keys() == SEEDED | {"current/g2.zip"} and status(w)["state"] == "idle"


def test_no_quedan_marcadores(w, data):  # noqa: F811
    seed(data)
    w.step()
    assert not [f for f in (data / "locks").iterdir() if f.suffix in (".yield", ".want")]


# --- quien espera ---


def orphan(web, data):  # noqa: F811
    mk(data, "hub/viejo/s.sav", "huérfano")
    (data / "locks").mkdir(exist_ok=True)
    (data / "locks/viejo.lock.yield").touch()
    (data / "locks/viejo.lock.want").touch()
    item = next(i for i in web.get("/api/orphans").json()["items"] if i.get("game") == "viejo")
    return {"id": item["id"], "token": item["token"]}


def to_trash(web, data):  # noqa: F811
    r = web.post("/api/orphans/trash", json={"items": [orphan(web, data)]})
    assert r.json()["moved"], r.text
    return r


def relocate(web, data):  # noqa: F811
    return web.post("/api/orphans/relocate", json={**orphan(web, data), "target": "g3"})


def from_trash(web, data):  # noqa: F811
    to_trash(web, data)
    entry = web.get("/api/orphans/trash").json()[0]
    return web.post("/api/orphans/trash/restore", json={"entry": entry["entry"], "item": entry["items"][0]["index"]})


def save_config(web, data):  # noqa: F811
    cur = web.get("/api/config").json()
    cfg = cur["config"]
    del cfg["devices"]["lap"]
    for g in cfg["games"].values():
        g["devices"].remove("lap")
        del g["paths"]["lap"]
    return web.put("/api/config", json={"base_version": cur["version"], "config": cfg})


def restore_config(web, data):  # noqa: F811
    assert save_config(web, data).status_code == 200
    name = web.get("/api/config/backups").json()[0]["name"]
    return web.post(
        "/api/config/restore", json={"base_version": web.get("/api/config").json()["version"], "name": name}
    )


def restore_version(web, data):  # noqa: F811
    return web.post("/api/versions/g1/restore", json={"version": V1, "source": "pc"})


def conflict(web, data):  # noqa: F811
    write_config(core.CONFIG_PATH.parents[1], devices=("lap", "deck"))
    key = web.post("/api/devices/deck/apikey").json()["key"]
    mk(data, "hub/g1/s.sav", "otra")
    manifest = [{"path": "s.sav", "sha256": "0" * 64, "size": 1, "mtime": 1}]
    r = TestClient(web.app).post("/api/hook/g1/fingerprint", json=manifest, headers={"Authorization": f"Bearer {key}"})
    assert r.json()["action"] == "conflict"
    return r


@pytest.mark.parametrize(
    "call", [to_trash, relocate, from_trash, save_config, restore_config, restore_version, conflict]
)
def test_nadie_espera_el_lock_en_el_bucle_asyncio(web, data, monkeypatch, call):  # noqa: F811
    real, taken = locking.acquire, []

    def acquire(path, *a, **k):
        try:
            asyncio.get_running_loop()
            taken.append((Path(path).name, "bucle"))
        except RuntimeError:
            taken.append((Path(path).name, "hilo"))
        return real(path, *a, **k)

    monkeypatch.setattr(locking, "acquire", acquire)
    r = call(web, data)
    assert r.status_code == 200, r.text
    assert taken and {where for _, where in taken} == {"hilo"}


@pytest.mark.parametrize("call", [to_trash, relocate])
def test_el_marcador_se_va_con_el_lock_de_un_juego_que_ya_no_existe(web, data, call):  # noqa: F811
    assert call(web, data).status_code == 200
    assert not list((data / "locks").glob("viejo.lock*"))
