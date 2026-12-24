"""Borrados en la nube: solo por un borrado local explícito (poda o purga de la papelera), nunca por comparar."""

import io
import json
import shutil
import threading
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.core import settings as core
from app.main import create_app
from app.modules.orphans import service as orphans
from app.modules.versions import service as versions
from app.shared.api.auth import Auth
from app.shared.cloud import client, queue
from app.shared.cloud import settings as cloud
from app.shared.cloud import worker as worker_module
from app.shared.cloud.worker import CloudWorker
from app.shared.config.models import parse_config
from app.shared.sync import trash
from app.shared.sync.versions import list_versions, prune_versions
from cloud_fakes import admin, all_versions, make_bucket
from test_worker import (  # noqa: F401 (fixtures)
    CFG,
    RAW,
    SEEDED,
    V1,
    V2,
    Clock,
    broken,
    bucket,
    clock,
    connect,
    content,
    data,
    deletes,
    endpoint,
    keys,
    mk,
    offline,
    online,
    pool,
    puts,
    seed,
    status,
    sync,
    w,
)

# «gone» no es un dispositivo y «viejo» no es un juego de la config
ORPHANS = {"current/viejo.zip", f"versions/viejo/{V1}/hub.zip", f"versions/viejo/{V2}/pc.zip"}
ORIGIN = f"versions/g1/{V1}/gone.zip"


def limited(n):
    return parse_config({**RAW, "max_versions": n})


def old_game(data):  # noqa: F811
    mk(data, "hub/viejo/s.sav", "actual vieja")
    mk(data, f"versions/viejo/{V1}/hub/s.sav", "v1")
    mk(data, f"versions/viejo/{V2}/pc/s.sav", "v2")


def orphan(data, item_id):  # noqa: F811
    it = next(i for i in orphans.scan(CFG, data) if i["id"] == item_id)
    return {"id": item_id, "token": it["token"]}


def to_trash(data, *ids):  # noqa: F811
    r = orphans.move_to_trash(lambda: CFG, data, [orphan(data, i) for i in ids])
    assert len(r["moved"]) == len(ids), r


def relocate(data, target="g1", cfg=CFG):  # noqa: F811
    it = orphan(data, "game:viejo")
    return orphans.relocate(lambda: cfg, data, it["id"], it["token"], target)


def purge(monkeypatch):
    """Caduca toda la papelera, con la misma función que llama el mantenimiento."""
    monkeypatch.setattr(core, "TRASH_TTL_DAYS", -1)
    return orphans.purge_expired()


def pending(data):  # noqa: F811
    return queue.deletions(data)


def next_pass(w, clock):  # noqa: F811
    clock.now += worker_module.POLL
    w.step()


def hidden(rel):
    """Versiones que quedan de esa clave, también las ocultas."""
    return [k for k in all_versions(*bucket()) if k == f"{cloud.load().hub_id}/{rel}"]


def spy(monkeypatch, before):
    """Llama a `before(clave)` justo antes de cada borrado en la nube."""
    real = client.CloudClient.delete

    def delete(self, key):
        before(key.split("/", 1)[1])
        real(self, key)

    monkeypatch.setattr(client.CloudClient, "delete", delete)


# --- poda ---


def test_la_poda_de_una_sincronizacion_borra_en_la_nube(w, data, tmp_path):  # noqa: F811
    from app.shared.sync.engine import run_sync
    from fakes import LocalTransport

    seed(data)
    w.step()
    assert keys() == SEEDED
    mk(tmp_path / "pc", "p/s.sav", "nuevo")
    (tmp_path / "lap/l").mkdir(parents=True)
    tr = {"pc": LocalTransport(tmp_path / "pc"), "lap": LocalTransport(tmp_path / "lap")}
    r = run_sync(limited(2), "g1", False, data, lambda m: None, tr, resolution="device:pc")
    assert r["result"] == "ok", r
    left = [v["version"] for v in list_versions(data, "g1")]
    assert len(left) == 2 and V1 not in left
    w.step()
    want = {f"versions/g1/{v['version']}/{s['source']}.zip" for v in list_versions(data, "g1") for s in v["sources"]}
    assert keys() == {"current/g1.zip", "indice.json"} | want
    assert not hidden(f"versions/g1/{V1}/pc.zip") and not pending(data)


@pytest.fixture
def web(data):  # noqa: F811
    c = TestClient(create_app(Auth("admin", "correct horse", 1, rounds=4)))
    assert c.post("/api/login", json={"user": "admin", "password": "correct horse"}).status_code == 200
    return c


def lower_limit(web, n=1):
    cur = web.get("/api/config").json()
    r = web.put("/api/config", json={"base_version": cur["version"], "config": {**cur["config"], "max_versions": n}})
    assert r.status_code == 200, r.text


def test_bajar_el_limite_borra_en_la_nube_y_el_estado_lo_cuenta(web, w, data):  # noqa: F811
    seed(data)
    w.step()
    before = status(w)
    lower_limit(web)
    assert status(w)["state"] == "idle"  # todo está subido: un borrado no es una subida pendiente
    w.step()
    assert keys() == {"current/g1.zip", "indice.json", f"versions/g1/{V2}/lap.zip"}
    st = status(w)
    assert (before["count"], st["count"]) == (4, 2) and 0 < st["size"] < before["size"]
    assert st["state"] == "idle" and st["error"] is None
    restarted = CloudWorker(lambda: CFG, Clock())
    assert status(restarted)["count"] == 2


