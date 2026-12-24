"""Subida de las copias a la nube: qué se sube, qué se conserva y qué pasa cuando algo falla."""

import json
import os
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import urllib3
import yaml
from fastapi.testclient import TestClient

from app.core import settings as core
from app.main import create_app
from app.shared.api.auth import Auth
from app.shared.cloud import archive, client, queue, registry
from app.shared.cloud import settings as cloud
from app.shared.cloud import worker as worker_module
from app.shared.cloud.worker import CloudWorker
from app.shared.config.models import parse_config
from app.shared.sync import locking
from app.shared.sync.engine import run_sync
from app.shared.sync.versions import VERSION_RE, list_versions, prune_versions
from cloud_fakes import ACCESS, SECRET, ErrorPool, MotoPool, admin, all_versions, make_bucket, start_moto
from fakes import LocalTransport

V1, V2, V3 = "2026-01-01_100000", "2026-02-03_040506", "2026-02-03_040506-1"
RAW = {
    "devices": {
        "pc": {"name": "PC", "host": "h1", "user": "u", "os": "linux"},
        "lap": {"name": "Portátil", "host": "h2", "user": "u", "os": "linux"},
    },
    "games": {
        "g1": {"name": "Uno", "devices": ["pc", "lap"], "paths": {"pc": "/p", "lap": "/l"}, "steam_appid": 400},
        "g2": {"name": "Dos", "devices": ["pc"], "paths": {"pc": "/p2"}},
    },
}
CFG = parse_config(RAW)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture(scope="module")
def endpoint():
    server, url = start_moto()
    yield url
    server.stop()


@pytest.fixture
def pool(monkeypatch):
    p = MotoPool()
    monkeypatch.setattr(client, "new_pool", lambda: p)
    return p


@pytest.fixture
def data(tmp_path, monkeypatch, endpoint, pool):
    monkeypatch.setattr(core, "CONFIG_PATH", tmp_path / "config" / "config.yaml")
    monkeypatch.setattr(core, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(core, "STATIC_DIR", tmp_path / "static")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "config.yaml").write_text(yaml.safe_dump(RAW, allow_unicode=True), encoding="utf-8")
    connect(endpoint, make_bucket(endpoint, versioned=True))
    return tmp_path / "data"


def connect(endpoint, bucket):
    cloud.update(enabled=True, endpoint=endpoint, region="auto", bucket=bucket, access_key=ACCESS, secret_key=SECRET)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def w(data, clock):
    return CloudWorker(lambda: CFG, clock)


