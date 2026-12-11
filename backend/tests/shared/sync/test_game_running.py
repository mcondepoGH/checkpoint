"""game_running: el juego abierto se detecta por `process` o, sin él, por el entorno del proceso (Steam/Lutris)."""

import subprocess
import sys

import pytest

from app.shared.config.models import Device
from app.shared.sync.transport import LocalDeviceTransport, PosixTransport, TransportError, WindowsTransport
from app.shared.sync.transport import local as L
from app.shared.sync.transport import posix as P
from app.shared.sync.transport.base import Transport

solo_linux = pytest.mark.skipif(sys.platform == "win32", reason="/proc solo existe en Linux")


class T(Transport):
    def __init__(self, envs=(), running=False):
        self.envs, self.running, self.asked = list(envs), running, []

    def process_running(self, name):
        self.asked.append(name)
        return self.running

    def game_envs(self):
        assert not self.running, "con process no debe leerse el entorno"
        return self.envs


def test_with_process_it_wins_and_never_reads_env():
    t = T(running=True)
    assert t.game_running("g.exe", 10, "/x") is True and t.asked == ["g.exe"]


def test_without_process_steam_appid_matches():
    assert T([{"SteamAppId": "10"}]).game_running(None, 10, None) is True
    assert T([{"SteamOverlayGameId": str((2 << 32) | 10)}]).game_running("", 10, None) is True


def test_without_process_lutris_prefix_matches(tmp_path):
    env = {"GAME_NAME": "g", "WINEPREFIX": str(tmp_path / "pfx")}
    assert T([env]).game_running(None, None, str(tmp_path / "pfx" / "drive_c" / "s")) is True


def test_without_process_foreign_env_does_not_match():
    assert T([{"SteamAppId": "99"}]).game_running(None, 10, "/nada/aqui") is False


def test_without_process_appid_or_path_is_false_and_reads_nothing():
    assert T().game_running(None, None, None) is False


def test_default_game_envs_is_empty_windows_ssh_unchanged():
    dev = Device(name="W", host="h", user="u", os="windows")
    assert WindowsTransport(dev).game_envs() == []
    assert WindowsTransport(dev).game_running(None, 10, "C:/s") is False


# ---- SSH ----
def test_ssh_command_is_fixed_and_filters_keys():
    # el comando no lleva datos del juego y solo deja pasar las claves de gameproc
    assert all(k in P.ENV_CMD for k in ("SteamAppId", "SteamOverlayGameId", "GAME_NAME", "WINEPREFIX"))
    assert "bash" not in P.ENV_CMD
    # prefiltro: un solo grep sobre todos los environ antes del bucle por proceso
    assert P.ENV_CMD.startswith("for f in $(grep -l")


@solo_linux
def test_ssh_command_only_outputs_the_four_keys(tmp_path):
    for pid, env in {
        "1": b"HOME=/root\0TOKEN=secreto\0SteamAppId=10\0PATH=/bin\0",
        "22": b"GAME_NAME=x\0WINEPREFIX=/w\0API_KEY=zzz\0",
        "333": b"HOME=/h\0",
    }.items():
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "environ").write_bytes(env)
    (tmp_path / "self").mkdir()  # no numérico: ignorado
    cmd = P.ENV_CMD.replace("/proc/", f"{tmp_path}/")
    out = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0 and "secreto" not in out.stdout and "zzz" not in out.stdout and "HOME" not in out.stdout
    assert P.parse_envs(out.stdout) == [
        {"SteamAppId": "10"},
        {"GAME_NAME": "x", "WINEPREFIX": "/w"},
    ]


def test_parse_envs_robust_to_odd_lines():
    out = "SteamAppId=5\nbasura\n=vacia\nOTRA=1\nWINEPREFIX=/a=b\n@@\n\n@@\n@@\nGAME_NAME=g\n"
    assert P.parse_envs(out) == [{"SteamAppId": "5", "WINEPREFIX": "/a=b"}, {"GAME_NAME": "g"}]


def posix(monkeypatch, rc=0, out=b"", err=b""):
    seen = []

    def run(a, timeout=0, stdin=None):
        seen.append(a)
        return subprocess.CompletedProcess(a, rc, out, err)

    monkeypatch.setattr("app.shared.sync.transport.base._run", run)
    return PosixTransport(Device(name="E", host="10.0.0.5", user="u", os="linux")), seen


def test_posix_game_envs_over_ssh(monkeypatch):
    t, seen = posix(monkeypatch, out=b"SteamAppId=10\n@@\n")
    assert t.game_running(None, 10, None) is True and t.game_running(None, 11, None) is False
    assert seen[0][-1] == P.ENV_CMD


def test_posix_game_envs_failure_is_coded(monkeypatch):
    t, _ = posix(monkeypatch, rc=255, err=b"boom")
    with pytest.raises(TransportError) as e:
        t.game_envs()
    assert e.value.code == "err.transport.pgrep_failed"


# ---- «Este equipo» ----
@solo_linux
def test_local_game_envs_reads_proc(tmp_path, monkeypatch):
    big = tmp_path / "4"
    for pid, env in {
        "1": b"A=1\0SteamAppId=10\0TOKEN=s\0",
        "2": b"A=1\0",
        "3": b"GAME_NAME=g\0WINEPREFIX=/w\0",
    }.items():
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "environ").write_bytes(env)
    (tmp_path / "5").mkdir()  # sin environ: se ignora
    big.mkdir()
    (big / "environ").write_bytes(
        b"x" * (2 * 1024 * 1024) + b"\0SteamAppId=77\0"
    )  # pasa del tope: solo se lee el principio
    (tmp_path / "self").mkdir()
    monkeypatch.setattr(L, "PROC_DIR", tmp_path)
    got = LocalDeviceTransport().game_envs()
    assert sorted(got, key=str) == [{"GAME_NAME": "g", "WINEPREFIX": "/w"}, {"SteamAppId": "10"}]


@solo_linux
def test_local_game_envs_no_proc_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "PROC_DIR", tmp_path / "nada")
    assert LocalDeviceTransport().game_envs() == []


def test_local_game_envs_windows_is_empty(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert LocalDeviceTransport().game_envs() == []


# ---- fallo del escaneo de entornos ----
class Falla(T):
    def game_envs(self):
        raise TransportError("err.transport.pgrep_failed")

    def process_running(self, name):
        raise TransportError("err.transport.pgrep_failed")


def test_without_process_env_scan_failure_is_not_running_and_does_not_propagate():
    assert Falla().game_running(None, 10, "/x") is False


def test_with_process_failure_still_propagates():
    with pytest.raises(TransportError):
        Falla().game_running("g.exe", 10, "/x")