def test_tras_borrar_se_actualiza_el_indice(data, clock):  # noqa: F811
    cfg = parse_config({**RAW, "games": {**RAW["games"], "viejo": {**RAW["games"]["g2"], "name": "El viejo"}}})
    w = CloudWorker(lambda: cfg, clock)
    old_game(data)
    w.step()
    cfg = CFG  # sale de la configuración, pero sus copias siguen en la nube
    next_pass(w, clock)
    url, name = bucket()

    def index():
        r = admin(url).get_object(name, f"{cloud.load().hub_id}/indice.json")
        return json.loads(r.read())

    with pytest.MonkeyPatch.context() as m:
        assert "viejo" in json.dumps(index())
        to_trash(data, "game:viejo")
        purge(m)
        w.step()
    assert "viejo" not in json.dumps(index())


def test_politica_por_la_api_de_punta_a_punta(web, w, data):  # noqa: F811
    seed(data)
    w.step()
    assert web.put("/api/cloud/on-delete", json={"on_delete": "keep"}).status_code == 200
    lower_limit(web)
    w.step()
    assert keys() == SEEDED and not pending(data)
    assert web.put("/api/cloud/on-delete", json={"on_delete": "delete"}).status_code == 200
    mk(data, "versions/g1/2026-03-01_000000/pc/s.sav", "otra")
    w.step()
    lower_limit(web, 0)
    lower_limit(web, 1)
    w.step()
    assert keys() == SEEDED - {f"versions/g1/{V2}/lap.zip"} | {"versions/g1/2026-03-01_000000/pc.zip"}


def test_un_fallo_al_apuntar_no_afecta_a_la_poda_ni_a_la_purga(data, monkeypatch):  # noqa: F811
    seed(data)
    old_game(data)
    to_trash(data, "game:viejo")
    shutil.rmtree(data / "cloud", ignore_errors=True)
    mk(data, "cloud", "un fichero donde iba la carpeta")
    assert prune_versions(data, "g1", 1) == [V1]
    assert purge(monkeypatch) == 1 and not list(trash.entries(data))
    cloud.path().write_text("{roto", encoding="utf-8")
    mk(data, "versions/g1/2026-03-01_000000/pc/s.sav", "otra")
    assert prune_versions(data, "g1", 1) == [V2]


# --- papelera ---


def fill(w, data):  # noqa: F811
    """Un juego borrado, un origen desconocido y una versión suelta, ya en la nube y en la papelera."""
    seed(data)
    mk(data, f"versions/g1/{V1}/gone/s.sav", "g")
    old_game(data)
    w.step()
    everything = SEEDED | ORPHANS | {ORIGIN}
    assert keys() == everything
    to_trash(data, "game:viejo", "origin:g1:gone")
    versions.to_trash(CFG, "g1", V2)
    return everything


def test_purgar_los_tres_tipos_borra_en_la_nube_y_mover_a_la_papelera_no(w, data, monkeypatch, clock):  # noqa: F811
    everything = fill(w, data)
    clock.now += worker_module.SWEEP
    w.step()
    assert keys() == everything and not pending(data)
    assert purge(monkeypatch) == 2
    w.step()
    gone = ORPHANS | {ORIGIN, f"versions/g1/{V2}/lap.zip"}
    assert keys() == everything - gone and not pending(data)
    assert not any(hidden(k) for k in gone)
    assert not list((data / "locks").glob("viejo*"))


def restore(data, game):  # noqa: F811
    for e in orphans.list_trash(data, 30):
        for it in e["items"]:
            if it["game"] == game:
                return orphans.restore_from_trash(data, e["entry"], it["index"])
    raise AssertionError(game)


def test_un_elemento_restaurado_no_se_borra(w, data, monkeypatch):  # noqa: F811
    everything = fill(w, data)
    restore(data, "viejo")
    assert purge(monkeypatch) == 2
    assert {d.key for d in pending(data)} == {ORIGIN, f"versions/g1/{V2}/lap.zip"}
    w.step()
    assert keys() == everything - {ORIGIN, f"versions/g1/{V2}/lap.zip"}


def test_manifiesto_ilegible_no_borra_nada(w, data, monkeypatch):  # noqa: F811
    everything = fill(w, data)
    for e in trash.entries(data):
        (e / trash.MANIFEST).write_text("{roto", encoding="utf-8")
    assert purge(monkeypatch) == 2
    w.step()
    assert keys() == everything


def test_manifiesto_manipulado_no_sale_de_lo_suyo(w, data, monkeypatch):  # noqa: F811
    seed(data)
    old_game(data)
    w.step()
    entry = trash.new_entry(data)
    mk(entry, "x/s.sav", "x")
    froms = [
        "../otro-hub/current/g1",
        "hub/../../otro-hub/current/g1",
        "hub/..",
        "hub",
        "versions/viejo/../g1",
        f"versions/viejo/{V1}/../pc",
        "versions/viejo/no-es-fecha/hub",
        f"versions/viejo/{V1}",
        "hub/g1",  # de otro juego que el del elemento
        "/hub/viejo",
        None,
        7,
    ]
    item = {"kind": "game", "game": "viejo", "restored": False}
    items = [{**item, "moves": [{"from": f, "to": "x"}]} for f in froms]
    items += [{**item, "moves": [{"from": "hub/viejo", "to": "../../../hub/g1"}]}, {**item, "moves": 3}, 5]
    trash.write_manifest(entry, datetime.now(timezone.utc), items)
    everything = keys()
    assert purge(monkeypatch) == 1 and not pending(data)
    w.step()
    assert keys() == everything


