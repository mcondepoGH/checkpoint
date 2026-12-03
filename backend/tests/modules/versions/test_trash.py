"""Mover una versión guardada a la papelera (DELETE /api/versions/{game}/{version}). Todo en tmp_path."""

import json
import sys

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core import settings
from app.main import create_app
from app.modules.orphans import service as orphans
from app.shared.api.auth import Auth
from app.shared.sync import locking, trash

sin_symlinks = pytest.mark.skipif(sys.platform == "win32", reason="symlinks en Windows exigen privilegios")

V1, V2 = "2026-01-01_100000", "2026-02-03_040506"


@pytest.fixture
def cl(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CONFIG_PATH", tmp_path / "config" / "config.yaml")
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(settings, "STATIC_DIR", tmp_path / "static")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "devices": {"pc": {"name": "PC", "host": "h1", "user": "u", "os": "linux"}},
                "max_versions": 2,
                "games": {"g": {"name": "Juego", "devices": ["pc"], "paths": {"pc": "/p"}}},
            }
        ),
        encoding="utf-8",
    )
    c = TestClient(create_app(Auth("admin", "pw-test-1234", 1, rounds=4)))
    c.data = tmp_path / "data"
    assert c.post("/api/login", json={"user": "admin", "password": "pw-test-1234"}).status_code == 200
    return c


def mk(data, rel, content="x"):
    p = data / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def seed(data):
    for v, srcs in ((V1, ("pc", "hub")), (V2, ("pc", "gone"))):
        for s in srcs:
            mk(data, f"versions/g/{v}/{s}/s.sav", "abcd")


