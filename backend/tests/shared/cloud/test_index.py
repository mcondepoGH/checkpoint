"""Índice legible del hub en la nube: nombres para recuperar, y nada más."""

import json

from app.shared.cloud import index
from app.shared.config.models import parse_config

CFG = parse_config(
    {
        "devices": {"pc": {"name": "Mi PC", "host": "10.9.8.7", "user": "usuariox", "os": "linux"}},
        "games": {"g1": {"name": "Uñó", "devices": ["pc"], "paths": {"pc": "/ruta/privada"}, "steam_appid": 400}},
    }
)


def test_nombres_y_appid_sin_direcciones_rutas_ni_usuarios():
    data = index.build(CFG, None, set(), set())
    assert data == {
        "format": 1,
        "games": {"g1": {"name": "Uñó", "steam_appid": 400}},
        "devices": {"pc": {"name": "Mi PC"}},
    }
    raw = index.dump(data)
    for private in (b"10.9.8.7", b"usuariox", b"privada"):
        assert private not in raw
    assert index.parse(raw) == data and index.dump(index.parse(raw)) == raw


def test_conserva_lo_borrado_de_la_configuracion_mientras_tenga_copias():
    previous = {
        "format": 1,
        "games": {
            "g1": {"name": "Viejo", "steam_appid": None},
            "g2": {"name": "Dos", "steam_appid": 7},
            "g3": {"name": "Tres", "steam_appid": None},
        },
        "devices": {"deck": {"name": "Deck"}, "tv": {"name": "Tele"}},
    }
    data = index.build(CFG, previous, {"g1", "g2"}, {"deck", "hub"})
    assert data["games"] == {"g1": {"name": "Uñó", "steam_appid": 400}, "g2": {"name": "Dos", "steam_appid": 7}}
    assert data["devices"] == {"pc": {"name": "Mi PC"}, "deck": {"name": "Deck"}}


def test_un_indice_ajeno_o_danado_no_mete_nada_raro():
    assert index.parse(b"\xff no es json") is None
    assert index.parse(b"[" * 200_000) is None
    assert index.parse(b"[]") is None and index.parse(b'{"format": 9}') is None
    raw = {
        "format": 1,
        "games": {"a": {"name": 5}, "b": {"name": "B", "steam_appid": True, "extra": "x"}, "c": "c"},
        "devices": [],
    }
    assert index.parse(json.dumps(raw).encode()) == {
        "format": 1,
        "games": {"b": {"name": "B", "steam_appid": None}},
        "devices": {},
    }


def test_nombres_e_ids_que_no_se_pueden_escribir_en_utf8():
    named = {"a": {"name": "\ud800"}, "\ud800": {"name": "A"}, "b": {"name": "B 日本 😀"}}
    found = index.parse(json.dumps({"format": 1, "games": named, "devices": named}).encode())
    assert set(found["games"]) == set(found["devices"]) == {"b"} and index.dump(found)