def test_una_copia_vacia_en_la_papelera_no_borra_la_de_la_nube(w, data, monkeypatch):  # noqa: F811
    """La partida se perdió a mano: lo que se purga es una carpeta vacía."""
    old_game(data)
    w.step()
    (data / "hub/viejo/s.sav").unlink()
    to_trash(data, "game:viejo")
    purge(monkeypatch)
    w.step()
    assert keys() == {"current/viejo.zip", "indice.json"}


def test_si_sigue_en_otra_entrada_de_la_papelera_no_se_borra(w, data, monkeypatch):  # noqa: F811
    old_game(data)
    w.step()
    to_trash(data, "game:viejo")
    first = next(iter(trash.entries(data)))
    old_game(data)
    to_trash(data, "game:viejo")
    man = trash.read_manifest(first)
    assert man
    trash.write_manifest(first, datetime(2020, 1, 1, tzinfo=timezone.utc), man["items"])
    assert orphans.purge_expired() == 1 and pending(data)
    w.step()
    assert keys() == ORPHANS | {"indice.json"} and not pending(data)
    purge(monkeypatch)
    w.step()
    assert keys() == {"indice.json"}


# --- restaurada mientras tanto ---


def test_restaurar_antes_de_que_se_borre(w, data):  # noqa: F811
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    mk(data, f"versions/g1/{V1}/pc/s.sav", "vieja pc")
    w.step()
    assert keys() == SEEDED - {f"versions/g1/{V1}/hub.zip"} and not pending(data)


@pytest.mark.parametrize("fails", [False, True])
def test_restaurada_entre_comprobar_y_borrar_se_vuelve_a_subir(w, data, monkeypatch, tmp_path, clock, fails):  # noqa: F811
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)

    def back(key):
        if key.endswith("/pc.zip"):
            mk(data, f"versions/g1/{V1}/pc/s.sav", "vieja pc")
            if fails:
                raise client.CloudError("err.cloud.failed", reason="InternalError")

    spy(monkeypatch, back)
    w.step()
    clock.now += worker_module.RETRY_FIRST
    CloudWorker(lambda: CFG, clock).step()  # aunque el hub se reinicie justo entonces
    assert content(f"versions/g1/{V1}/pc.zip", tmp_path) == {"s.sav": "vieja pc"}
    assert keys() == SEEDED - {f"versions/g1/{V1}/hub.zip"} and not pending(data)


def test_corte_justo_tras_borrar_y_restaurada_despues(w, data, monkeypatch, tmp_path, clock):  # noqa: F811
    """El proceso muere con la copia ya borrada en la nube y sin apuntarlo: el registro no puede darla por subida."""
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    real = client.CloudClient.delete

    def die(self, key):
        real(self, key)
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(client.CloudClient, "delete", die)
        with pytest.raises(KeyboardInterrupt):
            w.step()
    for src in ("pc", "hub"):
        mk(data, f"versions/g1/{V1}/{src}/s.sav", f"vieja {src}")
    CloudWorker(lambda: CFG, clock).step()
    assert keys() == SEEDED and not pending(data)
    assert content(f"versions/g1/{V1}/pc.zip", tmp_path) == {"s.sav": "vieja pc"}


# --- la opción y la función apagada ---


def test_con_keep_no_se_encola_ni_se_borra(w, data, monkeypatch, pool):  # noqa: F811
    everything = fill(w, data)
    cloud.update(on_delete="keep")
    pool.calls.clear()
    prune_versions(data, "g1", 1)
    purge(monkeypatch)
    assert not pending(data)
    w.step()
    assert keys() == everything and deletes(pool) == []


def test_cambiar_a_keep_descarta_lo_pendiente(w, data):  # noqa: F811
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    assert pending(data)
    cloud.update(on_delete="keep")
    w.step()
    assert keys() == SEEDED and not pending(data)
    cloud.update(on_delete="delete")
    w.step()
    assert keys() == SEEDED


def test_cambiar_a_keep_a_mitad_de_los_borrados(w, data, monkeypatch):  # noqa: F811
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    spy(monkeypatch, lambda key: cloud.update(on_delete="keep"))
    w.step()
    assert len(SEEDED - keys()) == 1 and not pending(data)


def test_apagada_no_encola_y_lo_encolado_espera(w, data, pool):  # noqa: F811
    seed(data)
    mk(data, "versions/g1/2026-03-01_000000/pc/s.sav", "otra")
    w.step()
    prune_versions(data, "g1", 2)
    cloud.update(enabled=False)
    prune_versions(data, "g1", 1)
    pool.calls.clear()
    w.step()
    assert len(pending(data)) == 2 and pool.calls == []
    cloud.update(enabled=True)
    w.step()
    assert keys() == {
        "current/g1.zip",
        "indice.json",
        f"versions/g1/{V2}/lap.zip",
        "versions/g1/2026-03-01_000000/pc.zip",
    }


def test_otro_contenedor_no_recibe_los_borrados_del_anterior(w, data, endpoint):  # noqa: F811
    seed(data)
    w.step()
    first = bucket()
    prune_versions(data, "g1", 1)
    connect(endpoint, make_bucket(endpoint, versioned=True))
    url, name = bucket()
    mine = f"{cloud.load().hub_id}/versions/g1/{V1}/pc.zip"
    admin(url).put_object(name, mine, io.BytesIO(b"x"), 1)
    w.step()
    assert mine.split("/", 1)[1] in keys() and not pending(data)
    connect(endpoint, first[1])
    w.step()
    assert keys() == SEEDED


# --- nunca por comparar ---


