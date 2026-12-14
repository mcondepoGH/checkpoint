"""Vigilante de /proc (juegos de Lutris abiertos fuera de Steam). /proc FALSO en tmp_path y reloj inyectado."""

import asyncio
import os

import pytest

import checkpoint_procwatch as pw

PFX = "/home/deck/Games/dqvii"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def put(root, pid, env, raw=None):
    d = root / str(pid)
    d.mkdir(parents=True, exist_ok=True)
    data = raw if raw is not None else b"\0".join(f"{k}={v}".encode() for k, v in env.items()) + b"\0"
    (d / "environ").write_bytes(data)


def lutris_env(prefix=PFX, **extra):
    env = {"PATH": "/usr/bin", "GAME_NAME": "Dragon Quest VII", "WINEPREFIX": prefix, "SteamAppId": "default", "SteamGameId": "default", "UMU_ID": "umu-default"}
    env.update(extra)
    return env


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "proc"
    r.mkdir()
    return r


@pytest.fixture
def clock():
    return Clock()


def watch(root, clock, **kw):
    return pw.ProcWatch(on_event=None, proc_root=root, clock=clock, **kw)


def test_open_on_first_sweep_only_once(root, clock):
    put(root, 100, lutris_env())
    w = watch(root, clock)
    assert w.poll() == [("open", PFX, "Dragon Quest VII")]
    clock.t += 15
    assert w.poll() == []


def test_umu_default_steamappid_counts_as_candidate(root, clock):
    put(root, 100, lutris_env(SteamAppId="default", SteamGameId="default"))
    assert [e[0] for e in watch(root, clock).poll()] == ["open"]


def test_ignores_numeric_steamappid(root, clock):
    put(root, 100, lutris_env(SteamAppId="2389644016"))
    assert watch(root, clock).poll() == []


def test_ignores_steam_overlay_game_id_even_with_default_appid(root, clock):
    put(root, 100, lutris_env(SteamAppId="default", SteamOverlayGameId="10263442897835655168"))
    assert watch(root, clock).poll() == []


@pytest.mark.parametrize("missing", ["GAME_NAME", "WINEPREFIX"])
def test_requires_game_name_and_wineprefix(root, clock, missing):
    env = lutris_env()
    del env[missing]
    put(root, 100, env)
    assert watch(root, clock).poll() == []


@pytest.mark.parametrize("key", ["GAME_NAME", "WINEPREFIX"])
def test_empty_values_ignored(root, clock, key):
    put(root, 100, lutris_env(**{key: ""}))
    assert watch(root, clock).poll() == []


def test_groups_processes_and_normalizes_pfx(root, clock):
    put(root, 100, lutris_env(PFX))
    put(root, 101, lutris_env(PFX + "/pfx/"))
    put(root, 102, lutris_env(PFX + "/"))
    assert watch(root, clock).poll() == [("open", PFX, "Dragon Quest VII")]


def test_close_only_after_grace(root, clock):
    put(root, 100, lutris_env())
    w = watch(root, clock)
    w.poll()
    os.remove(root / "100" / "environ")
    (root / "100").rmdir()
    clock.t += 5
    assert w.poll() == []  # 5 s sin el proceso: aun no
    clock.t += 6
    assert w.poll() == [("close", PFX, "Dragon Quest VII")]
    clock.t += 15
    assert w.poll() == []


def test_returning_process_cancels_close(root, clock):
    put(root, 100, lutris_env())
    w = watch(root, clock)
    w.poll()
    (root / "100" / "environ").unlink()
    (root / "100").rmdir()
    clock.t += 5
    w.poll()
    put(root, 200, lutris_env())  # el juego lanza otro proceso del mismo prefijo
    clock.t += 5
    assert w.poll() == []
    clock.t += 30
    assert w.poll() == []


