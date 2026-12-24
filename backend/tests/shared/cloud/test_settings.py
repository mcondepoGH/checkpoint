"""Fichero propio de la conexión a la nube (`cloud.json`): cifrado, permisos, id del hub y fichero dañado."""

import json
import os
import secrets
import stat
import threading

import pytest

from app.core import settings as core
from app.shared.cloud import settings


@pytest.fixture(autouse=True)
def _config(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "CONFIG_PATH", tmp_path / "config" / "config.yaml")


def test_por_defecto_apagada_y_borrar_en_la_nube():
    s = settings.load()
    assert (s.enabled, s.on_delete, s.endpoint, s.access_key, s.secret_key) == (False, "delete", "", None, None)
    assert settings.path() == core.CONFIG_PATH.parent / "cloud.json"


def test_id_del_hub_estable():
    first = settings.load().hub_id
    assert len(first) >= 16
    settings.update(endpoint="https://s3.example.com")
    assert settings.load().hub_id == first == json.loads(settings.path().read_text(encoding="utf-8"))["hub_id"]


def test_claves_cifradas_en_disco():
    access, hidden = secrets.token_hex(8), secrets.token_hex(16)
    settings.update(access_key=access, secret_key=hidden)
    raw = settings.path().read_text(encoding="utf-8")
    assert access not in raw and hidden not in raw
    s = settings.load()
    assert (s.access_key, s.secret_key) == (access, hidden)
    assert hidden not in repr(s)


@pytest.mark.skipif(os.name != "posix", reason="permisos POSIX")
def test_permisos_0600():
    settings.update(access_key="a", secret_key="b")
    assert stat.S_IMODE(settings.path().stat().st_mode) == 0o600
    assert list(settings.path().parent.glob(".cloud-*")) == []


@pytest.mark.parametrize("content", ["{no json", "[]", "{}", '{"hub_id": 3}', '{"hub_id": "abc", "enabled": "si"}'])
def test_fichero_danado_es_error_y_no_se_pisa(content):
    settings.path().parent.mkdir(parents=True)
    settings.path().write_text(content, encoding="utf-8")
    with pytest.raises(settings.SettingsError):
        settings.load()
    with pytest.raises(settings.SettingsError):
        settings.update(enabled=True)
    assert settings.path().read_text(encoding="utf-8") == content


def test_secreto_distinto_no_borra_el_cifrado():
    access, hidden = secrets.token_hex(8), secrets.token_hex(16)
    settings.update(access_key=access, secret_key=hidden)
    hub = core.CONFIG_PATH.parent / "hub.secret"
    original = hub.read_bytes()
    hub.write_text(secrets.token_hex(32), encoding="utf-8")
    assert (settings.load().access_key, settings.load().secret_key) == (None, None)
    changed = settings.update(on_delete="keep")
    assert changed.access_key is None and hidden not in repr(changed)
    hub.write_bytes(original)
    s = settings.load()
    assert (s.access_key, s.secret_key, s.on_delete) == (access, hidden, "keep")


def test_con_el_secreto_cambiado_se_guardan_claves_nuevas():
    settings.update(access_key=secrets.token_hex(8), secret_key=secrets.token_hex(16))
    (core.CONFIG_PATH.parent / "hub.secret").write_text(secrets.token_hex(32), encoding="utf-8")
    access, hidden = secrets.token_hex(8), secrets.token_hex(16)
    settings.update(access_key=access, secret_key=hidden)
    s = settings.load()
    assert (s.access_key, s.secret_key) == (access, hidden)


def test_escrituras_concurrentes_no_se_pisan():
    ids = set()

    def a():
        ids.add(settings.update(enabled=True).hub_id)

    def b():
        ids.add(settings.update(on_delete="keep").hub_id)

    threads = [threading.Thread(target=f) for f in (a, b) * 8]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    s = settings.load()
    assert (s.enabled, s.on_delete) == (True, "keep") and ids == {s.hub_id}