@pytest.mark.parametrize("what", ["hub", "versions", "hub/g1", "versions/g1", ""])
def test_datos_vacios_o_sin_montar_no_borran_nada(w, data, pool, clock, what):  # noqa: F811
    seed(data)
    w.step()
    shutil.rmtree(data / what)
    pool.calls.clear()
    prune_versions(data, "g1", 2)
    clock.now += worker_module.SWEEP
    w.step()
    CloudWorker(lambda: CFG, Clock()).step()
    assert keys() == SEEDED and deletes(pool) == []


def test_lo_ajeno_queda_intacto(w, data):  # noqa: F811
    seed(data)
    w.step()
    url, name = bucket()
    hub = cloud.load().hub_id
    gone = f"versions/g1/{V1}/pc.zip"
    others = {
        gone,
        f"otro-hub/{gone}",
        f"{hub}/{gone}.bak",
        f"{hub}/{gone}/dentro",
        f"{hub}/versions/g1/{V1}/notas.txt",
    }
    for k in others:
        admin(url).put_object(name, k, io.BytesIO(b"x"), 1)
    prune_versions(data, "g1", 1)
    w.step()
    left = set(all_versions(url, name))
    assert others <= left and f"{hub}/{gone}" not in left


@pytest.mark.parametrize(
    "key", ["indice.json", "versions/g1", "current/../g1.zip", "", "../otro-hub/current/g1.zip", None, 3]
)
def test_un_aviso_manipulado_se_descarta(w, data, pool, key):  # noqa: F811
    seed(data)
    w.step()
    d = data / "cloud/queue"
    d.mkdir(parents=True, exist_ok=True)
    notice = {"op": "delete", "key": key, "target": cloud.load().target}
    (d / "a.json").write_text(json.dumps(notice), encoding="utf-8")
    (d / "b.json").write_text(json.dumps({"op": "delete"}), encoding="utf-8")
    pool.calls.clear()
    w.step()
    assert not list(d.glob("*.json")) and deletes(pool) == [] and keys() == SEEDED


@pytest.mark.parametrize("versioned", [True, False])
def test_clave_que_ya_no_existe_es_un_exito(w, data, endpoint, versioned):  # noqa: F811
    connect(endpoint, make_bucket(endpoint, versioned=versioned))
    seed(data)
    w.step()
    url, name = bucket()
    gone = f"{cloud.load().hub_id}/versions/g1/{V1}/pc.zip"
    c = client.CloudClient(client.Connection(endpoint, "auto", name, *creds()))
    c.delete(gone)
    prune_versions(data, "g1", 1)
    w.step()
    assert not pending(data) and status(w)["state"] == "idle"
    assert keys() == {"current/g1.zip", "indice.json", f"versions/g1/{V2}/lap.zip"}
    assert gone not in all_versions(url, name)  # ni una marca de borrado


def creds():
    s = cloud.load()
    return s.access_key or "", s.secret_key or ""


# --- fallos ---


def test_sin_red_se_borra_despues_tambien_tras_reiniciar(w, data, monkeypatch, clock):  # noqa: F811
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    offline(monkeypatch)
    w.step()
    st = status(w)
    assert st["state"] == "error" and st["error"]["code"] == "err.cloud.unreachable"
    assert len(pending(data)) == 2 and st["count"] == 4  # siguen en la nube
    online(monkeypatch)
    w = CloudWorker(lambda: CFG, clock)
    w.step()
    assert keys() == {"current/g1.zip", "indice.json", f"versions/g1/{V2}/lap.zip"}
    assert not pending(data) and status(w)["state"] == "idle" and status(w)["count"] == 2


@pytest.mark.parametrize("http,code,err", [(403, "AccessDenied", "forbidden"), (500, "InternalError", "failed")])
def test_no_poder_borrar_se_ve_se_reintenta_y_no_impide_subir(w, data, monkeypatch, clock, http, code, err):  # noqa: F811
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    mk(data, "hub/g2/s.sav", "dos")
    queue.mark(data, "g2")
    p = broken(monkeypatch, http, code, lambda m, u: m == "DELETE" or "versions" in u.split("?")[-1])
    w.step()
    st = status(w)
    assert keys() == SEEDED | {"current/g2.zip"}
    assert st["state"] == "error" and st["error"]["code"] == f"err.cloud.{err}" and st["pending"] == 0
    p.calls.clear()
    w.step()
    assert not [u for m, u in p.calls if V1 in u]  # espera antes de repetir
    online(monkeypatch)
    clock.now += worker_module.RETRY_FIRST
    w.step()
    assert keys() == {"current/g1.zip", "current/g2.zip", "indice.json", f"versions/g1/{V2}/lap.zip"}
    assert status(w)["state"] == "idle"


def test_sin_espacio_en_la_nube_se_borra_igualmente(w, data, monkeypatch):  # noqa: F811
    """Bajar el límite es justo lo que libera sitio."""
    seed(data)
    w.step()
    broken(monkeypatch, 403, "QuotaExceeded", lambda m, u: m == "PUT")
    mk(data, "hub/g1/s.sav", "nuevo")
    prune_versions(data, "g1", 1)
    w.step()
    assert f"versions/g1/{V1}/pc.zip" not in keys() and not pending(data)


def test_juego_ocupado_el_borrado_espera(w, data):  # noqa: F811
    from app.shared.sync import locking

    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    with locking.locked(data / "locks/g1.lock"):
        w.step()
        assert keys() == SEEDED and len(pending(data)) == 2 and status(w)["error"] is None
    w.step()
    assert not pending(data)


# --- reubicar ---