def test_mueve_a_la_papelera_con_manifiesto(cl):
    seed(cl.data)
    r = cl.delete(f"/api/versions/g/{V1}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    entry = cl.data / "trash" / body["entry"]
    assert not (cl.data / "versions" / "g" / V1).exists()
    assert (cl.data / "versions" / "g" / V2).is_dir()  # la otra no se toca
    assert (entry / "versions" / "g" / V1 / "pc" / "s.sav").read_text(encoding="utf-8") == "abcd"
    man = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
    (item,) = man["items"]
    assert item["kind"] == "version" and item["game"] == "g" and item["source"] == V1
    assert (item["size"], item["files"], item["versions"]) == (8, 2, 1)
    assert item["oldest"] == item["newest"] == "2026-01-01 10:00:00"
    assert item["restored"] is False
    assert sorted(m["from"] for m in item["moves"]) == [f"versions/g/{V1}/hub", f"versions/g/{V1}/pc"]
    assert all(m["to"] == f"versions/g/{V1}/{m['from'].rsplit('/', 1)[1]}" for m in item["moves"])


def test_desaparece_del_listado_y_baja_el_limite(cl):
    seed(cl.data)
    assert cl.get("/api/versions/g/limit").json()["count"] == 2
    assert cl.delete(f"/api/versions/g/{V2}").status_code == 200
    assert [v["id"] if "id" in v else v["version"] for v in cl.get("/api/versions/g").json()] == [V1]
    assert cl.get("/api/versions/g/limit").json()["count"] == 1


def test_no_existe_es_404(cl):
    seed(cl.data)
    r = cl.delete("/api/versions/g/2030-01-01_000000")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "err.versions.not_found"
    assert cl.delete("/api/versions/nope/" + V1).status_code == 404  # juego desconocido


# «..» lo normaliza el cliente (/api/versions/) y no casa con la ruta; «%2e%2e» llega al servicio y lo rechaza VERSION_RE;
# con «%2f» la ruta no casa (405).
@pytest.mark.parametrize(
    "name,status",
    [
        ("..", 405),
        ("%2e%2e", 400),
        ("hub", 400),
        ("x", 400),
        ("2026-01-01", 400),
        ("%2e%2e%2fhub", 405),
        ("..%5c..", 400),
        (V1 + "%0A", 400),  # salto de línea final
        ("٢٠٢٦-٠١-٠١_١٠٠٠٠٠", 400),  # dígitos Unicode
    ],
)
def test_nombre_no_valido_no_borra_fuera(cl, name, status):
    seed(cl.data)
    mk(cl.data, "hub/g/keep.sav", "k")
    r = cl.delete(f"/api/versions/g/{name}")
    assert r.status_code == status, r.text
    assert (cl.data / "hub/g/keep.sav").exists()
    assert (cl.data / "versions" / "g" / V1 / "pc" / "s.sav").exists()
    assert not (cl.data / "trash").exists()


@sin_symlinks
def test_symlink_no_se_sigue(cl, tmp_path):
    seed(cl.data)
    out = tmp_path / "fuera"
    mk(out, "a.sav")
    (cl.data / "versions" / "g" / "2026-03-03_030303").symlink_to(out, target_is_directory=True)
    r = cl.delete("/api/versions/g/2026-03-03_030303")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "err.versions.unsafe"
    assert (out / "a.sav").exists()
    # un enlace dentro de la versión tampoco: no se mueve nada
    (cl.data / "versions" / "g" / V1 / "link").symlink_to(out, target_is_directory=True)
    r = cl.delete(f"/api/versions/g/{V1}")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "err.versions.unsafe"
    assert (cl.data / "versions" / "g" / V1 / "pc" / "s.sav").exists()
    assert (out / "a.sav").exists()


def test_exige_sesion_y_origin(cl):
    seed(cl.data)
    r = cl.delete(f"/api/versions/g/{V1}", headers={"origin": "http://evil.example"})
    assert r.status_code == 403
    assert (cl.data / "versions" / "g" / V1).exists()
    anon = TestClient(cl.app)
    assert anon.delete(f"/api/versions/g/{V1}").status_code == 401
    assert (cl.data / "versions" / "g" / V1).exists()


def test_juego_ocupado_es_409(cl):
    seed(cl.data)
    h = locking.acquire(cl.data / "locks" / "g.lock")
    try:
        r = cl.delete(f"/api/versions/g/{V1}")
    finally:
        h.release()
    assert r.status_code == 409 and r.json()["detail"]["code"] == "err.versions.busy"
    assert (cl.data / "versions" / "g" / V1).exists()


def test_version_vacia_se_quita_sin_papelera(cl):
    (cl.data / "versions" / "g" / V1).mkdir(parents=True)
    r = cl.delete(f"/api/versions/g/{V1}")
    assert r.status_code == 200 and r.json()["entry"] is None
    assert not (cl.data / "versions" / "g" / V1).exists()


def test_aparece_en_la_papelera_y_se_restaura(cl):
    seed(cl.data)
    entry = cl.delete(f"/api/versions/g/{V1}").json()["entry"]
    (t,) = cl.get("/api/orphans/trash").json()
    assert t["entry"] == entry
    (it,) = t["items"]
    assert (it["kind"], it["game"], it["source"], it["size"], it["versions"]) == ("version", "g", V1, 8, 1)
    r = cl.post("/api/orphans/trash/restore", json={"entry": entry, "item": it["index"]})
    assert r.status_code == 200, r.text
    assert (cl.data / "versions" / "g" / V1 / "pc" / "s.sav").read_text(encoding="utf-8") == "abcd"
    assert (cl.data / "versions" / "g" / V1 / "hub" / "s.sav").exists()
    assert cl.get("/api/versions/g/limit").json()["count"] == 2
    assert cl.get("/api/orphans/trash").json() == []


def test_restaurar_con_conflicto(cl):
    seed(cl.data)
    entry = cl.delete(f"/api/versions/g/{V1}").json()["entry"]
    mk(cl.data, f"versions/g/{V1}/pc/otro.sav")
    r = cl.post("/api/orphans/trash/restore", json={"entry": entry, "item": 0})
    assert r.status_code == 409


def test_servicio_directo_deja_entrada_valida(cl):
    seed(cl.data)
    cl.delete(f"/api/versions/g/{V1}")
    (e,) = orphans.list_trash(cl.data, 30)
    orphans.restore_from_trash(cl.data, e["entry"], 0)
    assert not list(trash.entries(cl.data))


def test_fallo_al_escribir_el_manifiesto_deshace_todo(cl, monkeypatch):
    seed(cl.data)

    def boom(*a, **k):
        raise OSError("disco lleno")

    monkeypatch.setattr(trash, "write_manifest", boom)
    r = cl.delete(f"/api/versions/g/{V1}")
    assert r.status_code == 500 and r.json()["detail"]["code"] == "err.versions.move_failed"
    assert (cl.data / "versions" / "g" / V1 / "pc" / "s.sav").exists()
    assert (cl.data / "versions" / "g" / V1 / "hub" / "s.sav").exists()
    assert list(trash.entries(cl.data)) == []


def test_fallo_al_mover_el_segundo_hijo_vuelve_todo(cl, monkeypatch, caplog):
    seed(cl.data)
    real, n = trash.move_in, []

    def flaky(*a, **k):
        n.append(1)
        if len(n) == 2:
            raise trash.TrashError("err.orphans.unsafe")
        return real(*a, **k)

    monkeypatch.setattr(trash, "move_in", flaky)
    with caplog.at_level("WARNING"):
        r = cl.delete(f"/api/versions/g/{V1}")
    assert r.status_code == 500 and r.json()["detail"]["code"] == "err.versions.move_failed"
    for src in ("pc", "hub"):
        assert (cl.data / "versions" / "g" / V1 / src / "s.sav").read_text(encoding="utf-8") == "abcd"
    assert list(trash.entries(cl.data)) == []
    assert any("papelera" in r.message for r in caplog.records)


def test_hijo_con_nombre_no_simple_se_rechaza_sin_mover_nada(cl):
    seed(cl.data)
    mk(cl.data, f"versions/g/{V1}/.oculto/f")
    r = cl.delete(f"/api/versions/g/{V1}")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "err.versions.unsafe"
    assert (cl.data / "versions" / "g" / V1 / "pc" / "s.sav").exists()
    assert not (cl.data / "trash").exists()


@sin_symlinks
@pytest.mark.parametrize("link", ["versions", "versions/g"])
def test_symlink_en_un_ancestro_no_se_sigue(cl, tmp_path, link):
    out = tmp_path / "fuera"
    for v in (V1,):
        mk(out, f"{'g/' if link == 'versions' else ''}{v}/pc/s.sav")
    (cl.data).mkdir(parents=True, exist_ok=True)
    if link == "versions/g":
        (cl.data / "versions").mkdir()
    (cl.data / link).symlink_to(out, target_is_directory=True)
    r = cl.delete(f"/api/versions/g/{V1}")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "err.versions.unsafe"
    assert list(out.rglob("s.sav"))
    assert not (cl.data / "trash").exists()


def test_la_papelera_no_cuenta_carpetas_vacias(cl):
    seed(cl.data)
    (cl.data / "versions" / "g" / "2026-05-05_050505").mkdir()
    assert cl.get("/api/versions/g/limit").json()["count"] == 2


def test_rmdir_fallido_avisa(cl, monkeypatch, caplog):
    seed(cl.data)
    real = type(cl.data).rmdir

    def rmdir(self):
        if self.name == V1:
            raise OSError("ocupado")
        return real(self)

    monkeypatch.setattr(type(cl.data), "rmdir", rmdir)
    with caplog.at_level("WARNING"):
        r = cl.delete(f"/api/versions/g/{V1}")
    assert r.status_code == 200
    assert any("carpeta vacía" in x.message for x in caplog.records)


def test_restaurar_no_poda_la_restaurada(cl):
    seed(cl.data)  # límite 2
    entry = cl.delete(f"/api/versions/g/{V1}").json()["entry"]
    mk(cl.data, "versions/g/2026-03-03_030303/pc/s.sav")  # nueva: ya hay 2
    assert cl.post("/api/orphans/trash/restore", json={"entry": entry, "item": 0}).status_code == 200
    names = sorted(p.name for p in (cl.data / "versions" / "g").iterdir())
    assert V1 in names and "2026-03-03_030303" in names and V2 not in names


def _manifest(cl, entry):
    mp = cl.data / "trash" / entry / "manifest.json"
    return mp, json.loads(mp.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(**{"from": "hub/g"}),  # carpeta entera del hub, no un origen de una versión
        lambda m: m.update(**{"from": "versions/g/hub"}),  # sin versión
        lambda m: m.update(**{"from": "versions/otro/%s/pc" % V1}),  # otro juego
        lambda m: m.update(**{"from": "versions/g/no-version/pc"}),
    ],
)
def test_manifiesto_manipulado_se_rechaza(cl, mutate):
    seed(cl.data)
    entry = cl.delete(f"/api/versions/g/{V1}").json()["entry"]
    mp, man = _manifest(cl, entry)
    mutate(man["items"][0]["moves"][0])
    mp.write_text(json.dumps(man), encoding="utf-8")
    r = cl.post("/api/orphans/trash/restore", json={"entry": entry, "item": 0})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "err.orphans.trash_unknown"
    assert not (cl.data / "hub" / "g").exists()


def test_restaurar_con_el_nombre_ya_ocupado_es_409(cl):
    seed(cl.data)
    entry = cl.delete(f"/api/versions/g/{V1}").json()["entry"]
    mk(cl.data, f"versions/g/{V1}/otro/f")  # misma versión con otro origen: no se fusiona
    r = cl.post("/api/orphans/trash/restore", json={"entry": entry, "item": 0})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "err.orphans.restore_conflict"
    assert not (cl.data / "versions" / "g" / V1 / "pc").exists()


def test_version_re_estricta():
    from app.shared.sync.versions import VERSION_RE

    assert VERSION_RE.match(V1) and VERSION_RE.match(V1 + "-3")
    assert not VERSION_RE.match(V1 + "\n")
    assert not VERSION_RE.match("٢٠٢٦-٠١-٠١_١٠٠٠٠٠")


def test_limit_incluye_los_dias_de_papelera(cl, monkeypatch):
    seed(cl.data)
    assert cl.get("/api/versions/g/limit").json()["trash_ttl_days"] == settings.TRASH_TTL_DAYS
    monkeypatch.setattr(settings, "TRASH_TTL_DAYS", 7)
    assert cl.get("/api/versions/g/limit").json()["trash_ttl_days"] == 7