def mk(root, rel, text="x"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def seed(data):
    mk(data, "hub/g1/s.sav", "actual")
    mk(data, f"versions/g1/{V1}/pc/s.sav", "vieja pc")
    mk(data, f"versions/g1/{V1}/hub/s.sav", "vieja hub")
    mk(data, f"versions/g1/{V2}/lap/s.sav", "nueva")


SEEDED = {
    "current/g1.zip",
    "indice.json",
    f"versions/g1/{V1}/hub.zip",
    f"versions/g1/{V1}/pc.zip",
    f"versions/g1/{V2}/lap.zip",
}


def bucket():
    s = cloud.load()
    return s.endpoint, s.bucket


def keys(hub=None):
    prefix = (hub or cloud.load().hub_id) + "/"
    url, name = bucket()
    found = [o.object_name for o in admin(url).list_objects(name, recursive=True)]
    return {k.removeprefix(prefix) for k in found if k.startswith(prefix)}


def content(rel, tmp_path):
    url, name = bucket()
    z, out = tmp_path / "bajado.zip", tmp_path / "bajado"
    shutil.rmtree(out, ignore_errors=True)
    admin(url).fget_object(name, f"{cloud.load().hub_id}/{rel}", str(z))
    archive.extract(z, out)
    return {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8") for p in out.rglob("*") if p.is_file()}


def status(w):
    return w.status(cloud.load())


def puts(pool):
    return [u for m, u in pool.calls if m == "PUT"]


def deletes(pool):
    return [u for m, u in pool.calls if m in ("DELETE", "POST")]


def broken(monkeypatch, status_code=503, code="SlowDown", match=lambda m, u: True):
    p = ErrorPool(status_code, code, match=match)
    monkeypatch.setattr(client, "new_pool", lambda: p)
    return p


def offline(monkeypatch):
    """Nada escucha en el puerto 9: la conexión se rechaza, como sin internet."""

    class Down(MotoPool):
        def urlopen(self, method, url, redirect=True, **kw):
            raise urllib3.exceptions.NewConnectionError(None, "sin red")  # pyright: ignore[reportArgumentType]

    p = Down()
    monkeypatch.setattr(client, "new_pool", lambda: p)
    return p


def online(monkeypatch):
    p = MotoPool()
    monkeypatch.setattr(client, "new_pool", lambda: p)
    return p


def sync(data, tmp_path):
    tr = {"pc": LocalTransport(tmp_path / "pc"), "lap": LocalTransport(tmp_path / "lap")}
    return run_sync(CFG, "g1", False, data, lambda m: None, tr)


# --- qué se sube ---


def test_al_activar_sube_lo_que_ya_habia_sin_duplicados(w, data, pool, tmp_path):
    seed(data)
    w.step()
    assert keys() == SEEDED
    assert content("current/g1.zip", tmp_path) == {"s.sav": "actual"}
    assert content(f"versions/g1/{V1}/pc.zip", tmp_path) == {"s.sav": "vieja pc"}
    st = status(w)
    assert st["state"] == "idle" and st["count"] == 4 and st["size"] > 0 and st["error"] is None
    assert st["last_upload"].endswith("Z") and (st["done"], st["total"], st["pending"]) == (0, 0, 0)
    n = len(puts(pool))
    w.step()
    CloudWorker(lambda: CFG, Clock()).step()  # tras reiniciar tampoco
    assert len(puts(pool)) == n and deletes(pool) == []


def test_sincronizar_sube_la_version_y_la_partida_actual(w, data, tmp_path):
    mk(tmp_path / "pc", "p/s.sav", "uno")
    (tmp_path / "lap/l").mkdir(parents=True)
    assert sync(data, tmp_path)["result"] == "ok"
    w.step()
    mk(tmp_path / "pc", "p/s.sav", "dos, más largo")
    assert sync(data, tmp_path)["result"] == "ok"
    w.step()  # sin esperar al repaso: lo dice la marca
    assert content("current/g1.zip", tmp_path) == {"s.sav": "dos, más largo"}
    local = {f"versions/g1/{v['version']}/{s['source']}.zip" for v in list_versions(data, "g1") for s in v["sources"]}
    assert local and keys() == {"current/g1.zip", "indice.json", *local}


def test_los_temporales_y_las_carpetas_vacias_no_se_suben(w, data):
    seed(data)
    for rel in (
        "hub/.tmp-1/s",
        "hub/g1.new/s",
        "hub/g1.old/s",
        "versions/g1/.tmp-9/pc/s",
        "versions/g1/otra/pc/s",
        f"versions/g1/{V3}/.x/s",
    ):
        mk(data, rel)
    (data / f"versions/g1/{V3}/pc").mkdir(parents=True)
    (data / "hub/g2").mkdir()
    w.step()
    assert keys() == SEEDED and status(w)["state"] == "idle"


def test_partida_actual_solo_si_cambia_el_contenido(w, data, pool):
    seed(data)
    w.step()
    n = len(puts(pool))
    text = (data / "hub/g1/s.sav").read_text(encoding="utf-8")
    (data / "hub/g1/s.sav").write_text(text, encoding="utf-8")
    os.utime(data / "hub/g1/s.sav", (1, 1))
    queue.mark(data, "g1")
    w.step()
    assert len(puts(pool)) == n


def test_reemplazar_la_partida_actual_limpia_las_versiones_ocultas(w, data, tmp_path):
    seed(data)
    w.step()
    mk(data, "hub/g1/s.sav", "otra partida")
    queue.mark(data, "g1")
    w.step()
    url, name = bucket()
    hub = cloud.load().hub_id
    assert sorted(all_versions(url, name)) == sorted(f"{hub}/{k}" for k in SEEDED)  # una versión por clave
    assert content("current/g1.zip", tmp_path) == {"s.sav": "otra partida"}


def test_si_la_limpieza_falla_se_repite_en_el_siguiente_repaso(w, data, clock, monkeypatch):
    seed(data)
    w.step()
    mk(data, "hub/g1/s.sav", "otra partida")
    queue.mark(data, "g1")
    broken(monkeypatch, 403, "AccessDenied", lambda m, u: "versions=" in u)
    w.step()
    url, name = bucket()
    assert len(all_versions(url, name)) == len(SEEDED) + 1 and status(w)["state"] == "idle"
    online(monkeypatch)
    clock.now += worker_module.SWEEP
    w.step()
    assert len(all_versions(url, name)) == len(SEEDED)


def test_indice_se_sube_solo_cuando_cambia_y_conserva_lo_borrado(data, pool):
    seed(data)
    cfg = {"v": CFG}
    w = CloudWorker(lambda: cfg["v"], Clock())
    url, name = bucket()

    def remote():
        r = admin(url).get_object(name, f"{cloud.load().hub_id}/indice.json")
        return json.loads(r.data)

    w.step()
    assert remote()["games"]["g1"] == {"name": "Uno", "steam_appid": 400}
    n = len(puts(pool))
    w.step()
    assert len(puts(pool)) == n
    cfg["v"] = parse_config({"devices": {}, "games": {}})
    (data / "cloud" / registry.FILE).unlink()  # aunque además se pierda el registro
    w.step()
    assert set(remote()["games"]) == {"g1"} and set(remote()["devices"]) == {"pc", "lap"}
    assert len(puts(pool)) == n + 1


def test_dos_hubs_en_el_mismo_contenedor_no_se_mezclan(w, data, tmp_path, monkeypatch):
    seed(data)
    w.step()
    first, (url, name) = cloud.load().hub_id, bucket()
    monkeypatch.setattr(core, "CONFIG_PATH", tmp_path / "config2" / "config.yaml")
    monkeypatch.setattr(core, "DATA_DIR", tmp_path / "data2")
    connect(url, name)
    mk(tmp_path / "data2", "hub/g1/s.sav", "del segundo")
    other = CloudWorker(lambda: CFG, Clock())
    other.step()
    assert cloud.load().hub_id != first
    assert keys(first) == SEEDED and keys() == {"current/g1.zip", "indice.json"}
    assert content("current/g1.zip", tmp_path) == {"s.sav": "del segundo"}
    assert status(other)["count"] == 1


# --- registro ---


@pytest.mark.parametrize("damage", [None, b"{", b"[]", b'{"format":1,"target":5}'])
def test_registro_perdido_o_danado_se_reconstruye_sin_volver_a_subir(w, data, pool, damage):
    seed(data)
    w.step()
    before = status(w)
    f = data / "cloud" / registry.FILE
    f.unlink() if damage is None else f.write_bytes(damage)
    n = len(puts(pool))
    again = CloudWorker(lambda: CFG, Clock())
    again.step()
    assert len(puts(pool)) == n and deletes(pool) == []
    after = status(again)
    assert after["state"] == "idle" and (after["count"], after["size"]) == (before["count"], before["size"])
    assert after["last_upload"]


def test_cambiar_de_contenedor_empieza_otro_registro(w, data, endpoint):
    seed(data)
    w.step()
    connect(endpoint, make_bucket(endpoint))  # y este no tiene versionado
    w.wake()
    w.step()
    assert keys() == SEEDED and status(w)["count"] == 4


def test_partida_actual_desconocida_se_guarda_antes_como_version(w, data, tmp_path, endpoint):
    seed(data)
    w.step()
    (data / "cloud" / registry.FILE).unlink()
    mk(data, "hub/g1/s.sav", "partida de un hub reinstalado")
    w = CloudWorker(lambda: CFG, Clock())
    w.step()
    assert content("current/g1.zip", tmp_path) == {"s.sav": "partida de un hub reinstalado"}
    extra = keys() - SEEDED
    assert len(extra) == 1
    _, game, stamp, source = (rel := extra.pop()).split("/")
    assert game == "g1" and VERSION_RE.match(stamp) and source == "hub.zip" and stamp not in (V1, V2)
    assert content(rel, tmp_path) == {"s.sav": "actual"}
    assert status(w)["count"] == 5 and status(w)["state"] == "idle"
    assert len(all_versions(*bucket())) == 6  # nada oculto


def test_la_guardada_no_pisa_ninguna_version(w, data, tmp_path):
    seed(data)
    w.step()
    url, name = bucket()
    hub = cloud.load().hub_id
    when = admin(url).stat_object(name, f"{hub}/current/g1.zip").last_modified
    stamp = when.astimezone().strftime("%Y-%m-%d_%H%M%S")
    mk(data, f"versions/g1/{stamp}/pc/s.sav", "local con esa fecha")
    (data / "cloud" / registry.FILE).unlink()
    mk(data, "hub/g1/s.sav", "otra")
    CloudWorker(lambda: CFG, Clock()).step()
    assert content(f"versions/g1/{stamp}-1/hub.zip", tmp_path) == {"s.sav": "actual"}
    assert content(f"versions/g1/{stamp}/pc.zip", tmp_path) == {"s.sav": "local con esa fecha"}


def test_si_no_se_puede_guardar_la_desconocida_no_se_reemplaza(w, data, tmp_path, monkeypatch, clock):
    seed(data)
    w.step()
    (data / "cloud" / registry.FILE).unlink()
    mk(data, "hub/g1/s.sav", "otra")
    w = CloudWorker(lambda: CFG, clock)
    broken(monkeypatch, 500, "InternalError", lambda m, u: m == "PUT" and "/versions/g1/" in u)
    w.step()
    assert content("current/g1.zip", tmp_path) == {"s.sav": "actual"} and keys() == SEEDED
    assert status(w)["state"] == "error" and status(w)["pending"] == 1
    online(monkeypatch)
    clock.now += worker_module.RETRY_FIRST
    w.step()
    assert content("current/g1.zip", tmp_path) == {"s.sav": "otra"} and status(w)["state"] == "idle"


def test_reintentar_tras_guardar_la_desconocida_no_la_guarda_dos_veces(w, data, monkeypatch, clock):
    seed(data)
    w.step()
    (data / "cloud" / registry.FILE).unlink()
    mk(data, "hub/g1/s.sav", "otra")
    w = CloudWorker(lambda: CFG, clock)
    broken(monkeypatch, 500, "InternalError", lambda m, u: m == "PUT" and "/current/g1" in u)
    w.step()
    assert len(keys()) == len(SEEDED) + 1 and status(w)["state"] == "error"
    online(monkeypatch)
    clock.now += worker_module.RETRY_FIRST
    w = CloudWorker(lambda: CFG, clock)
    w.step()
    assert len(keys()) == len(SEEDED) + 1 and status(w)["state"] == "idle"


def test_carpeta_de_datos_vacia_no_borra_nada(w, data, pool, clock):
    seed(data)
    w.step()
    shutil.rmtree(data)
    clock.now += worker_module.SWEEP
    w.step()
    CloudWorker(lambda: CFG, Clock()).step()
    assert keys() == SEEDED and deletes(pool) == []


# --- fallos y reintentos ---


def test_sin_internet_la_sincronizacion_va_bien_y_se_sube_despues(w, data, tmp_path, monkeypatch, clock):
    offline(monkeypatch)
    mk(tmp_path / "pc", "p/s.sav", "uno")
    (tmp_path / "lap/l").mkdir(parents=True)
    assert sync(data, tmp_path)["result"] == "ok"
    w.step()
    st = status(w)
    assert st["state"] == "error" and st["error"] == {"code": "err.cloud.unreachable", "params": {}}
    online(monkeypatch)
    w.step()
    assert keys() == set()  # todavía en la espera
    clock.now += worker_module.RETRY_FIRST
    w.step()
    assert "current/g1.zip" in keys() and status(w)["state"] == "idle"


def test_sin_internet_se_sube_tras_reiniciar(w, data, tmp_path, monkeypatch):
    seed(data)
    w.step()
    offline(monkeypatch)
    mk(tmp_path / "pc", "p/s.sav", "de otro equipo")
    (tmp_path / "lap/l").mkdir(parents=True)
    assert sync(data, tmp_path)["result"] in ("ok", "conflict")
    mk(data, "hub/g1/s.sav", "sin internet")
    queue.mark(data, "g1")
    w.step()
    st = status(w)
    assert st["state"] == "error" and st["pending"] >= 1 and st["count"] == 4
    online(monkeypatch)
    again = CloudWorker(lambda: CFG, Clock())
    again.step()
    assert content("current/g1.zip", tmp_path) == {"s.sav": "sin internet"} and status(again)["state"] == "idle"


def test_espera_creciente_hasta_una_hora_y_reintento_a_mano(w, data, monkeypatch, clock):
    seed(data)
    p = offline(monkeypatch)
    waits = []
    seen = []
    monkeypatch.setattr(p, "urlopen", lambda *a, _f=p.urlopen, **k: (seen.append(1), _f(*a, **k))[1])
    for _ in range(9):
        w.step()
        start, n = clock.now, len(seen)
        while len(seen) == n:
            clock.now += 30
            w.step()
        waits.append(clock.now - start)
    assert waits[:4] == [60, 120, 240, 480] and max(waits) == waits[-1] == 3600
    n = len(seen)
    w.step()
    assert len(seen) == n
    w.wake()
    w.step()
    assert len(seen) > n
    n = len(seen)
    clock.now += 60  # la espera vuelve a empezar
    w.step()
    assert len(seen) > n


def test_una_copia_que_falla_no_bloquea_las_demas(w, data, monkeypatch):
    seed(data)
    mk(data, "hub/g2/s.sav", "dos")
    broken(monkeypatch, 500, "InternalError", lambda m, u: m == "PUT" and "/current/g1" in u)
    w.step()
    assert keys() == (SEEDED | {"current/g2.zip"}) - {"current/g1.zip"}
    st = status(w)
    assert st["state"] == "error" and st["error"]["code"] == "err.cloud.failed"
    assert (st["pending"], st["done"], st["total"]) == (1, 4, 5)


@pytest.mark.parametrize(
    "http,s3,code",
    [
        (403, "InvalidAccessKeyId", "err.cloud.bad_keys"),
        (404, "NoSuchBucket", "err.cloud.no_bucket"),
        (403, "QuotaExceeded", "err.cloud.no_space"),
    ],
)
def test_un_fallo_general_para_todo(w, data, monkeypatch, http, s3, code):
    seed(data)
    p = broken(monkeypatch, http, s3, lambda m, u: m == "PUT" and "indice" not in u)
    w.step()
    assert len({u for u in puts(p) if "indice" not in u}) == 1
    st = status(w)
    assert st["state"] == "error" and st["error"]["code"] == code and st["pending"] == 4


def test_una_copia_que_siempre_corta_la_conexion_no_deja_sin_subir_las_demas(w, data, monkeypatch, clock):
    seed(data)

    class Cut(MotoPool):
        def urlopen(self, method, url, redirect=True, **kw):
            if method == "PUT" and "/current/g1" in url:
                raise urllib3.exceptions.ProtocolError("cortada")
            return super().urlopen(method, url, redirect=redirect, **kw)

    monkeypatch.setattr(client, "new_pool", Cut)
    w.step()
    assert status(w)["error"]["code"] == "err.cloud.unreachable"
    clock.now += worker_module.RETRY_FIRST
    w.step()
    assert keys() == SEEDED - {"current/g1.zip"} and status(w)["state"] == "error"


def test_sin_espacio_local_no_copia_y_lo_dice(w, data, monkeypatch):
    seed(data)
    usage = shutil.disk_usage(data)
    monkeypatch.setattr(worker_module.shutil, "disk_usage", lambda p: usage._replace(free=1000))
    w.step()
    st = status(w)
    assert st["error"] == {"code": "err.cloud.no_local_space", "params": {}} and st["pending"] == 4
    assert keys() == {"indice.json"}


def test_juego_ocupado_queda_para_mas_tarde(w, data):
    seed(data)
    with locking.locked(data / "locks/g1.lock"):
        w.step()
        assert keys() == {"indice.json"}
        st = status(w)
        assert st["state"] == "uploading" and st["error"] is None  # ni «al día» ni error
    w.step()
    assert keys() == SEEDED and status(w)["state"] == "idle"


def test_ocupado_justo_al_copiar(w, data, monkeypatch):
    seed(data)
    real = CloudWorker._send

    def busy(self, *a, **k):
        with locking.locked(data / "locks/g1.lock"):
            return real(self, *a, **k)

    monkeypatch.setattr(CloudWorker, "_send", busy)
    w.step()
    st = status(w)
    assert keys() == {"indice.json"} and st["state"] == "uploading" and st["pending"] == 4
    monkeypatch.setattr(CloudWorker, "_send", real)
    w.step()
    assert keys() == SEEDED


def test_el_lock_del_juego_esta_libre_mientras_se_comprime_y_se_sube(w, data, monkeypatch):
    seed(data)
    real, free = client.CloudClient.upload, []

    def upload(self, *a, **k):
        with locking.locked(data / "locks/g1.lock"):
            free.append(1)
        return real(self, *a, **k)

    monkeypatch.setattr(client.CloudClient, "upload", upload)
    w.step()
    assert len(free) == 5


def test_una_version_podada_antes_de_subirse_no_es_un_error(w, data, monkeypatch):
    seed(data)
    real = CloudWorker._send

    def prune_first(self, *a, **k):
        prune_versions(data, "g1", 1)
        return real(self, *a, **k)

    monkeypatch.setattr(CloudWorker, "_send", prune_first)
    w.step()
    assert keys() == SEEDED - {f"versions/g1/{V1}/pc.zip", f"versions/g1/{V1}/hub.zip"}
    st = status(w)
    assert st["state"] == "idle" and st["pending"] == 0


def test_no_quedan_temporales(w, data, monkeypatch):
    seed(data)
    mk(data, "cloud/tmp/abandonado/s", "de un corte de luz")
    broken(monkeypatch, 500, "InternalError", lambda m, u: m == "PUT")
    w.step()
    assert not list((data / "cloud").glob("tmp/*"))


def test_al_arrancar_apagada_limpia_temporales_y_no_deja_hilo(w, data):
    cloud.update(enabled=False)
    mk(data, "cloud/tmp/abandonado/s")
    w.start()
    try:
        assert not list((data / "cloud").glob("tmp/*")) and w._thread is None
    finally:
        w.stop()


def test_solo_un_proceso_sube_a_la_vez(w, data, pool):
    seed(data)
    with locking.locked(data / "cloud/worker.lock"):
        w.step()
        assert pool.calls == [] and status(w)["state"] == "uploading"
    w.step()
    assert keys() == SEEDED


# --- activar, desactivar y estado ---


def test_desactivar_no_borra_y_deja_de_subir(w, data, pool):
    seed(data)
    w.step()
    cloud.update(enabled=False)
    n = len(pool.calls)
    mk(data, "hub/g2/s.sav")
    w.step()
    st = status(w)
    assert len(pool.calls) == n and st["state"] == "off" and st["count"] == 4 and keys() == SEEDED
    cloud.update(enabled=True)
    w.wake()
    w.step()
    assert keys() == SEEDED | {"current/g2.zip"}  # al reactivar se repasa lo de mientras


def test_desactivar_durante_una_subida_no_sigue_con_las_demas(w, data, monkeypatch):
    seed(data)
    real = client.CloudClient.upload

    def upload(self, key, *a, **k):
        if "indice" not in key:
            cloud.update(enabled=False)
        return real(self, key, *a, **k)

    monkeypatch.setattr(client.CloudClient, "upload", upload)
    w.step()
    assert keys() == {"indice.json"} and status(w)["state"] == "off" and status(w)["error"] is None


def test_estado_antes_del_primer_repaso_y_con_avisos_sin_recoger(w, data):
    seed(data)
    assert status(w)["state"] == "uploading"
    w.step()
    assert status(w)["state"] == "idle"
    queue.mark(data, "g1")
    assert status(w)["state"] == "uploading"


def test_estado_no_toca_la_red(w, data, pool):
    seed(data)
    status(w)
    assert pool.calls == []


def test_los_cambios_durante_una_subida_larga_se_recogen_entre_copias(w, data, monkeypatch):
    seed(data)
    real = client.CloudClient.upload

    def upload(self, key, *a, **k):
        if key.endswith("current/g1.zip"):
            mk(data, "hub/g2/s.sav")
            queue.mark(data, "g2")
        return real(self, key, *a, **k)

    monkeypatch.setattr(client.CloudClient, "upload", upload)
    w.step()
    assert "current/g2.zip" in keys()


def test_repaso_cada_hora_recoge_lo_no_marcado(w, data, clock):
    seed(data)
    w.step()
    mk(data, "hub/g2/s.sav")
    w.step()
    assert "current/g2.zip" not in keys()
    clock.now += worker_module.SWEEP
    w.step()
    assert "current/g2.zip" in keys()


def test_el_repaso_no_lee_contenido(w, data, clock, monkeypatch):
    seed(data)
    w.step()

    def boom(*a, **k):
        raise AssertionError("no debe copiar ni comprimir")

    monkeypatch.setattr(archive, "copy_tree", boom)
    monkeypatch.setattr(archive, "pack", boom)
    clock.now += worker_module.SWEEP
    w.step()
    assert status(w)["state"] == "idle"


def wait(cond, seconds=10):
    end = time.monotonic() + seconds
    while not cond():
        assert time.monotonic() < end, "no llegó a cumplirse"
        time.sleep(0.02)


def test_el_servidor_arranca_y_para_el_hilo(data):
    seed(data)
    app = create_app(Auth("admin", "x", 1, rounds=4))
    w = app.state.ctx.cloud
    with TestClient(app):
        wait(lambda: status(w)["state"] == "idle")
        thread = w._thread
        assert thread.daemon and keys() == SEEDED
        cloud.update(enabled=False)
        w.wake()
        wait(lambda: not thread.is_alive())  # apagada: ningún hilo
        cloud.update(enabled=True)
        w.wake()
        assert w._thread.is_alive()
    assert w._thread is None or not w._thread.is_alive()


def test_parar_no_espera_a_una_subida_larga(w, data, monkeypatch):
    seed(data)
    release, inside = threading.Event(), threading.Event()

    def upload(self, *a, **k):
        inside.set()
        release.wait(20)
        raise client.CloudError("err.cloud.failed", reason="Cancelled")

    monkeypatch.setattr(client.CloudClient, "upload", upload)
    monkeypatch.setattr(worker_module, "STOP_WAIT", 0.1)
    w.start()
    try:
        assert inside.wait(10)
        t = time.monotonic()
        w.stop()
        assert time.monotonic() - t < 5
    finally:
        release.set()


def copy_failed(reason):
    return {"code": "err.cloud.copy_failed", "params": {"reason": reason}}


def test_un_fallo_inesperado_no_mata_el_hilo_ni_dice_al_dia(w, data, monkeypatch):
    seed(data)

    def boom(*a):
        raise RuntimeError("x")

    monkeypatch.setattr(CloudWorker, "_games", boom)
    w.step()
    assert status(w)["state"] == "error" and status(w)["error"] == copy_failed("RuntimeError")


@pytest.mark.parametrize("error", [ValueError("x"), PermissionError("x")])
def test_un_juego_que_no_se_puede_comparar_no_detiene_a_los_demas(w, data, monkeypatch, clock, error):
    seed(data)
    mk(data, "hub/g2/s.sav", "dos")
    real = CloudWorker._plan

    def plan(self, game, reg):
        if game == "g1":
            raise error
        return real(self, game, reg)

    monkeypatch.setattr(CloudWorker, "_plan", plan)
    w.step()
    assert keys() == {"current/g2.zip", "indice.json"}
    assert status(w)["state"] == "error" and status(w)["error"] == copy_failed(type(error).__name__)
    monkeypatch.setattr(CloudWorker, "_plan", real)
    clock.now += worker_module.RETRY_FIRST
    w.step()
    assert keys() == SEEDED | {"current/g2.zip"} and status(w)["state"] == "idle"


@pytest.mark.parametrize("error", [archive.ArchiveError("x"), OSError("x"), KeyError("x")])
def test_un_fallo_al_comprimir_es_del_hub_y_no_del_servicio(w, data, monkeypatch, error):
    seed(data)

    def pack(*a):
        raise error

    monkeypatch.setattr(archive, "pack", pack)
    w.step()
    assert status(w)["error"] == copy_failed(type(error).__name__) and status(w)["pending"] == 4


def test_una_copia_con_demasiados_ficheros_no_se_sube_ni_bloquea_las_demas(w, data, monkeypatch):
    for n in range(20):
        mk(data, f"hub/g1/{n}.sav")
    mk(data, "hub/g2/s.sav")
    monkeypatch.setattr(archive, "_MAX_MANIFEST", 1000)
    w.step()
    assert "current/g1.zip" not in keys() and "current/g2.zip" in keys()
    assert status(w)["error"] == copy_failed("ArchiveError") and status(w)["pending"] == 1


def test_una_subida_que_no_se_puede_verificar(w, data, monkeypatch):
    seed(data)
    monkeypatch.setattr(client.CloudClient, "stat", lambda *a: None)
    w.step()
    assert status(w)["error"] == copy_failed("VerifyFailed")


def test_un_error_inesperado_no_para_el_hilo(w, data, monkeypatch):
    seed(data)
    real, calls = CloudWorker.step, []

    def boom(self):
        calls.append(1)
        if len(calls) > 3:
            return real(self)
        raise RuntimeError("x")

    monkeypatch.setattr(CloudWorker, "step", boom)
    monkeypatch.setattr(worker_module, "RETRY_FIRST", 0.2)
    t = time.monotonic()
    w.start()
    try:
        wait(lambda: calls and w._general)
        assert status(w)["state"] == "error" and status(w)["error"] == copy_failed("RuntimeError")
        w._clock.now += 3600
        wait(lambda: len(calls) > 3 and status(w)["state"] == "idle")
        assert time.monotonic() - t >= 0.2 + 0.4 + 0.8  # espera creciente, sin bucle continuo
        assert keys() == SEEDED
    finally:
        w.stop()


def test_tras_un_error_inesperado_wake_no_espera(w, data, monkeypatch):
    seed(data)
    real, calls = CloudWorker.step, []

    def boom(self):
        calls.append(1)
        raise RuntimeError("x")

    monkeypatch.setattr(CloudWorker, "step", boom)
    w.start()
    try:
        wait(lambda: calls and w._general)
        time.sleep(0.2)
        assert len(calls) == 1
        monkeypatch.setattr(CloudWorker, "step", real)
        w.wake()
        wait(lambda: status(w)["state"] == "idle")
        assert keys() == SEEDED
    finally:
        w.stop()


def test_un_wake_justo_cuando_el_hilo_se_cae_no_se_pierde(w, data, monkeypatch):
    seed(data)
    real, calls = CloudWorker.step, []

    def boom_once(self):
        calls.append(1)
        if len(calls) > 1:
            return real(self)
        self.wake()
        raise RuntimeError("x")

    monkeypatch.setattr(CloudWorker, "step", boom_once)
    w.start()
    try:
        wait(lambda: status(w)["state"] == "idle")
        assert keys() == SEEDED
    finally:
        w.stop()


def test_config_no_valida_no_impide_subir_las_copias(data):
    def bad():
        raise RuntimeError("config.yaml inválido")

    seed(data)
    w = CloudWorker(bad, Clock())
    w.step()
    assert keys() == SEEDED - {"indice.json"}


def test_ultima_subida_del_registro_es_utc(w, data):
    seed(data)
    w.step()
    last = datetime.fromisoformat(status(w)["last_upload"])
    assert abs(datetime.now(timezone.utc) - last) < timedelta(minutes=5)
    assert Path(data / "cloud" / registry.FILE).is_file()