def moved(data, extra=()):  # noqa: F811
    """Claves nuevas de «viejo» en g1, según lo que hay en local."""
    return {f"versions/g1/{v['version']}/{s['source']}.zip" for v in list_versions(data, "g1") for s in v["sources"]}


def test_reubicar_borra_lo_antiguo_solo_con_lo_nuevo_subido(w, data, monkeypatch, clock):  # noqa: F811
    old_game(data)
    w.step()
    assert keys() == ORPHANS | {"indice.json"}
    relocate(data)
    new = moved(data)
    assert len(new) == 3
    spy(monkeypatch, lambda key: new <= keys() or pytest.fail("aún no estaba lo nuevo"))
    broken(monkeypatch, 500, "InternalError", lambda m, u: m == "PUT" and "/versions/g1/" in u)
    w.step()
    next_pass(w, clock)
    assert keys() >= ORPHANS and len(pending(data)) == 3
    online(monkeypatch)
    w = CloudWorker(lambda: CFG, clock)  # y sobrevive a un reinicio
    w.step()
    next_pass(w, clock)
    assert keys() == new | {"indice.json"} and not pending(data)
    assert status(w)["state"] == "idle" and status(w)["count"] == 3


def test_reubicar_con_corte_de_red_en_medio(w, data, monkeypatch, clock):  # noqa: F811
    old_game(data)
    w.step()
    relocate(data)
    offline(monkeypatch)
    w.step()
    online(monkeypatch)
    assert keys() == ORPHANS | {"indice.json"}
    clock.now += worker_module.RETRY_MAX
    w.step()
    next_pass(w, clock)
    assert keys() == moved(data) | {"indice.json"} and not pending(data)


def test_reubicar_con_keep_conserva_lo_antiguo(w, data, clock):  # noqa: F811
    old_game(data)
    w.step()
    cloud.update(on_delete="keep")
    relocate(data)
    w.step()
    next_pass(w, clock)
    assert keys() == ORPHANS | moved(data) | {"indice.json"} and not pending(data)


def test_reubicar_sobre_una_clave_que_ya_estaba_en_la_nube(w, data, clock, tmp_path):  # noqa: F811
    """La nube guarda de antes otra copia con el nombre que recibe la reubicada: no vale como confirmación."""
    mk(data, f"versions/g1/{V1}/hub/s.sav", "de g1")
    w.step()
    shutil.rmtree(data / f"versions/g1/{V1}")
    old_game(data)
    w.step()
    relocate(data)
    w.step()
    next_pass(w, clock)
    assert content(f"versions/g1/{V1}/hub.zip", tmp_path) == {"s.sav": "v1"}
    assert not keys() & ORPHANS and not pending(data)
    assert content(next(iter(keys() - moved(data) - {"indice.json"})), tmp_path) == {"s.sav": "de g1"}


def test_reubicar_y_podar_lo_nuevo_antes_de_subirlo(w, data, clock):  # noqa: F811
    """Bajo el límite del destino, lo sumado se poda al momento: es un borrado explícito de esa copia."""
    old_game(data)
    w.step()
    relocate(data, cfg=limited(1))
    new = moved(data)
    assert len(new) == 1
    w.step()
    next_pass(w, clock)
    next_pass(w, clock)
    assert keys() == new | {"indice.json"} and not pending(data)


def test_reubicar_y_lo_nuevo_acaba_en_la_papelera(w, data, clock, monkeypatch):  # noqa: F811
    """Sin subir y en la papelera, la copia antigua es la única de la nube: se queda hasta que se purgue."""
    old_game(data)
    w.step()
    relocate(data)
    versions.to_trash(CFG, "g1", V1)
    w.step()
    next_pass(w, clock)
    assert keys() == {f"versions/viejo/{V1}/hub.zip", "indice.json"} | moved(data)
    assert len(pending(data)) == 1 and status(w)["state"] == "idle"
    purge(monkeypatch)
    next_pass(w, clock)
    next_pass(w, clock)
    assert keys() == moved(data) | {"indice.json"} and not pending(data)


def test_reubicar_y_lo_nuevo_desaparece_sin_borrarlo_desde_aqui(w, data, clock):  # noqa: F811
    """Borrado a mano o carpeta sin montar: la antigua es la única copia que queda. Se conserva, sin aviso eterno."""
    old_game(data)
    w.step()
    relocate(data)
    shutil.rmtree(data / "versions")
    w.step()
    next_pass(w, clock)
    assert keys() == ORPHANS | {"indice.json"} and not pending(data)


def test_reubicar_dos_veces_seguidas(w, data, clock):  # noqa: F811
    old_game(data)
    w.step()
    relocate(data)
    g2 = parse_config({**RAW, "games": {"g2": RAW["games"]["g2"]}})
    it = next(i for i in orphans.scan(g2, data) if i["id"] == "game:g1")
    orphans.relocate(lambda: g2, data, it["id"], it["token"], "g2")
    w.step()
    for _ in range(3):
        next_pass(w, clock)
    new = {f"versions/g2/{v['version']}/{s['source']}.zip" for v in list_versions(data, "g2") for s in v["sources"]}
    assert len(new) == 3 and keys() == new | {"indice.json"} and not pending(data)


def test_reubicar_deshecho_no_borra_nada(w, data, monkeypatch, clock):  # noqa: F811
    old_game(data)
    mk(data, "state/viejo.json", "{}")
    w.step()

    def fail(*a):
        raise trash.TrashError("err.orphans.unsafe")

    monkeypatch.setattr(trash, "move_in", fail)
    with pytest.raises(trash.TrashError):
        relocate(data)
    assert not pending(data)
    w.step()
    next_pass(w, clock)
    assert keys() == ORPHANS | {"indice.json"}


