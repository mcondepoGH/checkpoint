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


@solo_linux  # prefijo de Wine con rutas POSIX: Lutris solo existe en Linux
def test_without_process_lutris_prefix_matches(tmp_path):
    env = {"GAME_NAME": "g", "WINEPREFIX": str(tmp_path / "pfx")}
    assert T([env]).game_running(None, None, str(tmp_path / "pfx" / "drive_c" / "s")) is True


def test_without_process_foreign_env_does_not_match():
    assert T([{"SteamAppId": "99"}]).game_running(None, 10, "/nada/aqui") is False


def test_without_process_appid_or_path_is_false_and_reads_nothing():
    assert T().game_running(None, None, None) is False


def test_default_game_envs_is_empty_windows_ssh():
    assert WindowsTransport(Device(name="W", host="h", user="u", os="windows")).game_envs() == []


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


# ---- Windows: RunningAppID de Steam (sin process) ----
class Reg(Transport):
    steam_registry = True

    def __init__(self, appid=None, fails=False):
        self.appid, self.fails, self.reads = appid, fails, 0

    def steam_running_appid(self):
        self.reads += 1
        if self.fails:
            raise TransportError("err.transport.ssh_failed")
        return self.appid

    def game_envs(self):
        raise AssertionError("con registro de Steam no se escanean entornos")

    def process_running(self, name):
        return name == "g.exe"


def test_registry_same_appid_is_running():
    assert Reg(10).game_running(None, 10, None) is True


def test_registry_other_or_none_is_not_running():
    assert Reg(11).game_running("", 10, "C:/s") is False
    assert Reg(None).game_running(None, 10, None) is False


def test_registry_without_appid_is_false_without_reading():
    t = Reg(10)
    assert t.game_running(None, None, "C:/s") is False and t.reads == 0


def test_registry_process_wins():
    t = Reg(None)
    assert t.game_running("g.exe", 10, None) is True and t.reads == 0


def test_registry_failure_is_not_running_with_warning(caplog):
    with caplog.at_level("WARNING"):
        assert Reg(fails=True).game_running(None, 10, None) is False
    assert "registro" in caplog.text


def test_default_transport_has_no_registry():
    assert Transport.steam_registry is False
    assert PosixTransport(Device(name="E", host="h", user="u", os="linux")).steam_registry is False


def test_local_windows_reads_running_appid(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("app.shared.sync.transport.local.gameproc.running_appid", lambda: 10)
    t = LocalDeviceTransport()
    assert t.steam_registry is True and t.game_running(None, 10, None) is True
    assert t.game_running(None, 11, None) is False


def test_local_linux_has_no_registry(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert LocalDeviceTransport().steam_registry is False


REG_CMD = 'reg query "HKCU\\Software\\Valve\\Steam" /v RunningAppID'


def win(monkeypatch, rc=0, out=b"", err=b""):
    seen = []

    def run(a, timeout=0, stdin=None):
        seen.append(a)
        return subprocess.CompletedProcess(a, rc, out, err)

    monkeypatch.setattr("app.shared.sync.transport.base._run", run)
    return WindowsTransport(Device(name="W", host="10.0.0.6", user="u", os="windows")), seen


REG_OUT = b"\r\nHKEY_CURRENT_USER\\Software\\Valve\\Steam\r\n    RunningAppID    REG_DWORD    0x%x\r\n\r\n"


def test_windows_ssh_reads_registry_with_fixed_command(monkeypatch):
    t, seen = win(monkeypatch, out=REG_OUT % 10)
    assert t.steam_registry is True
    assert t.game_running(None, 10, "C:/s") is True
    assert seen[0][-1] == REG_CMD and len(seen) == 1


def test_windows_ssh_zero_is_not_running(monkeypatch):
    t, _ = win(monkeypatch, out=REG_OUT % 0)
    assert t.game_running(None, 10, None) is False


def test_windows_ssh_missing_value_is_not_running(monkeypatch):
    t, _ = win(monkeypatch, rc=1, err=b"ERROR: The system was unable to find the specified registry key or value.")
    assert t.steam_running_appid() is None and t.game_running(None, 10, None) is False


def test_windows_ssh_failure_is_coded(monkeypatch):
    t, _ = win(monkeypatch, rc=255, err=b"boom")
    with pytest.raises(TransportError) as e:
        t.steam_running_appid()
    assert e.value.code == "err.transport.ssh_failed"
    assert t.game_running(None, 10, None) is False  # en game_running no aborta
