"""Marcas «este juego cambió»: las dejan los puntos de entrada reales, y solo con la nube activada."""

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core import settings as core
from app.main import create_app
from app.modules.orphans import service as orphans
from app.modules.versions import service as versions
from app.shared.api.auth import Auth
from app.shared.cloud import queue
from app.shared.cloud import settings as cloud
from app.shared.config.models import parse_config
from app.shared.sync import trash
from app.shared.sync.engine import list_versions, restore_version, run_sync
from fakes import LocalTransport
from test_hook_files import commit, e_of, put

PW = "clave-de-prueba"
V1, V2 = "2026-01-01_100000", "2026-02-03_040506"
RAW = {
    "devices": {
        "deck": {"name": "Deck", "http": True, "os": "linux"},
        "pc": {"name": "PC", "host": "h1", "user": "u", "os": "linux"},
        "lap": {"name": "Portátil", "host": "h2", "user": "u", "os": "linux"},
    },
    "games": {
        "g1": {"name": "Uno", "devices": ["pc", "lap"], "paths": {"pc": "/p", "lap": "/l"}},
        "g2": {"name": "Dos", "devices": ["deck", "pc"], "paths": {"deck": "/d", "pc": "/p2"}},
    },
}
CFG = parse_config(RAW)


def mk(root, rel, text="x"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "CONFIG_PATH", tmp_path / "config" / "config.yaml")
    monkeypatch.setattr(core, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(core, "STATIC_DIR", tmp_path / "static")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "config.yaml").write_text(yaml.safe_dump(RAW, allow_unicode=True), encoding="utf-8")
    cloud.update(enabled=True)
    return tmp_path / "data"


def sync(data, tmp_path):
    tr = {"pc": LocalTransport(tmp_path / "pc"), "lap": LocalTransport(tmp_path / "lap")}
    return run_sync(CFG, "g1", False, data, lambda m: None, tr)


def test_sincronizar_marca_el_juego(data, tmp_path):
    mk(tmp_path / "pc", "p/s.sav", "uno")
    (tmp_path / "lap/l").mkdir(parents=True)
    assert sync(data, tmp_path)["result"] == "ok"
    assert queue.waiting(data)
    assert queue.take(data) == {"g1"}
    assert queue.take(data) == set() and not queue.waiting(data)


def test_apagada_no_deja_nada(data, tmp_path):
    cloud.update(enabled=False)
    mk(tmp_path / "pc", "p/s.sav", "uno")
    (tmp_path / "lap/l").mkdir(parents=True)
    assert sync(data, tmp_path)["result"] == "ok"
    assert not (data / "cloud").exists()


def test_sin_ajustes_no_los_crea(data, tmp_path):
    cloud.path().unlink()
    queue.mark(data, "g1")
    assert not cloud.path().exists() and not (data / "cloud").exists()


def test_un_fallo_al_marcar_no_afecta_a_la_sincronizacion(data, tmp_path):
    mk(data, "cloud", "un fichero donde iba la carpeta")
    mk(tmp_path / "pc", "p/s.sav", "uno")
    (tmp_path / "lap/l").mkdir(parents=True)
    assert sync(data, tmp_path)["result"] == "ok"
    assert (data / "hub/g1/s.sav").read_text(encoding="utf-8") == "uno"
    cloud.path().write_text("{roto", encoding="utf-8")
    queue.mark(data, "g1")


def test_subida_http_marca_el_juego(data):
    c = TestClient(create_app(Auth("admin", PW, 1, rounds=4)))
    assert c.post("/api/login", json={"user": "admin", "password": PW}).status_code == 200
    c.key = c.post("/api/devices/deck/apikey").json()["key"]
    assert put(c, "s.sav", b"nuevo", game="g2").status_code == 200
    assert queue.take(data) == set()  # en staging aún no ha cambiado nada
    r = commit(c, None, [e_of("s.sav", b"nuevo")], game="g2")
    assert r.status_code == 200, r.text
    assert queue.take(data) == {"g2"}


def test_restaurar_marca_el_juego(data):
    mk(data, "hub/g1/s.sav", "actual")
    mk(data, f"versions/g1/{V1}/pc/s.sav", "vieja")
    restore_version(CFG, "g1", V1, "pc", data)
    assert queue.take(data) == {"g1"}
    assert len(list_versions(data, "g1")) == 2