@pytest.mark.parametrize("move", [lambda data: to_trash(data, "game:viejo"), relocate])
def test_no_se_comprueba_un_borrado_a_mitad_de_un_movimiento(w, data, monkeypatch, move):  # noqa: F811
    """Entre que los datos salen de su sitio y se escribe el manifiesto no están en ninguno de los dos."""
    old_game(data)
    mk(data, "state/viejo.json", "{}")
    real, seen = trash.move_in, []

    def move_in(*a):
        t = threading.Thread(target=lambda: seen.append(w._kept("current/viejo.zip")), daemon=True)
        t.start()
        t.join(0.2)
        assert not seen
        return real(*a)

    monkeypatch.setattr(trash, "move_in", move_in)
    move(data)


# --- nunca la última copia de algo que nadie ha borrado ---

VIEJA = f"versions/viejo/{V1}/pc.zip"


def relocate_to(data, source, target):  # noqa: F811
    """Reubica `source` en `target`, el único juego de la config: así se pueden encadenar."""
    cfg = parse_config({**RAW, "games": {target: {**RAW["games"]["g2"], "name": target}}})
    it = next(i for i in orphans.scan(cfg, data) if i["id"] == f"game:{source}")
    orphans.relocate(lambda: cfg, data, it["id"], it["token"], target)


def passes(w, clock, n=6):  # noqa: F811
    for _ in range(n):
        clock.now += worker_module.RETRY_MAX
        w.step()


def texts(tmp_path):
    """{clave: contenido} de todas las copias de la nube."""
    return {k: content(k, tmp_path)["s.sav"] for k in keys() - {"indice.json"}}


def fail_puts(monkeypatch, folder):
    broken(monkeypatch, 500, "InternalError", lambda m, u: m == "PUT" and folder in u)


def one_uploaded(w, data):  # noqa: F811
    mk(data, f"versions/viejo/{V1}/pc/s.sav", "A")
    w.step()
    assert VIEJA in keys()


def test_reubicar_no_ocupa_el_nombre_de_una_version_en_la_papelera(w, data, clock, tmp_path):  # noqa: F811
    one_uploaded(w, data)
    relocate_to(data, "viejo", "g1")
    versions.to_trash(CFG, "g1", V1)
    mk(data, f"versions/otro/{V1}/pc/s.sav", "E")
    relocate_to(data, "otro", "g1")
    assert [v["version"] for v in list_versions(data, "g1")] == [f"{V1[:17]}-1"]
    passes(w, clock)
    assert texts(tmp_path) == {VIEJA: "A", f"versions/g1/{V1[:17]}-1/pc.zip": "E"}
    restore(data, "g1")  # y así tampoco choca al restaurar
    passes(w, clock)
    assert sorted(texts(tmp_path).values()) == ["A", "E"] and not pending(data)


def test_reubicar_no_ocupa_un_nombre_con_un_aviso_pendiente(w, data, clock, monkeypatch, tmp_path):  # noqa: F811
    one_uploaded(w, data)
    relocate_to(data, "viejo", "g1")
    relocate_to(data, "g1", "g2")
    mk(data, f"versions/otro/{V1}/pc/s.sav", "E")
    relocate_to(data, "otro", "g1")
    fail_puts(monkeypatch, "/versions/g2/")
    passes(w, clock)
    assert "A" in texts(tmp_path).values()
    online(monkeypatch)
    passes(w, clock)
    assert sorted(texts(tmp_path).values()) == ["A", "E"] and not pending(data)


def test_un_nombre_ocupado_por_otra_via_no_confirma_la_reubicacion(w, data, clock, tmp_path):  # noqa: F811
    """Una sincronización con la misma fecha (reloj atrasado) puede ocupar el nombre: lo subido no es la copia."""
    one_uploaded(w, data)
    relocate_to(data, "viejo", "g1")
    versions.to_trash(CFG, "g1", V1)
    mk(data, f"versions/g1/{V1}/pc/s.sav", "E")
    passes(w, clock)
    assert texts(tmp_path) == {VIEJA: "A", f"versions/g1/{V1}/pc.zip": "E"} and not pending(data)


def test_reubicar_dos_partidas_actuales_del_mismo_juego(w, data, clock, monkeypatch, tmp_path):  # noqa: F811
    """La segunda no se llegó a subir: que lo esté en su sitio nuevo no confirma la primera."""
    mk(data, "hub/viejo/s.sav", "A1")
    w.step()
    relocate_to(data, "viejo", "g1")
    mk(data, "hub/viejo/s.sav", "A2")
    relocate_to(data, "viejo", "g2")
    fail_puts(monkeypatch, "/versions/g1/")
    passes(w, clock)
    assert sorted(texts(tmp_path).values()) == ["A1", "A2"]
    online(monkeypatch)
    passes(w, clock)
    assert sorted(texts(tmp_path).values()) == ["A1", "A2"] and not pending(data)


@pytest.mark.parametrize("before", [False, True])
def test_purgar_una_partida_no_borra_la_que_la_sustituyo(w, data, clock, monkeypatch, tmp_path, before):  # noqa: F811
    """La papelera guarda la partida anterior; la que está en la nube con esa clave se ha reubicado sin subir aún."""
    mk(data, "hub/viejo/s.sav", "A1")
    to_trash(data, "game:viejo")
    mk(data, "hub/viejo/s.sav", "A2")
    w.step()
    relocate_to(data, "viejo", "g1")
    fail_puts(monkeypatch, "/versions/g1/")
    if before:
        passes(w, clock)
    purge(monkeypatch)
    passes(w, clock)
    assert texts(tmp_path) == {"current/viejo.zip": "A2"}
    online(monkeypatch)
    passes(w, clock)
    assert list(texts(tmp_path).values()) == ["A2"] and "current/viejo.zip" not in keys() and not pending(data)


