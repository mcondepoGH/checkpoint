import os
import sys

import pytest

from checkpoint_core.gameproc import (
    KEYS,
    is_game_env,
    norm_prefix,
    parse_reg_appid,
    running_appid,
    steam_appid,
)

posix = pytest.mark.skipif(sys.platform == "win32", reason="rutas POSIX")


def test_keys():
    assert KEYS == ("SteamAppId", "SteamOverlayGameId", "GAME_NAME", "WINEPREFIX")


def test_steam_appid_directo():
    assert steam_appid({"SteamAppId": "620"}) == 620


def test_steam_appid_default_usa_overlay():
    assert steam_appid({"SteamAppId": "default", "SteamOverlayGameId": "1245620"}) == 1245620


def test_steam_appid_overlay_64_bits_usa_32_bajos():
    # El GameID de Steam lleva el appid en los 32 bits bajos y metadatos arriba.
    assert steam_appid({"SteamOverlayGameId": str((7 << 32) | 1245620)}) == 1245620


@pytest.mark.parametrize(
    "env",
    [{}, {"SteamAppId": "abc"}, {"SteamAppId": "0"}, {"SteamAppId": "-3"}, {"SteamOverlayGameId": "x"}],
)
def test_steam_appid_ninguno(env):
    assert steam_appid(env) is None


def test_steam_igual_y_distinto():
    assert is_game_env({"SteamAppId": "620"}, 620, None)
    assert not is_game_env({"SteamAppId": "621"}, 620, None)


def test_steam_default_con_overlay():
    env = {"SteamAppId": "default", "SteamOverlayGameId": "620"}
    assert is_game_env(env, 620, None)


def test_steam_sin_appid_de_juego():
    assert not is_game_env({"SteamAppId": "620"}, None, None)


def test_env_vacio():
    assert not is_game_env({}, 620, "/a/pfx/save")


def test_lutris_dentro_del_prefijo():
    env = {"GAME_NAME": "g", "WINEPREFIX": "/a/pfx"}
    assert is_game_env(env, None, "/a/pfx/drive_c/save")
    assert is_game_env(env, None, "/a/pfx")


def test_lutris_fuera_del_prefijo():
    env = {"GAME_NAME": "g", "WINEPREFIX": "/a/pfx"}
    assert not is_game_env(env, None, "/b/save")


def test_lutris_no_compara_por_cadena():
    # /pfx final se quita (Proton): /a/w/pfx equivale a /a/w, y /a/w2 no está dentro.
    env = {"GAME_NAME": "g", "WINEPREFIX": "/a/w/pfx"}
    assert not is_game_env(env, None, "/a/w2/save")
    env = {"GAME_NAME": "g", "WINEPREFIX": "/a/wine"}
    assert not is_game_env(env, None, "/a/wine2/save")


def test_lutris_prefijo_con_barra_final_y_pfx():
    assert is_game_env({"GAME_NAME": "g", "WINEPREFIX": "/a/w/"}, None, "/a/w/x")
    assert is_game_env({"GAME_NAME": "g", "WINEPREFIX": "/a/w/pfx"}, None, "/a/w/steamuser")


def test_lutris_requiere_game_name_y_prefijo():
    assert not is_game_env({"WINEPREFIX": "/a/w"}, None, "/a/w/x")
    assert not is_game_env({"GAME_NAME": "g"}, None, "/a/w/x")
    assert not is_game_env({"GAME_NAME": "", "WINEPREFIX": "/a/w"}, None, "/a/w/x")
    assert not is_game_env({"GAME_NAME": "g", "WINEPREFIX": ""}, None, "/a/w/x")
    assert not is_game_env({"GAME_NAME": "g", "WINEPREFIX": "/a/w"}, None, None)


def test_proceso_steam_con_game_name_no_es_lutris():
    env = {"SteamAppId": "999", "GAME_NAME": "g", "WINEPREFIX": "/a/w"}
    assert not is_game_env(env, 620, "/a/w/save")


@posix
def test_norm_prefix_symlink(tmp_path):
    real = tmp_path / "real"
    (real / "pfx").mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(real)
    assert norm_prefix(str(link) + "/") == os.path.realpath(real)
    assert norm_prefix(str(link / "pfx")) == os.path.realpath(real)
    env = {"GAME_NAME": "g", "WINEPREFIX": str(link)}
    assert is_game_env(env, None, str(real / "pfx" / "drive_c"))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("\r\nHKEY_CURRENT_USER\\Software\\Valve\\Steam\r\n    RunningAppID    REG_DWORD    0x1a2b\r\n\r\n", 6699),
        ("    runningappid\tREG_DWORD\t0X10\n", 16),
        ("    RunningAppID    REG_DWORD    0x0\n", None),
        ("    AutoLoginUser    REG_SZ    pepe\n", None),
        ("", None),
        ("ERROR: The system was unable to find the specified registry key or value.", None),
        ("    RunningAppID    REG_DWORD    zzz\n", None),
    ],
)
def test_parse_reg_appid(text, expected):
    assert parse_reg_appid(text) == expected


class _FakeWinreg:
    HKEY_CURRENT_USER = "HKCU"
    KEY_READ = 1

    def __init__(self, value=None, error=None):
        self.value, self.error, self.opened = value, error, None

    def OpenKey(self, root, path, reserved=0, access=0):
        if self.error:
            raise self.error
        self.opened = (root, path)
        return self

    def QueryValueEx(self, key, name):
        assert name == "RunningAppID"
        return (self.value, 4)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_running_appid_valor():
    fake = _FakeWinreg(value=1245620)
    assert running_appid(fake) == 1245620
    assert fake.opened == ("HKCU", "Software\\Valve\\Steam")


def test_running_appid_cero():
    assert running_appid(_FakeWinreg(value=0)) is None


def test_running_appid_clave_ausente():
    assert running_appid(_FakeWinreg(error=FileNotFoundError())) is None


def test_running_appid_fuera_de_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert running_appid() is None


@pytest.mark.skipif(sys.platform != "win32", reason="registro de Windows")
def test_running_appid_real():
    v = running_appid()  # una sola lectura: el juego puede cerrarse entre dos
    assert v is None or v > 0