def test_sincronizar_desde_la_cli_en_otro_proceso(data, tmp_path):
    local = tmp_path / "saves"
    mk(local, "s.sav", "uno")
    raw = {
        "devices": {"pc": {"name": "PC", "local": True, "os": "windows" if os.name == "nt" else "linux"}},
        "games": {"g1": {"name": "Uno", "devices": ["pc"], "paths": {"pc": local.as_posix()}}},
    }
    core.CONFIG_PATH.write_text(yaml.safe_dump(raw), encoding="utf-8")
    env = {**os.environ, "CHECKPOINT_HOME_DIR": str(tmp_path), "CHECKPOINT_RUNTIME": "native"}
    r = subprocess.run(
        [sys.executable, "-m", "app.cli", "sync", "g1"],
        cwd=Path(core.__file__).parents[2],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert (data / "hub/g1/s.sav").is_file() and queue.take(data) == {"g1"}


def orphan(data):
    mk(data, "hub/viejo/s.sav", "a")
    mk(data, f"versions/viejo/{V1}/hub/s.sav", "b")
    mk(data, "state/viejo.json", "{}")
    return next(i for i in orphans.scan(CFG, data) if i["id"] == "game:viejo")


def test_reubicar_marca_los_dos_juegos(data):
    it = orphan(data)
    orphans.relocate(lambda: CFG, data, it["id"], it["token"], "g1")
    assert queue.take(data) == {"g1", "viejo"}


def test_reubicar_deshecho_marca_los_dos_juegos(data, monkeypatch):
    it = orphan(data)

    def fail(*a):
        raise trash.TrashError("err.orphans.unsafe")

    monkeypatch.setattr(trash, "move_in", fail)
    with pytest.raises(trash.TrashError):
        orphans.relocate(lambda: CFG, data, it["id"], it["token"], "g1")
    assert (data / f"versions/viejo/{V1}/hub/s.sav").is_file()
    assert queue.take(data) == {"g1", "viejo"}


def test_restaurar_de_la_papelera_marca_el_juego(data):
    it = orphan(data)
    assert orphans.move_to_trash(lambda: CFG, data, [{"id": it["id"], "token": it["token"]}])["moved"]
    queue.take(data)
    entry = next(iter(trash.entries(data)))
    orphans.restore_from_trash(data, entry.name, 0)
    assert queue.take(data) == {"viejo"}


def test_borrado_de_version_deshecho_marca_el_juego(data, monkeypatch):
    mk(data, f"versions/g1/{V1}/hub/s.sav", "a")
    mk(data, f"versions/g1/{V1}/pc/s.sav", "b")
    real, calls = trash.move_in, []

    def second_fails(*a):
        calls.append(a)
        if len(calls) == 2:
            raise OSError("disco")
        return real(*a)

    monkeypatch.setattr(trash, "move_in", second_fails)
    with pytest.raises(Exception, match="move_failed"):
        versions.to_trash(CFG, "g1", V1)
    assert (data / f"versions/g1/{V1}/hub/s.sav").is_file()
    assert queue.take(data) == {"g1"}


def test_lo_que_no_es_un_cambio_se_conserva(data):
    """La cola guardará también borrados explícitos: quien solo entiende los cambios no los pierde."""
    queue.mark(data, "g1")
    other = data / "cloud" / "queue" / "otro.json"
    other.write_text(json.dumps({"op": "delete", "keys": ["versions/g1/x"]}), encoding="utf-8")
    (data / "cloud" / "queue" / "roto.json").write_text("{", encoding="utf-8")
    assert queue.take(data) == {"g1"}
    assert [p.name for p in (data / "cloud" / "queue").iterdir()] == ["otro.json"]


def test_mover_a_la_papelera_con_el_lock_abierto_por_la_subida(data, monkeypatch):
    """En Windows no se puede borrar un fichero abierto: el lock que sobra no puede dejar la papelera sin manifiesto."""
    it = orphan(data)
    real = Path.unlink

    def unlink(self, missing_ok=False):
        if self.name == "viejo.lock":
            raise PermissionError(13, "en uso")
        real(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    r = orphans.move_to_trash(lambda: CFG, data, [{"id": it["id"], "token": it["token"]}])
    assert len(r["moved"]) == 1 and all(trash.read_manifest(e) for e in trash.entries(data))


def test_los_borrados_salen_en_el_orden_en_que_se_apuntaron(tmp_path, monkeypatch):
    """El resultado de dos avisos encadenados depende de cuál se mire antes, y el orden de un listado no es fiable."""
    names = iter(range(99, 0, -1))  # nombres que ordenados quedarían al revés
    monkeypatch.setattr(queue.uuid, "uuid4", lambda: uuid.UUID(int=next(names) << 96))
    monkeypatch.setattr(queue.settings, "is_enabled", lambda: True)
    monkeypatch.setattr(queue.settings, "load", lambda: SimpleNamespace(on_delete="delete", target="t"))
    real = Path.glob
    monkeypatch.setattr(Path, "glob", lambda self, pattern: sorted(real(self, pattern)))  # como lista NTFS
    keys = [f"current/g{i}.zip" for i in range(5)]
    for key in keys:
        queue.delete(tmp_path, [key])
    assert [d.key for d in queue.deletions(tmp_path)] == keys