def test_lo_rescatado_no_ocupa_el_nombre_de_una_version_en_la_papelera(w, data, clock, monkeypatch, tmp_path):  # noqa: F811
    """Al purgarla se borraría lo rescatado, que puede ser la única copia de otra partida."""
    seed(data)
    w.step()
    (data / "cloud/uploaded.json").unlink()
    url, name = bucket()
    now = admin(url).stat_object(name, f"{cloud.load().hub_id}/current/g1.zip").last_modified
    assert now
    stamp = now.astimezone().strftime("%Y-%m-%d_%H%M%S")
    mk(data, f"versions/g1/{stamp}/hub/s.sav", "a la papelera")
    versions.to_trash(CFG, "g1", stamp)
    mk(data, "hub/g1/s.sav", "otra")
    queue.mark(data, "g1")
    w.step()
    assert "actual" in texts(tmp_path).values()
    purge(monkeypatch)
    passes(w, clock)
    assert "actual" in texts(tmp_path).values() and not pending(data)


def test_registro_perdido_a_medias_de_una_reubicacion(w, data, clock, monkeypatch, tmp_path):  # noqa: F811
    """El registro nuevo da por subido lo que había de antes con ese nombre: hay que volver a pedir la subida."""
    mk(data, f"versions/g1/{V1}/pc/s.sav", "otra de antes")
    one_uploaded(w, data)
    shutil.rmtree(data / "versions/g1")
    relocate_to(data, "viejo", "g1")
    fail_puts(monkeypatch, "/versions/g1/")
    w.step()
    assert [d.ready for d in pending(data)] == [True]
    (data / "cloud/uploaded.json").unlink()
    online(monkeypatch)
    real, seen = worker_module.registry.save, []

    def save(*a):
        seen.append([d.ready for d in pending(data)])
        real(*a)

    monkeypatch.setattr(worker_module.registry, "save", save)
    passes(CloudWorker(lambda: CFG, clock), clock)
    assert seen[0] == [False]  # antes de guardar el registro: si el proceso muere entre medias, no pasa nada
    found = texts(tmp_path)
    assert found.pop(f"versions/g1/{V1}/pc.zip") == "A"
    assert list(found.values()) == ["otra de antes"] and not pending(data)


def test_ida_y_vuelta_con_los_datos_desaparecidos_no_espera_siempre(w, data, clock, tmp_path):  # noqa: F811
    one_uploaded(w, data)
    new = f"versions/g1/{V1}/pc.zip"
    queue.delete_moved(data, [(VIEJA, new), (new, VIEJA)])
    shutil.rmtree(data / "versions")
    passes(w, clock)
    assert texts(tmp_path) == {VIEJA: "A"} and not pending(data)


def test_ida_y_vuelta_que_desaparece_tras_borrar_la_antigua(w, data, clock, tmp_path):  # noqa: F811
    one_uploaded(w, data)
    new = f"versions/g1/{V1}/pc.zip"
    (data / "versions/viejo").rename(data / "versions/g1")
    queue.delete_moved(data, [(VIEJA, new)])
    w.step()
    queue.delete_moved(data, [(new, VIEJA)])
    shutil.rmtree(data / "versions")
    passes(w, clock)
    assert list(texts(tmp_path).values()) == ["A"] and not pending(data)


def test_vuelve_a_existir_con_otro_contenido(w, data, clock, tmp_path):  # noqa: F811
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    mk(data, f"versions/g1/{V1}/pc/s.sav", "otro contenido")
    passes(w, clock)
    found = texts(tmp_path)
    assert found[f"versions/g1/{V1}/pc.zip"] == "otro contenido"
    assert found.keys() >= SEEDED - {f"versions/g1/{V1}/hub.zip", "indice.json"} and not pending(data)


def test_reubicar_sobre_una_clave_ya_subida_y_la_antigua_vuelve(w, data, clock, tmp_path):  # noqa: F811
    """El aviso se descarta, pero lo que haya en la nube con el nombre nuevo sigue sin ser la copia reubicada."""
    mk(data, f"versions/g1/{V1}/pc/s.sav", "de antes")
    one_uploaded(w, data)
    shutil.rmtree(data / "versions/g1")
    relocate_to(data, "viejo", "g1")
    mk(data, f"versions/viejo/{V1}/pc/s.sav", "B")
    passes(w, clock)
    found = texts(tmp_path)
    assert found[f"versions/g1/{V1}/pc.zip"] == "A" and found[VIEJA] == "B" and not pending(data)


# --- «keep» olvida lo pendiente ---


def policy(web, value):
    assert web.put("/api/cloud/on-delete", json={"on_delete": value}).status_code == 200


def test_keep_y_otra_vez_delete_no_ejecuta_los_borrados_antiguos(web, w, data, clock):  # noqa: F811
    seed(data)
    w.step()
    prune_versions(data, "g1", 1)
    queue.mark(data, "g1")
    policy(web, "delete")
    assert len(pending(data)) == 2  # guardar lo mismo no los toca
    policy(web, "keep")
    assert not pending(data) and queue.waiting(data)  # lo demás de la cola sigue
    policy(web, "delete")
    passes(w, clock)
    assert keys() == SEEDED