def test_reopen_after_close(root, clock):
    put(root, 100, lutris_env())
    w = watch(root, clock)
    w.poll()
    (root / "100" / "environ").unlink()
    (root / "100").rmdir()
    clock.t += 20
    assert [e[0] for e in w.poll()] == ["close"]
    put(root, 300, lutris_env())
    clock.t += 1
    assert [e[0] for e in w.poll()] == ["open"]


def test_two_games_independent(root, clock):
    put(root, 100, lutris_env(PFX))
    put(root, 101, lutris_env("/home/deck/Games/otro", GAME_NAME="Otro"))
    ev = watch(root, clock).poll()
    assert sorted(ev) == sorted([("open", PFX, "Dragon Quest VII"), ("open", "/home/deck/Games/otro", "Otro")])


def test_tolerates_garbage(root, clock):
    (root / "self").mkdir()
    (root / "net").mkdir()
    (root / "300").mkdir()  # sin environ
    put(root, 301, None, raw=b"\xff\xfe\0GAME_NAME=Ju\xe9go\0WINEPREFIX=/p/x\0")  # no UTF-8
    put(root, 302, None, raw=b"")
    (root / "notpid").write_text("x")
    ev = watch(root, clock).poll()
    assert ev == [("open", "/p/x", "Ju�go")]


def test_permission_error_on_one_pid_does_not_break(root, clock, monkeypatch):
    put(root, 100, lutris_env())
    put(root, 101, lutris_env("/p/y", GAME_NAME="Y"))
    real = pw._read_environ

    def fake(path):
        if "/100/" in str(path):
            raise PermissionError
        return real(path)

    monkeypatch.setattr(pw, "_read_environ", fake)
    assert watch(root, clock).poll() == [("open", "/p/y", "Y")]


def test_missing_proc_root(tmp_path, clock):
    assert watch(tmp_path / "nada", clock).poll() == []


def test_realpath_used_when_prefix_exists(root, clock, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    put(root, 100, lutris_env(str(link)))
    assert watch(root, clock).poll() == [("open", str(real), "Dragon Quest VII")]


def test_log_has_no_environ(root, clock):
    lines = []
    put(root, 100, lutris_env(SECRET_TOKEN="hunter2"))
    w = pw.ProcWatch(on_event=None, proc_root=root, clock=clock, log=lines.append)
    w.poll()
    assert "hunter2" not in "\n".join(lines)


def test_sweep_dispatches_events_and_survives_callback_error(root, clock):
    got = []

    async def cb(kind, prefix, name):
        got.append((kind, prefix, name))
        raise RuntimeError("boom")

    put(root, 100, lutris_env())
    w = pw.ProcWatch(on_event=cb, proc_root=root, clock=clock)
    asyncio.run(w.sweep())
    assert got == [("open", PFX, "Dragon Quest VII")]


def test_run_and_close(root, clock):
    got = []

    async def cb(kind, prefix, name):
        got.append(kind)

    put(root, 100, lutris_env())

    async def go():
        w = pw.ProcWatch(on_event=cb, proc_root=root, clock=clock, interval=0.01)
        w.start()
        for _ in range(100):
            if got:
                break
            await asyncio.sleep(0.01)
        await w.close()
        return w

    w = asyncio.run(go())
    assert got == ["open"] and w._task.done()


def test_stop_is_sync_and_start_after_stop_creates_new_task(root, clock):
    async def go():
        w = pw.ProcWatch(on_event=None, proc_root=root, clock=clock, interval=0.01)
        assert not w.running
        w.start()
        first = w._task
        assert w.running
        w.stop()
        assert not w.running and w._task is None
        w.start()  # sin ceder al bucle entre stop y start: la tarea nueva sobrevive
        await asyncio.sleep(0.03)
        alive = w.running and w._task is not first
        await w.close()
        return first.cancelled() or first.done(), alive, w.running

    assert asyncio.run(go()) == (True, True, False)


def test_stop_without_start_is_harmless(root, clock):
    w = pw.ProcWatch(on_event=None, proc_root=root, clock=clock)
    w.stop()
    assert not w.running
