"""«Recuperar de la nube»: baja lo que falta en este hub sin borrar ni sustituir nada."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone

import pytest
import yaml
from fastapi.testclient import TestClient

from app import cli
from app.core import settings as core
from app.main import create_app
from app.modules.cloud import recovery
from app.shared.api.auth import Auth
from app.shared.cloud import archive, client, index, queue
from app.shared.cloud import settings as cloud
from app.shared.cloud.worker import CloudWorker
from app.shared.config.models import parse_config
from app.shared.sync import locking, trash
from app.shared.sync.versions import prune_versions
from cloud_fakes import ACCESS, SECRET, ErrorPool, MotoPool, admin, make_bucket, start_moto

PW = "secreto-de-prueba"
V1, V2 = "2026-01-01_100000", "2026-02-03_040506"
A, B = "a" * 32, "b" * 32
RAW = {
    "devices": {"pc": {"name": "PC", "host": "h1", "user": "u", "os": "linux"}},
    "games": {
        "g1": {"name": "Uno", "devices": ["pc"], "paths": {"pc": "/p"}, "steam_appid": 400},
        "g2": {"name": "Dos", "devices": ["pc"], "paths": {"pc": "/p2"}},
    },
}


@pytest.fixture(scope="module")
def endpoint():
    server, url = start_moto()
    yield url
    server.stop()


@pytest.fixture
def data(tmp_path, monkeypatch, endpoint):
    monkeypatch.setattr(core, "CONFIG_PATH", tmp_path / "config" / "config.yaml")
    monkeypatch.setattr(core, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(core, "STATIC_DIR", tmp_path / "static")
    monkeypatch.setattr(client, "new_pool", MotoPool)
    monkeypatch.setattr(recovery, "RETRY", 0.05)
    configure(RAW)
    cloud.update(
        endpoint=endpoint, region="auto", bucket=make_bucket(endpoint), access_key=ACCESS, secret_key=SECRET
    )  # apagada: recuperar no exige activarla
    (tmp_path / "data").mkdir()
    return tmp_path / "data"


@pytest.fixture
def api(data):
    c = TestClient(create_app(Auth("admin", PW, 1, rounds=4)))
    assert c.post("/api/login", json={"user": "admin", "password": PW}).status_code == 200
    yield c
    c.app.state.ctx.recovery.stop()


def configure(raw):
    core.CONFIG_PATH.parent.mkdir(exist_ok=True)
    core.CONFIG_PATH.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")


def service():
    s = cloud.load()
    return client.CloudClient(client.Connection(s.endpoint, s.region, s.bucket, ACCESS, SECRET))


def mk(root, rel, text="x"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def put(tmp_path, hub, rel, text, digest=True):
    """Sube una copia como lo haría el hub `hub`."""
    src, z = tmp_path / "src", tmp_path / "src.zip"
    shutil.rmtree(src, ignore_errors=True)
    mk(src, "sub/s.sav", text)
    found = archive.pack(src, z)
    service().upload(f"{hub}/{rel}", z, found if digest else "")


def raw(key, content=b"ajeno"):
    s = cloud.load()
    admin(s.endpoint).put_object(s.bucket, key, io.BytesIO(content), len(content))


def put_index(hub, games, devices=None):
    items = {g: {"name": n, "steam_appid": a} for g, (n, a) in games.items()}
    named = {d: {"name": n} for d, n in (devices or {}).items()}
    raw(f"{hub}/{index.FILE}", index.dump({"format": 1, "games": items, "devices": named}))


def remote():
    s = cloud.load()
    return {o.object_name for o in admin(s.endpoint).list_objects(s.bucket, recursive=True)}


def files(root):
    return (
        {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in root.rglob("*") if p.is_file()}
        if root.exists()
        else {}
    )


def versions(data):
    return files(data / "versions")


def plan(api, hub=None):
    r = api.get("/api/cloud/recovery", params={"hub": hub} if hub else None)
    assert r.status_code == 200, r.text
    return r.json()


def recover(api, hub, games=None):
    r = api.post("/api/cloud/recovery", json={"hub": hub, "games": games or {}})
    assert r.status_code == 200, r.text
    return finished(api)


def finished(api):
    end = time.monotonic() + 20
    while (st := api.get("/api/cloud").json()["recovery"])["state"] == "running":
        assert time.monotonic() < end, st
        time.sleep(0.02)
    return st


def code(r):
    return r.json()["detail"]["code"]


def ok(done):
    return {"state": "done", "done": done, "total": done, "damaged": 0, "error": None}


def seed(tmp_path, hub):
    put(tmp_path, hub, "current/g1.zip", "actual")
    put(tmp_path, hub, f"versions/g1/{V1}/pc.zip", "vieja")
    put(tmp_path, hub, f"versions/g1/{V1}/hub.zip", "vieja hub")
    put(tmp_path, hub, f"versions/g1/{V2}/deck.zip", "nueva")
    put_index(hub, {"g1": ("Uno", 400)}, {"deck": "Deck de Ana", "tv": "Tele"})


def names(data):
    """{contenido: versión/origen} de lo que hay en `versions/g1`."""
    return {text: "/".join(rel.split("/")[1:3]) for rel, text in versions(data).items() if rel.startswith("g1/")}


# --- plan ---


def test_nube_vacia(api):
    assert plan(api) == {"hub": None, "hubs": [], "count": 0, "size": 0, "unmatched": []}
    assert api.get("/api/cloud").json()["recovery"] == {**ok(0), "state": "idle"}


def test_sin_conexion(api):
    cloud.update(bucket="")
    for r in (api.get("/api/cloud/recovery"), api.post("/api/cloud/recovery", json={"hub": A, "games": {}})):
        assert r.status_code == 409 and code(r) == "err.cloud.not_configured"


def test_hub_nuevo_recupera_de_otro(api, data, tmp_path):
    seed(tmp_path, A)
    before = remote()
    p = plan(api)
    assert p["hub"] == A and p["count"] == 4 and p["size"] > 0 and p["unmatched"] == []
    assert [(h["id"], h["current"]) for h in p["hubs"]] == [(A, False)] and p["hubs"][0]["last_upload"].endswith("Z")
    assert recover(api, A) == ok(4)
    found = names(data)
    assert found["vieja"] == f"{V1}/pc" and found["vieja hub"] == f"{V1}/hub" and found["nueva"] == f"{V2}/deck"
    assert found["actual"].endswith("/hub") and len(found) == 4
    assert not (data / "hub").exists() and remote() == before
    assert not (data / "cloud" / "recovery").exists() and not (data / "cloud" / "recovery.pause").exists()
    # Repetir no duplica nada
    assert plan(api)["count"] == 0 and recover(api, A) == ok(0) and names(data) == found


def test_este_hub_recupera_lo_borrado_del_disco(api, data, tmp_path):
    me = cloud.load().hub_id
    seed(tmp_path, me)
    mk(data, "hub/g1/sub/s.sav", "actual")
    mk(data, f"versions/g1/{V1}/pc/sub/s.sav", "local")
    p = plan(api)
    assert p["hubs"][0]["current"] is True and p["count"] == 2  # ni la actual, que es igual, ni la que ya está
    assert recover(api, me) == ok(2)
    assert set(names(data)) == {"local", "vieja hub", "nueva"}
    assert files(data / "hub") == {"g1/sub/s.sav": "actual"}


def test_dos_hubs_y_objetos_ajenos(api, data, tmp_path):
    me = cloud.load().hub_id
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "de a")
    time.sleep(1.1)
    put(tmp_path, B, f"versions/g1/{V2}/pc.zip", "de b")
    raw("fotos/foto.jpg")
    raw("suelto.txt")
    raw(f"{A}/versions/g1/no-es-fecha/pc.zip")
    raw(f"{A}/versions/g1/{V1}/otra/cosa.zip")
    raw(f"{'c' * 32}/notas.txt")  # con forma de hub y sin copias
    p = plan(api)
    assert p["hub"] == B and [h["id"] for h in p["hubs"]] == [B, A] and p["count"] == 1
    assert plan(api, A)["hub"] == A
    recover(api, A)
    assert names(data) == {"de a": f"{V1}/pc"}
    put(tmp_path, me, f"versions/g1/{V1}/pc.zip", "de a")
    assert plan(api)["hub"] == me


def test_asociacion_de_juegos(api, data, tmp_path):
    raw_cfg = json.loads(json.dumps(RAW))
    raw_cfg["games"]["g3"] = {**RAW["games"]["g2"], "name": "Tres", "steam_appid": 7}
    configure(raw_cfg)
    for game in ("g1", "g2", "otro", "nombre"):
        put(tmp_path, A, f"versions/{game}/{V1}/pc.zip", game)
    put(tmp_path, A, f"versions/otro/{V2}/pc.zip", "otro 2")
    # g1: mismo id y otro appid; g2: mismo id, sin appid aquí; otro: mismo appid que g1; nombre: solo coincide el nombre
    put_index(A, {"g1": ("Uno", 7), "g2": ("Dos", 9), "otro": ("Mi Uno", 400), "nombre": ("Dos", None)})
    mk(data, f"versions/g1/{V1}/pc/s.sav", "ya estaba")
    p = plan(api)
    assert p["count"] == 1  # g2
    found = {u["id"]: u for u in p["unmatched"]}
    assert set(found) == {"g1", "otro", "nombre"}
    assert [found[g]["proposal"] for g in ("g1", "otro", "nombre")] == ["g3", "g1", None]
    assert [found[g]["name"] for g in ("g1", "otro", "nombre")] == ["Uno", "Mi Uno", "Dos"]
    assert found["otro"]["count"] == 2 and set(found["otro"]["targets"]) == {"g1"}
    assert found["otro"]["targets"]["g1"]["count"] == 1
    assert 0 < found["otro"]["targets"]["g1"]["size"] < found["otro"]["size"]
    assert found["nombre"]["targets"] == {"g1": {"count": 0, "size": 0}}

    assert recover(api, A, {"otro": "g1"}) == ok(2)
    assert versions(data) == {
        f"g1/{V1}/pc/s.sav": "ya estaba",
        f"g1/{V2}/pc/sub/s.sav": "otro 2",
        f"g2/{V1}/pc/sub/s.sav": "g2",
    }
    p = plan(api)
    # Se siguen ofreciendo: en los demás juegos hay otra versión con el nombre de alguna de las suyas
    assert p["count"] == 0 and [u["id"] for u in p["unmatched"]] == ["g1", "nombre", "otro"]
    assert recover(api, A, {"otro": "g1"}) == ok(0)


@pytest.mark.parametrize(
    "case,offered", [("todo", False), ("version", True), ("solo la actual", True), ("sin huella", True)]
)
def test_un_juego_solo_deja_de_ofrecerse_si_esta_entero(api, data, tmp_path, case, offered):
    """En g1 hay versiones con los mismos nombres: solo cuentan como recuperadas si todas tienen el mismo contenido."""
    put(tmp_path, A, "current/otro.zip", "actual")
    put(tmp_path, A, f"versions/otro/{V1}/pc.zip", "uno")
    put(tmp_path, A, f"versions/otro/{V2}/pc.zip", "dos", digest=case != "sin huella")
    if case in ("todo", "sin huella"):
        assert recover(api, A, {"otro": "g1"}) == ok(3)
    else:
        mk(data, "hub/g1/sub/s.sav", "actual")
        mk(data, f"versions/g1/{V1}/pc/sub/s.sav", "uno" if case == "version" else "otra")
        mk(data, f"versions/g1/{V2}/pc/sub/s.sav", "otra")
    found = plan(api)["unmatched"]
    assert [u["id"] for u in found] == (["otro"] if offered else [])
    assert not offered or found[0]["targets"]["g1"]["count"] == 0


def test_dos_juegos_de_la_nube_en_el_mismo(api, data, tmp_path):
    put(tmp_path, A, "current/uno.zip", "partida 1")
    put(tmp_path, A, "current/dos.zip", "partida 2")
    both = {"uno": "g1", "dos": "g1"}
    assert len(plan(api)["unmatched"]) == 2
    assert recover(api, A, both) == ok(2) and set(names(data)) == {"partida 1", "partida 2"}
    assert plan(api)["unmatched"] == []
    assert recover(api, A, both) == ok(0)


@pytest.mark.parametrize("content", [None, b"{roto", b"[" * 100_000, b" " * (recovery.MAX_INDEX + 1)])
def test_sin_indice_valido_el_nombre_es_el_id(api, tmp_path, content):
    put(tmp_path, A, f"versions/otro/{V1}/pc.zip", "x")
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "x")
    if content:
        raw(f"{A}/{index.FILE}", content)
    p = plan(api)
    assert p["count"] == 1 and [(u["id"], u["name"]) for u in p["unmatched"]] == [("otro", "otro")]


@pytest.mark.parametrize("kind", ["games", "devices"])
def test_nombres_del_indice_que_no_son_unicode(api, data, tmp_path, kind):
    put(tmp_path, A, f"versions/otro/{V1}/deck.zip", "x")
    items = {"games": {"otro": {"name": "\ud800"}, "\udfff": {"name": "G"}}, "devices": {"deck": {"name": "\ud800"}}}
    raw(f"{A}/{index.FILE}", json.dumps({"format": 1, kind: items[kind]}).encode())
    assert [(u["id"], u["name"]) for u in plan(api)["unmatched"]] == [("otro", "otro")]
    assert recover(api, A, {"otro": "g1"}) == ok(1)
    assert list((data / "cloud").glob("*.tmp")) == [] and not (data / "cloud" / "devices.json").exists()


def test_partida_actual_igual_o_distinta(api, data, tmp_path):
    put(tmp_path, A, "current/g1.zip", "actual")
    mk(data, "hub/g1/sub/s.sav", "actual")
    assert plan(api)["count"] == 0
    mk(data, "hub/g1/sub/s.sav", "otra partida")
    assert plan(api)["count"] == 1 and recover(api, A) == ok(1)
    assert files(data / "hub") == {"g1/sub/s.sav": "otra partida"} and set(names(data)) == {"actual"}
    assert plan(api)["count"] == 0


def test_partida_actual_con_el_nombre_ocupado(api, data, tmp_path):
    put(tmp_path, A, "current/g1.zip", "actual")
    s = cloud.load()
    [o] = service().list(f"{A}/")
    stamp = o.modified.astimezone().strftime("%Y-%m-%d_%H%M%S")
    put(tmp_path, A, f"versions/g1/{stamp}/hub.zip", "del mismo segundo")
    mk(data, f"versions/g1/{stamp}-1/hub/s.sav", "aquí ya hay otra")
    entry = trash.new_entry(data)  # y `-2` está en la papelera
    mk(entry, f"versions/g1/{stamp}-2/pc/s.sav", "papelera")
    where = f"versions/g1/{stamp}-2/pc"
    item = {"kind": "version", "game": "g1", "moves": [{"from": where, "to": where}], "restored": False}
    trash.write_manifest(entry, datetime.now(timezone.utc), [item])
    with trash.lock:
        assert f"{stamp}-2" in trash.reserved_versions(data, "g1")
    assert s.hub_id != A and recover(api, A) == ok(2)
    assert names(data) == {
        "del mismo segundo": f"{stamp}/hub",
        "aquí ya hay otra": f"{stamp}-1/hub",
        "actual": f"{stamp}-3/hub",
    }
    assert plan(api)["count"] == 0


def test_partida_actual_sin_huella_no_se_duplica(api, data, tmp_path):
    put(tmp_path, A, "current/g1.zip", "actual", digest=False)
    mk(data, "hub/g1/sub/s.sav", "actual")
    assert plan(api)["count"] == 1  # sin bajarla no se sabe
    assert recover(api, A) == ok(0) and versions(data) == {}


def test_lo_borrado_a_proposito_no_vuelve(api, data, tmp_path):
    me = cloud.load().hub_id
    cloud.update(enabled=True)
    seed(tmp_path, me)
    where = f"versions/g1/{V1}/pc"
    entry = trash.new_entry(data)
    mk(entry, f"{where}/s.sav", "papelera")
    item = {"kind": "version", "game": "g1", "moves": [{"from": where, "to": where}], "restored": False}
    trash.write_manifest(entry, datetime.now(timezone.utc), [item])
    queue.delete(data, [queue.version_key("g1", V2, "deck"), queue.current_key("g1")])
    assert plan(api)["count"] == 1 and recover(api, me) == ok(1)
    assert names(data) == {"vieja hub": f"{V1}/hub"}


def test_partida_actual_de_este_hub_ya_cambiada(api, data, tmp_path):
    """La subió este hub y la actual está: lo de la nube solo es más viejo, y se conserva como versión si toca."""
    cloud.update(enabled=True)
    mk(data, "hub/g1/s.sav", "subida")
    CloudWorker(lambda: parse_config(RAW)).step()
    mk(data, "hub/g1/s.sav", "cambiada")
    assert plan(api)["count"] == 0
    shutil.rmtree(data / "hub/g1")
    assert plan(api)["count"] == 1 and recover(api, cloud.load().hub_id) == ok(1)
    assert set(names(data)) == {"subida"}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"hub": A},
        {"hub": A, "games": []},
        {"hub": 5, "games": {}},
        {"hub": "../x", "games": {}},
        {"hub": B, "games": {}},  # sin copias
        {"hub": A, "games": {"nada": "g1"}},
        {"hub": A, "games": {"otro": "no-existe"}},
        {"hub": A, "games": {"otro": 3}},
        {"hub": A, "games": {"otro": "../g1"}},
        {"hub": A, "games": {"g1": "g2"}},  # ya tiene el suyo
    ],
)
def test_peticion_no_valida(api, data, tmp_path, body):
    put(tmp_path, A, f"versions/otro/{V1}/pc.zip", "x")
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "x")
    r = api.post("/api/cloud/recovery", json=body)
    assert r.status_code == 400 and code(r) == "err.cloud.body_invalid"
    assert versions(data) == {} and api.get("/api/cloud").json()["recovery"]["state"] == "idle"
    prune_versions(data, "g1", 1)  # y la pausa de la poda no se queda puesta
    assert recover(api, A) == ok(1)


@pytest.mark.parametrize("hub", ["x", B, f"{A}/versions"])
def test_plan_de_un_hub_no_valido(api, tmp_path, hub):
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "x")
    r = api.get("/api/cloud/recovery", params={"hub": hub})
    assert r.status_code == 400 and code(r) == "err.cloud.body_invalid"


# --- ejecución ---


def test_copia_danada_se_salta(api, data, tmp_path):
    seed(tmp_path, A)
    raw(f"{A}/versions/g1/{V2}/deck.zip", b"no es un zip")
    error = {"code": "err.cloud.recover_damaged", "params": {}}
    assert recover(api, A) == {"state": "error", "done": 3, "total": 4, "damaged": 1, "error": error}
    assert set(names(data)) == {"actual", "vieja", "vieja hub"} and not (data / f"versions/g1/{V2}").exists()


def test_copia_con_una_fecha_imposible_se_salta(api, data, tmp_path):
    """Con ella, listar las versiones del juego fallaría."""
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "bien")
    item = {"path": "a", "size": 1, "sha256": hashlib.sha256(b"x").hexdigest(), "mtime_ns": 10**27}
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as z:
        z.writestr("files/a", b"x")
        z.writestr(archive.MANIFEST, json.dumps({"format": archive.FORMAT, "files": [item]}))
    raw(f"{A}/versions/g1/{V2}/pc.zip", packed.getvalue())
    st = recover(api, A)
    assert (st["done"], st["damaged"]) == (1, 1) and names(data) == {"bien": f"{V1}/pc"}
    assert [v["version"] for v in api.get("/api/versions/g1").json()] == [V1]


def test_sin_espacio_para_todo_no_empieza(api, data, tmp_path, monkeypatch):
    seed(tmp_path, A)
    monkeypatch.setattr(recovery, "FREE_MARGIN", 1 << 60)
    r = api.post("/api/cloud/recovery", json={"hub": A, "games": {}})
    assert r.status_code == 422 and code(r) == "err.cloud.recover_no_space"
    assert versions(data) == {} and api.get("/api/cloud").json()["recovery"]["state"] == "idle"


def test_se_queda_sin_espacio_a_medias(api, data, tmp_path, monkeypatch):
    seed(tmp_path, A)
    extract, calls = archive.extract, []

    def full(*args, **kw):
        calls.append(1)
        if len(calls) == 2:
            raise archive.NoSpaceError("no hay espacio libre")
        extract(*args, **kw)

    monkeypatch.setattr(archive, "extract", full)
    error = {"code": "err.cloud.recover_no_space", "params": {}}
    assert recover(api, A) == {"state": "error", "done": 1, "total": 4, "damaged": 0, "error": error}
    assert set(names(data)) == {"actual"}  # lo más nuevo primero
    monkeypatch.setattr(archive, "extract", extract)
    assert recover(api, A) == ok(3)


def test_corte_de_red_a_medias(api, data, tmp_path, monkeypatch):
    seed(tmp_path, A)
    broken = lambda: ErrorPool(403, "AccessDenied", lambda m, u: m == "GET" and f"{V1}/pc.zip" in u)  # noqa: E731
    monkeypatch.setattr(client, "new_pool", broken)
    st = recover(api, A)
    assert st["state"] == "error" and st["error"]["code"] == "err.cloud.forbidden" and st["done"] >= 2
    assert "vieja" not in names(data) and st["done"] == len(names(data))
    monkeypatch.setattr(client, "new_pool", MotoPool)
    assert recover(api, A) == ok(4 - st["done"]) and len(names(data)) == 4


def test_descarga_incompleta_no_vale(api, data, tmp_path, monkeypatch):
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "x")
    monkeypatch.setattr(client.CloudClient, "download", lambda self, key, path, **kw: path.write_bytes(b"PK"))
    assert recover(api, A)["error"] == {"code": "err.cloud.unreachable", "params": {}}
    assert versions(data) == {}


def test_espera_al_lock_del_juego(api, data, tmp_path):
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "x")
    (data / "locks").mkdir()
    with locking.locked(data / "locks" / "g1.lock"):
        assert api.post("/api/cloud/recovery", json={"hub": A, "games": {}}).status_code == 200
        r = api.post("/api/cloud/recovery", json={"hub": A, "games": {}})
        assert r.status_code == 409 and code(r) == "err.cloud.recover_busy"
        time.sleep(0.3)
        st = api.get("/api/cloud").json()["recovery"]
        assert st["state"] == "running" and st["done"] == 0 and st["total"] == 1 and versions(data) == {}
    assert finished(api) == ok(1)


def test_lock_ocupado_demasiado_tiempo(api, data, tmp_path, monkeypatch):
    monkeypatch.setattr(recovery, "LOCK_WAIT", 0.2)
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "x")
    with locking.locked(data / "locks" / "g1.lock"):
        assert recover(api, A)["error"] == {"code": "err.cloud.copy_failed", "params": {"reason": "LockBusy"}}
    assert versions(data) == {}


def at_first_copy(monkeypatch, action):
    """Hace `action` con la primera copia bajada y sin mover todavía."""
    extract, done = archive.extract, []

    def run(*args, **kw):
        extract(*args, **kw)
        if not done:
            done.append(1)
            action()

    monkeypatch.setattr(archive, "extract", run)


def test_no_se_poda_mientras_tampoco_desde_otro_proceso(api, data, tmp_path, monkeypatch):
    seed(tmp_path, A)
    for n in (1, 2, 3):
        mk(data, f"versions/g1/2020-01-0{n}_000000/pc/s.sav", f"local {n}")
    pruned = []
    script = "import sys; from app.shared.sync.versions import prune_versions as p; print(p(sys.argv[1], 'g1', 1))"

    def prune():
        pruned.append(prune_versions(data, "g1", 1))
        out = subprocess.run(
            [sys.executable, "-c", script, str(data)], capture_output=True, text=True, encoding="utf-8", check=True
        )
        pruned.append(out.stdout.strip())

    at_first_copy(monkeypatch, prune)
    assert recover(api, A) == ok(4)
    assert pruned == [[], "[]"] and len(names(data)) == 7
    assert len(prune_versions(data, "g1", 1)) > 0


def test_lo_que_aparece_entretanto_no_se_toca(api, data, tmp_path, monkeypatch):
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "de la nube")
    at_first_copy(monkeypatch, lambda: mk(data, f"versions/g1/{V1}/pc/s.sav", "de aquí"))
    assert recover(api, A) == ok(0)
    assert versions(data) == {f"g1/{V1}/pc/s.sav": "de aquí"}


def test_si_el_destino_tiene_algo_no_se_quitan_ni_sus_carpetas_vacias(api, data, tmp_path, monkeypatch):
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "de la nube")
    here = data / f"versions/g1/{V1}/pc"

    def appear():
        mk(here, "con/s.sav", "de aquí")
        (here / "con" / "vacia" / "otra").mkdir(parents=True)

    at_first_copy(monkeypatch, appear)
    assert recover(api, A) == ok(0)
    assert (here / "con/vacia/otra").is_dir() and versions(data) == {f"g1/{V1}/pc/con/s.sav": "de aquí"}


def test_juego_quitado_entretanto_se_omite(api, data, tmp_path, monkeypatch):
    seed(tmp_path, A)
    only = {**RAW, "games": {"g2": RAW["games"]["g2"]}}
    at_first_copy(monkeypatch, lambda: configure(only))
    assert recover(api, A) == ok(0) and versions(data) == {}


def test_carpeta_vacia_en_el_destino(api, data, tmp_path):
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "x")
    (data / f"versions/g1/{V1}/pc/vacia").mkdir(parents=True)
    assert recover(api, A) == ok(1)
    assert versions(data) == {f"g1/{V1}/pc/sub/s.sav": "x"}


@pytest.mark.skipif(os.name == "nt", reason="los enlaces exigen permisos en Windows")
def test_no_sigue_enlaces(api, data, tmp_path):
    put(tmp_path, A, f"versions/g1/{V1}/pc.zip", "x")
    (tmp_path / "fuera").mkdir()
    (data / "versions").mkdir()
    (data / "versions/g1").symlink_to(tmp_path / "fuera")
    assert recover(api, A)["error"]["code"] == "err.cloud.copy_failed"
    assert files(tmp_path / "fuera") == {}


def test_parada_a_medias(api, data, tmp_path, monkeypatch):
    seed(tmp_path, A)
    ctx = api.app.state.ctx
    at_first_copy(monkeypatch, ctx.recovery._stopping.set)
    with api:
        recover(api, A)
    assert versions(data) == {} and not (data / "cloud" / "recovery").exists()
    mk(data, "cloud/recovery/x/copy.zip")  # de un proceso que murió
    with api:
        assert not (data / "cloud" / "recovery").exists()
        assert recover(api, A) == ok(4)


def test_nombre_del_dispositivo_desaparecido(api, data, tmp_path, monkeypatch, capsys):
    seed(tmp_path, A)
    recover(api, A)
    sources = {s["source"]: s for v in api.get("/api/versions/g1").json() for s in v["sources"]}
    assert sources["deck"]["name"] == "Deck de Ana" and sources["deck"]["unknown"] is True
    assert sources["pc"]["name"] == "PC" and "unknown" not in sources["pc"]
    assert "Tele" not in (data / "cloud" / "devices.json").read_text(encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["cli", "versions", "g1"])
    assert cli.main() == 0
    assert "Deck de Ana(1)" in capsys.readouterr().out


def test_el_hub_sube_despues_lo_recuperado(api, data, tmp_path):
    seed(tmp_path, A)
    cloud.update(enabled=True)
    recover(api, A)
    assert queue.waiting(data)
    w = CloudWorker(lambda: parse_config(RAW))
    w.step()
    w.step()  # el índice sabe de los dispositivos cuando ya están sus copias
    s = cloud.load()
    mine = {k.removeprefix(f"{s.hub_id}/") for k in remote() if k.startswith(s.hub_id)}
    assert {f"versions/g1/{V1}/pc.zip", f"versions/g1/{V1}/hub.zip", f"versions/g1/{V2}/deck.zip"} < mine
    assert len(mine) == 5  # y la actual, como versión, y el índice
    saved = index.parse(service().read(f"{s.hub_id}/{index.FILE}", 1 << 20))
    assert saved["devices"]["deck"] == {"name": "Deck de Ana"}


def test_ni_claves_ni_rutas_en_los_registros(api, tmp_path, caplog):
    caplog.set_level("DEBUG", logger="checkpoint")
    seed(tmp_path, A)
    caplog.clear()
    recover(api, A)
    ours = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("checkpoint"))
    for text in (ACCESS, SECRET, str(tmp_path), cloud.load().bucket):
        assert text not in ours