@pytest.mark.parametrize("step", ["stat", "save"])
def test_keep_mientras_se_atiende_un_borrado(web, w, data, clock, monkeypatch, step):  # noqa: F811
    """El worker ya ha leído el aviso: ni lo escribe de nuevo ni borra."""
    one_uploaded(w, data)
    relocate_to(data, "viejo", "g1")
    if step == "stat":
        w.step()  # pide subir la nueva; la siguiente pasada la comprueba y borra la antigua
        assert [d.ready for d in pending(data)] == [True]
    where, attr = (client.CloudClient, "stat") if step == "stat" else (worker_module.registry, "save")
    real, done = getattr(where, attr), []

    def change(*a):
        if not done:
            done.append(1)
            policy(web, "keep")
            policy(web, "delete")
        return real(*a)

    monkeypatch.setattr(where, attr, change)
    passes(w, clock)
    assert done and VIEJA in keys() and not pending(data)


def test_keep_mientras_se_apunta_un_borrado(web, data, monkeypatch):  # noqa: F811
    seed(data)
    real, threads = queue._add, []

    def add(*a):
        if not threads:
            threads.append(threading.Thread(target=policy, args=(web, "keep")))
            threads[0].start()
            threads[0].join(0.3)
        real(*a)

    monkeypatch.setattr(queue, "_add", add)
    prune_versions(data, "g1", 1)
    threads[0].join()
    assert not pending(data)


# --- una partida reubicada que la nube podría perder ---

GONE = f"versions/g2/{V1}/hub.zip"


def test_purgar_lo_reubicado_no_arrastra_otra_partida(w, data, clock, monkeypatch, tmp_path):  # noqa: F811
    """La nube tenía S0 y se reubicó S1, que se purga: S0 sigue en local como versión, pero aún no se ha subido."""
    mk(data, "hub/viejo/s.sav", "S0")
    w.step()
    mk(data, f"versions/viejo/{V1}/hub/s.sav", "S0")
    mk(data, "hub/viejo/s.sav", "S1")
    relocate_to(data, "viejo", "g1")
    versions.to_trash(CFG, "g1", next(v["version"] for v in list_versions(data, "g1") if v["version"] != V1))
    fail_puts(monkeypatch, "/versions/g1/")
    purge(monkeypatch)
    passes(w, clock)
    assert "S0" in texts(tmp_path).values()
    assert "current/viejo.zip" not in {d.key for d in queue.deletions(data)}
    # y sigue siendo la única: tampoco se reemplaza
    mk(data, "hub/viejo/s.sav", "S2")
    queue.mark(data, "viejo")
    next_pass(w, clock)
    assert {"S0", "S2"} <= set(texts(tmp_path).values())


def test_purgar_lo_reubicado_y_ya_subido_borra_la_antigua(w, data, clock, monkeypatch, tmp_path):  # noqa: F811
    mk(data, "hub/viejo/s.sav", "A1")
    w.step()
    broken(monkeypatch, 403, "AccessDenied", lambda m, u: m in ("DELETE", "POST"))
    relocate_to(data, "viejo", "g1")
    passes(w, clock, 2)
    assert list(texts(tmp_path).values()) == ["A1", "A1"]
    versions.to_trash(CFG, "g1", list_versions(data, "g1")[0]["version"])
    purge(monkeypatch)
    online(monkeypatch)
    w.wake()
    passes(w, clock)
    assert texts(tmp_path) == {} and not pending(data)


@pytest.mark.parametrize("uploaded", [False, True])
def test_un_borrado_no_arrastra_una_reubicacion_que_no_es_esa(w, data, clock, tmp_path, uploaded):  # noqa: F811
    """A→B se descarta porque B ha desaparecido. Otro A→C, con C borrada a propósito, no puede llevarse A."""
    mk(data, "hub/viejo/s.sav", "A1")
    if uploaded:
        mk(data, f"versions/g2/{V1}/hub/s.sav", "otra")
    w.step()
    shutil.rmtree(data / "hub/viejo")
    shutil.rmtree(data / "versions", ignore_errors=True)
    queue.delete_moved(data, [("current/viejo.zip", f"versions/g1/{V1}/hub.zip")])
    w.step()
    assert not pending(data)
    queue.delete_moved(data, [("current/viejo.zip", GONE)])
    queue.delete(data, [GONE])
    passes(w, clock)
    assert texts(tmp_path) == {"current/viejo.zip": "A1"} and not pending(data)


@pytest.mark.parametrize("waiting", [True, False])
def test_otra_partida_no_reemplaza_la_reubicada_sin_subir(w, data, clock, monkeypatch, tmp_path, waiting):  # noqa: F811
    """Con los borrados en espera por un fallo, o con la reubicación hecha a mitad de una pasada."""
    seed(data)
    mk(data, "hub/viejo/s.sav", "A1")
    w.step()
    fail_puts(monkeypatch, "/versions/g1/")
    real, done = w._send_index, []

    def move(*args):
        if not done:
            done.append(relocate_to(data, "viejo", "g1"))
            mk(data, "hub/viejo/s.sav", "A2")
            queue.mark(data, "viejo")
        return real(*args)

    if waiting:
        prune_versions(data, "g1", 1)
        broken(monkeypatch, 403, "AccessDenied", lambda m, u: m in ("DELETE", "POST"))
        w.step()
        fail_puts(monkeypatch, "/versions/g1/")
    monkeypatch.setattr(w, "_send_index", move)
    passes(w, clock)
    assert {"A1", "A2"} <= set(texts(tmp_path).values())
