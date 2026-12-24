"""Lo que el resto del hub sabe de una recuperación: la poda en pausa y los nombres de otros dispositivos."""

import json
import subprocess
import sys

import pytest

from app import cli
from app.core import settings as core
from app.shared.cloud import devices, index, pause
from app.shared.sync import locking
from app.shared.sync.versions import list_versions, prune_versions

from test_index import CFG

NAMES = ["2026-01-01_100000", "2026-01-02_100000", "2026-01-02_100000-1"]
HOLD = "import sys; from app.shared.cloud import pause; r = pause.take(sys.argv[1]); print('ya', flush=True); sys.stdin.read()"


@pytest.fixture
def data(tmp_path):
    for v in NAMES:
        (tmp_path / "versions" / "g1" / v / "deck").mkdir(parents=True)
        (tmp_path / "versions" / "g1" / v / "deck" / "s.sav").write_text("x", encoding="utf-8")
    return tmp_path


def test_la_poda_espera_a_que_termine(data):
    messages = []
    release = pause.take(data)
    assert prune_versions(data, "g1", 1, messages.append) == [] and len(messages) == 1
    with pytest.raises(locking.LockBusy):
        pause.take(data)
    release()
    assert prune_versions(data, "g1", 1) == NAMES[:-1]
    pause.take(data)()  # y se puede volver a empezar


def test_la_poda_espera_a_otro_proceso_y_no_se_queda_parada_si_muere(data):
    with subprocess.Popen(
        [sys.executable, "-c", HOLD, str(data)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as other:
        assert other.stdout.readline() == "ya\n"
        assert prune_versions(data, "g1", 1) == []
        other.kill()
    assert prune_versions(data, "g1", 1) == NAMES[:-1]


def test_nombres_de_dispositivos_de_otro_hub(data):
    assert devices.load(data) == {}
    devices.remember(data, {"deck": "Deck de Ana"})
    devices.remember(data, {"tv": "Tele"})
    assert devices.load(data) == {"deck": "Deck de Ana", "tv": "Tele"}

    def source(names):
        return {k: v for k, v in list_versions(data, "g1", names)[0]["sources"][0].items() if k in ("name", "unknown")}

    assert source({"pc": "PC"}) == {"name": "Deck de Ana", "unknown": True}
    assert source({"deck": "Mi Deck"}) == {"name": "Mi Deck"}  # la configuración manda
    assert source(None) == {"name": "deck"}
    for damaged in ("{", "[]", json.dumps({"deck": 5})):
        (data / "cloud" / devices.FILE).write_text(damaged, encoding="utf-8")
        assert source({}) == {"name": "deck", "unknown": True}


def test_si_no_se_pueden_guardar_los_nombres_no_queda_el_temporal(data, monkeypatch):
    devices.remember(data, {"deck": "Deck"})
    with pytest.raises(UnicodeEncodeError):
        devices.remember(data, {"tv": "\ud800"})

    def full(*_args):
        raise OSError(28, "lleno")

    monkeypatch.setattr(devices.os, "replace", full)
    with pytest.raises(OSError):
        devices.remember(data, {"tv": "Tele"})
    assert [f.name for f in (data / "cloud").iterdir()] == [devices.FILE] and devices.load(data) == {"deck": "Deck"}


def test_en_la_consola_tambien_sale_su_nombre(data, monkeypatch, capsys):
    config = data / "config.yaml"
    config.write_text(
        "devices: {pc: {name: PC, host: h, user: u, os: linux}}\n"
        "games: {g1: {name: Uno, devices: [pc], paths: {pc: /p}}}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(core, "CONFIG_PATH", config)
    monkeypatch.setattr(core, "DATA_DIR", data)
    devices.remember(data, {"deck": "Deck de Ana"})
    monkeypatch.setattr(sys, "argv", ["cli", "versions", "g1"])
    assert cli.main() == 0
    assert "Deck de Ana(1)" in capsys.readouterr().out


def test_sus_nombres_entran_en_el_indice_solo_si_tienen_copias():
    known = {"deck": "Deck de Ana", "tv": "Tele", "pc": "Otro PC"}
    data = index.build(CFG, None, set(), {"deck", "pc"}, known)
    assert data["devices"] == {"pc": {"name": "Mi PC"}, "deck": {"name": "Deck de Ana"}}
