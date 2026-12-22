"""Vigilante de procesos: detección con psutil (falso) y ciclo abrir / cerrar / reintentar contra un hub falso.

El motor es el real (`SyncEngine`) contra `FakeHub`; solo el detector de procesos y el reloj son falsos.
"""

import json
import os
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest
from conftest import KEY

from checkpoint_client import locks, texts, watcher
from checkpoint_client.hub import HubNetworkError
from checkpoint_client.hubclient import HubApiError
from checkpoint_client.sync import SyncEngine

GAME = "g1"
PROC = "mijuego.exe"


class FakeProc:
    """Un proceso: `as_dict` cuenta las lecturas; `alive` es lo que responde `is_running()`."""

    def __init__(self, ps, pid, data):
        self.ps, self.pid, self.data, self.alive, self.reads = ps, pid, data, True, 0

    def as_dict(self, attrs):
        self.ps.asked.append(list(attrs))
        self.reads += 1
        return {k: self.data.get(k) for k in attrs}

    def is_running(self):
        return self.alive


class FakePsutil:
    """Lo mínimo de `psutil` que usa el vigilante: `process_iter()` con objetos `pid`, `as_dict` e `is_running`.
    Como psutil, devuelve el mismo objeto mientras el proceso sigue en la lista."""

    def __init__(self):
        self.procs = []
        self.asked = []
        self._pid = 0
        self.iters = 0  # fotos tomadas

    def add(self, name, exe=None, cmdline=None, environ=None):
        self._pid += 1
        data = {"name": name, "exe": exe, "cmdline": cmdline, "environ": environ}
        p = FakeProc(self, self._pid, data)
        self.procs.append(p)
        return p

    def clear(self):
        self.procs.clear()

    def process_iter(self, attrs=None):
        self.iters += 1
        return list(self.procs)


class Flaky:
    """Motor real con el hub «caído» a voluntad: red rota en cada llamada."""

    def __init__(self, engine):
        self.engine, self.down = engine, False

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def list_games(self):
        if self.down:
            raise HubNetworkError("caído")
        return self.engine.list_games()

    def sync_game(self, game, games=None, progress=None):
        if self.down:
            return {"state": "error", "code": "connection", "game": game}
        return self.engine.sync_game(game, games, progress)

    def notify_opened(self, game, result=None):
        if self.down:
            raise HubNetworkError("caído")
        return self.engine.notify_opened(game, result)

    def notify_closed(self, game, result=None):
        if self.down:
            raise HubNetworkError("caído")
        return self.engine.notify_closed(game, result)


class Env:
    def __init__(self, fakehub, home, cfg):
        self.hub, self.home, self.cfg = fakehub, home, cfg
        self.save = home / "Games" / "g1"
        self.ps = FakePsutil()
        self.out, self.err, self.slept, self.reports = [], [], [], []
        self.now = 1000.0
        fakehub.games = [
            {
                "id": GAME,
                "name": "Mi Juego",
                "enabled": True,
                "steam_appid": None,
                "status": None,
                "path": str(self.save),
                "process": PROC,
            }  # fmt: skip
        ]
        self.engine = Flaky(SyncEngine(fakehub.url, KEY, home=home, protected=[Path(cfg)], sleep=lambda _s: None))
        self.on_sleep = None

    def sleep(self, s):
        self.slept.append(s)
        if self.on_sleep:
            self.on_sleep()

    def make(self, **kw):
        return watcher.Watcher(
            self.engine,
            watcher.ProcessDetector(self.ps),
            self.cfg,
            report=lambda res, g: self.reports.append((g["id"], res.get("state"))),
            out=self.out.append,
            err=self.err.append,
            sleep=self.sleep,
            clock=lambda: self.now,
            **kw,
        )

    def put(self, rel, data):
        p = self.save / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def pending(self):
        p = Path(self.cfg) / "watch.json"
        return json.loads(p.read_text(encoding="utf-8"))["pending"] if p.exists() else []


@pytest.fixture
def env(fakehub, home, tmp_path):
    return Env(fakehub, home, str(tmp_path / "cfg"))


# ---------------------------------------------------------------- detección
def info(name="x", exe=None, cmdline=None):
    return {"name": name, "exe": exe, "cmdline": cmdline}


def test_match_ignores_case():
    assert watcher.matches("MiJuego.EXE", [info("mijuego.exe")])
    assert watcher.matches("mijuego.exe", [info("MIJUEGO.EXE")])


def test_match_no_match_for_other_processes_or_prefixes():
    assert not watcher.matches("mijuego.exe", [info("otro"), info("mijuego"), info("mijuego.exe.bak")])
    assert not watcher.matches("mijuego.exe", [info(None), {}])


def test_match_truncated_name_of_15_characters():
    """psutil en Linux trunca `name()` a 15 caracteres: el nombre largo del hub debe seguir encontrándolo."""
    target = "MyVeryLongGameName.exe"
    truncated = target[:15].lower()
    assert len(truncated) == 15
    assert watcher.matches(target, [info(truncated)])
    assert not watcher.matches(target, [info("MyVeryLongGameX")])  # 15 caracteres pero otro proceso
    assert not watcher.matches("short", [info("shor")])  # un nombre corto no se acepta como prefijo


def test_match_falls_back_to_exe_and_cmdline_basename():
    target = "MyVeryLongGameName.exe"
    assert watcher.matches(target, [info("MyVeryLongGameN", exe="/opt/g/MyVeryLongGameName.exe")])
    assert watcher.matches(target, [info("wine64-preloader", cmdline=["/opt/g/MyVeryLongGameName.exe", "-x"])])
    assert watcher.matches(target, [info("wine", cmdline=["Z:\\games\\MyVeryLongGameName.exe"])])
    assert not watcher.matches(target, [info("vim", cmdline=["vim", "MyVeryLongGameName.exe"])])


def test_detector_is_running_by_game_id(env):
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    assert d.is_running(GAME) is False and d.is_running("desconocido") is False
    env.ps.add(PROC.upper())
    assert d.is_running(GAME) is True


# ---------------------------------------------------------------- relecturas
class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def detector(env):
    clock = Clock()
    d = watcher.ProcessDetector(env.ps, clock=clock)
    d.set_games(env.hub.games)
    return d, clock


def test_known_process_that_is_no_game_is_not_read_again_after_a_while(env):
    d, clock = detector(env)
    old = env.ps.add("otro")
    d.snapshot()
    clock.now += watcher.FRESH_S + 1
    d.snapshot()  # el primer repaso completo ya pasó: toca el siguiente a los FULL_SCAN_S
    reads = old.reads
    new = env.ps.add("nuevo")
    assert [p["name"] for p in d.snapshot()] == ["otro", "nuevo"]
    assert old.reads == reads and new.reads == 1


@pytest.mark.parametrize("age", [2.0, watcher.FRESH_S - 1])
def test_program_change_in_a_young_process_is_seen_in_the_next_snapshot(env, age):
    d, clock = detector(env)
    p = env.ps.add("lanzador")
    assert d.is_running(GAME) is False
    clock.now += age
    p.data["name"] = PROC
    assert d.is_running(GAME) is True


def test_program_change_in_an_old_process_is_seen_in_the_full_scan(env):
    d, clock = detector(env)
    p = env.ps.add("lanzador")
    d.snapshot()
    clock.now += watcher.FRESH_S + 1
    d.snapshot()
    p.data["name"] = PROC
    clock.now += 2
    assert d.is_running(GAME) is False  # aún no toca releerlo
    clock.now = 1000.0 + watcher.FULL_SCAN_S
    assert d.is_running(GAME) is True


@pytest.mark.parametrize("age", [2.0, watcher.FRESH_S + 1])
@pytest.mark.parametrize("how", ["closed", "reused"])
def test_open_game_that_closes_is_gone_in_the_next_snapshot(env, age, how):
    d, clock = detector(env)
    p = env.ps.add(PROC)
    assert d.is_running(GAME) is True
    clock.now += age
    assert d.is_running(GAME) is True
    if how == "closed":
        env.ps.procs.remove(p)
    else:  # el PID es de otro programa: psutil aún da el objeto viejo, pero `is_running()` es False
        p.alive, p.data["name"] = False, "otro"
    clock.now += 2
    assert d.snapshot() == []


def test_dead_entry_is_dropped_in_the_full_scan(env):
    d, clock = detector(env)
    p = env.ps.add("otro")
    d.snapshot()
    p.alive = False
    clock.now += watcher.FULL_SCAN_S
    assert d.snapshot() == []


def test_reused_pid_seen_as_a_new_object_is_read(env):
    d, clock = detector(env)
    old = env.ps.add("otro")
    d.snapshot()
    clock.now += watcher.FRESH_S + 1
    d.snapshot()
    env.ps.procs[0] = FakeProc(env.ps, old.pid, {"name": PROC})
    assert d.is_running(GAME) is True


def test_process_gone_while_reading_is_skipped(env):
    class Gone(Exception):
        pass

    def gone(attrs):
        raise Gone

    env.ps.NoSuchProcess = Gone
    d, _ = detector(env)
    env.ps.add("fugaz").as_dict = gone
    env.ps.add("otro")
    assert [p["name"] for p in d.snapshot()] == ["otro"]


@pytest.mark.skipif(sys.platform == "win32", reason="la vía por entorno es solo de Linux")
def test_set_games_only_forgets_what_was_read_when_the_rules_change(env):
    d, clock = detector(env)
    p = env.ps.add("otro", environ={"SteamAppId": str(APPID)})
    d.snapshot()
    clock.now += watcher.FRESH_S + 1
    d.snapshot()
    reads = p.reads
    d.set_games([dict(env.hub.games[0], name="Otro nombre", status="x")])
    d.snapshot()
    assert p.reads == reads and "environ" not in env.ps.asked[-1]
    d.set_games([dict(env.hub.games[0], process="distinto.exe")])
    d.snapshot()
    assert p.reads == reads + 1
    steam_game(env)
    d.set_games(env.hub.games)
    assert d.is_running(GAME) is True
    assert p.reads == reads + 2 and "environ" in env.ps.asked[-1]


@pytest.mark.skipif(sys.platform == "win32", reason="la vía por entorno es solo de Linux")
def test_cache_keeps_no_environment_keys_outside_the_rule(env):
    steam_game(env)
    d, _ = detector(env)
    env.ps.add("proton", environ={"SteamAppId": str(APPID), "HOME": "/secreto", "TOKEN": "s3cr3t"})
    d.snapshot()
    kept = [e.info["environ"] for e in d._cache.values()]  # noqa: SLF001
    assert kept == [{"SteamAppId": str(APPID)}]


@pytest.mark.parametrize("by", ["name", "environ"])
def test_watcher_running_for_minutes_uploads_on_close(env, by):
    if by == "environ":
        if sys.platform == "win32":
            pytest.skip("la vía por entorno es solo de Linux")
        steam_game(env, path=str(env.save))
    env.put("a.sav", b"partida")
    det_clock = Clock()
    w = env.make()
    w.detector = watcher.ProcessDetector(env.ps, clock=det_clock)
    w.start()

    def run_for(seconds):
        for _ in range(int(seconds / 2)):
            det_clock.now += 2
            env.now += 2
            w.tick()

    env.ps.add("escritorio")
    run_for(600)
    game = env.ps.add(PROC, environ={"SteamAppId": str(APPID)})
    run_for(600)  # pasa por varias recargas de la lista de juegos (REFRESH_S)
    assert not env.hub.files.get(GAME)
    env.ps.procs.remove(game)
    run_for(2)
    assert env.hub.files[GAME] == {"a.sav": b"partida"}


@pytest.mark.parametrize("by", ["environ", "name"])
def test_one_bad_reading_of_an_old_open_game_is_not_a_close(env, by):
    """`environ` denegado un instante, o un relanzamiento con `exec` (juego, lanzador, juego) con el mismo PID."""
    if by == "environ":
        if sys.platform == "win32":
            pytest.skip("la vía por entorno es solo de Linux")
        steam_game(env, path=str(env.save))
        good = {"name": "proton", "environ": {"SteamAppId": str(APPID)}}
        bad = {"environ": None}
    else:
        good, bad = {"name": PROC}, {"name": "lanzador"}
    env.put("a.sav", b"partida")
    det_clock = Clock()
    w = env.make()
    w.detector = watcher.ProcessDetector(env.ps, clock=det_clock)
    w.start()
    w.tick()
    game = env.ps.add(**good)
    for _ in range(40):  # el proceso ya es viejo
        det_clock.now += 2
        w.tick()

    def settle():  # la confirmación del cierre llega SETTLE_S después, ya con una lectura buena
        det_clock.now += watcher.SETTLE_S
        game.data.update(good)

    env.on_sleep = settle
    game.data.update(bad)
    det_clock.now += 2
    w.tick()
    assert texts.WATCH_CLOSED.format(game="Mi Juego") not in env.out
    assert not env.hub.files.get(GAME) and [e[0] for e in env.hub.events] == ["opened"]
    det_clock.now += 2
    w.tick()
    env.on_sleep = None
    env.ps.procs.remove(game)
    det_clock.now += 2
    w.tick()
    assert env.hub.files[GAME] == {"a.sav": b"partida"}
    assert [e[0] for e in env.hub.events] == ["opened", "closed"]


# ---------------------------------------------------------------- juegos sin process (Linux: por entorno)
linux_only = pytest.mark.skipif(sys.platform == "win32", reason="la vía por entorno es solo de Linux")
APPID = 480


def steam_game(env, **kw):
    env.hub.games[0].update({"process": None, "steam_appid": APPID, "path": None, **kw})


@linux_only
def test_detector_finds_a_steam_game_without_process_by_environment(env):
    steam_game(env)
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    env.ps.add("proton", environ={"SteamAppId": str(APPID), "HOME": "/secreto"})
    assert d.is_running(GAME) is True
    assert "environ" in env.ps.asked[-1]
    assert all("HOME" not in (p.get("environ") or {}) for p in d.snapshot())  # solo las claves de la regla


@linux_only
def test_detector_ignores_other_appid_and_processes_without_environ(env):
    steam_game(env)
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    env.ps.add("otro", environ={"SteamAppId": "999"})
    env.ps.add("denegado", environ=None)  # psutil.AccessDenied llega como None
    assert d.is_running(GAME) is False


@linux_only
def test_detector_finds_a_lutris_game_by_wineprefix(env):
    steam_game(env, steam_appid=None, path=str(env.save / "pfx" / "drive_c" / "saves"))
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    env.ps.add("wine", environ={"GAME_NAME": "x", "WINEPREFIX": str(env.save)})
    assert d.is_running(GAME) is True


def test_detector_with_manual_process_does_not_ask_for_environ(env):
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)  # tiene process
    env.ps.add(PROC, environ={"SteamAppId": "1"})
    assert d.is_running(GAME) is True
    assert all("environ" not in a for a in env.ps.asked)


@linux_only
def test_manual_process_wins_over_the_environment_rule(env):
    env.hub.games[0]["steam_appid"] = APPID
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    env.ps.add("proton", environ={"SteamAppId": str(APPID)})  # no es mijuego.exe
    assert d.is_running(GAME) is False


@linux_only
def test_watcher_opens_and_closes_a_steam_game_without_process(env):
    steam_game(env)
    env.put("a.sav", b"x")
    w = env.make()
    assert w.start() == 1 and env.err == []
    w.tick()  # el primer ciclo cuenta como arranque: se abre después
    env.ps.add("proton", environ={"SteamAppId": str(APPID)})
    w.tick()
    assert env.out[-1] == texts.WATCH_OPENED.format(game="Mi Juego")
    env.ps.clear()
    w.tick()
    assert texts.WATCH_CLOSED.format(game="Mi Juego") in env.out
    assert [e[:2] for e in env.hub.events] == [("opened", GAME), ("closed", GAME)]


def _windows(monkeypatch, appid):
    monkeypatch.setattr(watcher.sys, "platform", "win32")
    state = {"appid": appid, "reads": 0}

    def running():
        state["reads"] += 1
        return state["appid"]

    monkeypatch.setattr(watcher.gameproc, "running_appid", running)
    return state


def test_windows_game_with_appid_and_no_process_is_watched_by_running_appid(env, monkeypatch):
    state = _windows(monkeypatch, None)
    steam_game(env)
    env.put("a.sav", b"x")
    env.ps.add("proton", environ={"SteamAppId": str(APPID)})
    w = env.make()
    assert w.start() == 1 and env.err == []
    w.tick()  # el primer ciclo cuenta como arranque
    state["appid"] = APPID
    w.tick()
    assert env.out[-1] == texts.WATCH_OPENED.format(game="Mi Juego")
    state["appid"] = None
    w.tick()
    assert texts.WATCH_CLOSED.format(game="Mi Juego") in env.out
    assert [e[:2] for e in env.hub.events] == [("opened", GAME), ("closed", GAME)]
    assert env.ps.asked and all("environ" not in a for a in env.ps.asked)  # la foto de la confirmación del cierre


def test_windows_other_appid_or_none_is_closed(env, monkeypatch):
    state = _windows(monkeypatch, 999)
    steam_game(env)
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    assert d.is_running(GAME) is False
    state["appid"] = None
    assert d.is_running(GAME) is False
    state["appid"] = APPID
    assert d.is_running(GAME) is True


def test_windows_reads_the_registry_once_per_check_not_per_process(env, monkeypatch):
    state = _windows(monkeypatch, APPID)
    steam_game(env)
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    for i in range(5):
        env.ps.add(f"p{i}")
    state["reads"] = 0
    assert d.detects(GAME, d.snapshot()) is True
    assert state["reads"] == 1


def test_windows_manual_process_wins_over_running_appid(env, monkeypatch):
    _windows(monkeypatch, APPID)
    env.hub.games[0]["steam_appid"] = APPID  # y tiene process
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    assert d.is_running(GAME) is False  # mijuego.exe no está abierto
    env.ps.add(PROC)
    assert d.is_running(GAME) is True


def test_windows_game_with_only_a_path_is_still_not_watched(env, monkeypatch):
    _windows(monkeypatch, None)
    steam_game(env, steam_appid=None, path=str(env.save))
    w = env.make()
    assert w.start() == 0
    assert env.err == [texts.WATCH_NO_PROCESS.format(game="Mi Juego")]


def test_linux_game_with_appid_is_not_read_from_the_registry(env, monkeypatch):
    state = _windows(monkeypatch, APPID)
    monkeypatch.setattr(watcher.sys, "platform", "linux")
    steam_game(env)
    d = watcher.ProcessDetector(env.ps)
    d.set_games(env.hub.games)
    assert d.is_running(GAME) is False and state["reads"] == 0


@linux_only
def test_game_without_process_appid_or_path_is_still_warned(env):
    steam_game(env, steam_appid=None)
    w = env.make()
    assert w.start() == 0 and env.err == [texts.WATCH_NO_PROCESS.format(game="Mi Juego")]


# ---------------------------------------------------------------- ciclo
def test_never_seen_game_does_nothing(env):
    w = env.make()
    w.start()
    w.tick()
    assert env.hub.events == [] and not env.slept
    assert env.out == [texts.WATCH_START.format(n=1)]


def test_open_then_close_uploads_and_notifies_without_downloading_first(env):
    env.hub.files[GAME] = {"a.sav": b"hub-viejo"}  # el hub ya tiene un guardado: al abrir NO se baja
    env.hub.base[GAME] = None
    w = env.make()
    w.start()
    w.tick()
    env.ps.add(PROC)
    w.tick()
    assert env.out[-1] == texts.WATCH_OPENED.format(game="Mi Juego")
    assert not env.save.exists()  # no se bajó nada
    assert [e[:2] for e in env.hub.events] == [("opened", GAME)]
    env.put("a.sav", b"nuevo")  # se juega
    env.hub.files[GAME] = {}
    env.hub.base[GAME] = None
    env.ps.clear()
    w.tick()
    assert env.slept == [watcher.SETTLE_S]  # espera a que se liberen los ficheros
    assert env.out[-1] == texts.WATCH_CLOSED.format(game="Mi Juego")
    assert env.hub.files[GAME] == {"a.sav": b"nuevo"}
    assert [e[:2] for e in env.hub.events] == [("opened", GAME), ("closed", GAME)]
    assert env.hub.events[1][2] == {"result": {"state": "uploaded"}}
    assert env.reports == [(GAME, "uploaded")]


def test_game_already_open_when_the_watcher_starts_is_not_downloaded(env):
    env.hub.files[GAME] = {"a.sav": b"hub"}
    env.hub.base[GAME] = None
    env.ps.add(PROC)
    w = env.make()
    w.start()
    w.tick()
    assert env.out[-1] == texts.WATCH_ALREADY_OPEN.format(game="Mi Juego")
    assert not env.save.exists() and env.hub.files[GAME] == {"a.sav": b"hub"}
    env.put("b.sav", b"mio")
    env.hub.files[GAME] = {}
    env.ps.clear()
    w.tick()
    assert env.hub.files[GAME] == {"b.sav": b"mio"}  # se sube al cerrarlo
    assert env.hub.events[-1][:2] == ("closed", GAME)


def test_game_without_process_is_warned_and_skipped(env):
    bare = {**env.hub.games[0], "steam_appid": None, "path": None}
    env.hub.games.append({**bare, "id": "g2", "name": "Sin Proceso", "process": None})
    env.hub.games.append({**bare, "id": "g3", "name": "Otro", "process": ""})
    w = env.make()
    w.start()
    assert env.err == [texts.WATCH_NO_PROCESS.format(game="Sin Proceso"), texts.WATCH_NO_PROCESS.format(game="Otro")]
    assert env.out == [texts.WATCH_START.format(n=1)]
    w.tick()  # el aviso no se repite
    assert len(env.err) == 2


def test_hub_that_never_sends_process_is_the_same_as_none(env):
    for g in env.hub.games:
        g.pop("process")
        g["path"] = None
    w = env.make()
    w.start()
    assert env.err == [texts.WATCH_NO_PROCESS.format(game="Mi Juego")]
    assert env.out == [texts.WATCH_START.format(n=0)]


def test_disabled_games_are_not_watched(env):
    env.hub.games[0]["enabled"] = False
    w = env.make()
    w.start()
    assert env.out == [texts.WATCH_START.format(n=0)] and env.err == []


def test_game_reopened_during_the_wait_is_not_uploaded(env):
    env.put("a.sav", b"x")
    w = env.make()
    w.start()
    env.ps.add(PROC)
    w.tick()
    env.ps.clear()
    env.on_sleep = lambda: env.ps.add(PROC)  # el juego vuelve a aparecer mientras se espera
    w.tick()
    assert [e[:2] for e in env.hub.events] == [("opened", GAME)] and not env.hub.files.get(GAME)
    env.on_sleep = None
    env.ps.clear()
    w.tick()
    assert env.hub.files[GAME] == {"a.sav": b"x"}


def test_conflict_is_reported_and_closed_is_still_notified(env):
    env.hub.files[GAME] = {"a.sav": b"hub"}
    env.hub.base[GAME] = "otra-huella"
    env.put("a.sav", b"local")
    w = env.make()
    w.start()
    env.ps.add(PROC)
    w.tick()
    env.ps.clear()
    w.tick()
    assert env.reports == [(GAME, "conflict")]
    assert env.hub.files[GAME] == {"a.sav": b"hub"}  # no se tocó nada
    assert env.hub.events[-1][:2] == ("closed", GAME) and env.pending() == []


# ---------------------------------------------------------------- hub caído y cola persistente
def play(env, w):
    w.start()
    env.ps.add(PROC)
    w.tick()
    env.put("a.sav", b"partida")
    env.ps.clear()


def test_hub_down_on_close_queues_the_close_on_disk_and_retries(env):
    w = env.make()
    play(env, w)
    env.engine.down = True
    w.tick()
    assert env.out[-1] == texts.WATCH_OFFLINE.format(game="Mi Juego")
    assert env.pending() == [{"id": GAME, "name": "Mi Juego"}]
    assert not env.hub.files.get(GAME)
    w.tick()  # antes de tiempo no se reintenta (ni se repite el aviso)
    assert env.out.count(texts.WATCH_OFFLINE.format(game="Mi Juego")) == 1
    env.now += watcher.RETRY_S
    w.tick()  # el hub sigue caído: sigue en la cola
    assert env.pending() == [{"id": GAME, "name": "Mi Juego"}]
    env.engine.down = False
    env.now += watcher.RETRY_S
    w.tick()
    assert env.hub.files[GAME] == {"a.sav": b"partida"}
    assert env.hub.events[-1][:2] == ("closed", GAME)
    assert env.pending() == []


def test_games_load_is_retried_every_tick_while_the_hub_is_down_at_start(env):
    calls = []
    real = env.engine.list_games

    def counting():
        calls.append(1)
        return real()

    env.engine.list_games = counting
    env.engine.down = True
    w = env.make()
    assert w.start() == 0
    calls.clear()
    env.engine.down = False
    w.tick()  # sin avanzar el reloj: no espera a refresh_s
    assert len(w._watched()) == 1 and len(calls) == 1
    w.tick()
    assert len(calls) == 1  # con éxito vuelve al refresco normal


def test_pending_close_survives_a_restart_of_the_watcher(env):
    w = env.make()
    play(env, w)
    env.engine.down = True
    w.tick()
    env.engine.down = False
    w2 = env.make()  # otro proceso: lee la cola del disco y reintenta al arrancar
    w2.start()
    w2.tick()
    assert env.hub.files[GAME] == {"a.sav": b"partida"} and env.pending() == []
    if sys.platform != "win32":  # los modos POSIX no existen en Windows
        assert (Path(env.cfg) / "watch.json").stat().st_mode & 0o777 == 0o600


def test_pending_file_holds_only_id_and_name(env):
    w = env.make()
    play(env, w)
    env.engine.down = True
    w.tick()
    raw = (Path(env.cfg) / "watch.json").read_text(encoding="utf-8")
    assert str(env.home) not in raw and KEY not in raw


def test_sync_ok_but_closed_notice_fails_is_retried(env, monkeypatch):
    w = env.make()
    play(env, w)

    def boom(game, result=None):
        raise HubNetworkError("caído")

    real = env.engine.engine.notify_closed
    monkeypatch.setattr(env.engine.engine, "notify_closed", boom)
    w.tick()
    assert env.hub.files[GAME] == {"a.sav": b"partida"}  # ya subido
    assert env.pending() == [{"id": GAME, "name": "Mi Juego"}]
    monkeypatch.setattr(env.engine.engine, "notify_closed", real)
    env.now += watcher.RETRY_S
    w.tick()
    assert env.hub.events[-1][:2] == ("closed", GAME) and env.pending() == []


def test_hub_rejecting_the_closed_notice_is_not_retried_forever(env, monkeypatch):
    w = env.make()
    play(env, w)

    def reject(game, result=None):
        raise HubApiError(400, "err.hook.result_invalid")

    monkeypatch.setattr(env.engine.engine, "notify_closed", reject)
    w.tick()
    assert env.pending() == []


def test_retry_waits_while_the_game_is_open_again(env):
    w = env.make()
    play(env, w)
    env.engine.down = True
    w.tick()
    env.engine.down = False
    env.ps.add(PROC)  # se vuelve a abrir
    w.tick()
    env.now += watcher.RETRY_S
    w.tick()
    assert env.pending() == [{"id": GAME, "name": "Mi Juego"}] and not env.hub.files.get(GAME)


def test_retry_drops_games_the_hub_no_longer_has(env):
    w = env.make()
    play(env, w)
    env.engine.down = True
    w.tick()
    env.engine.down = False
    env.hub.games.clear()
    env.now += watcher.RETRY_S
    w.tick()
    assert env.pending() == []


def test_unexpected_error_in_one_game_does_not_stop_the_loop(env, monkeypatch):
    w = env.make()
    w.start()
    monkeypatch.setattr(w.detector, "snapshot", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    w.tick()  # no revienta


# ---------------------------------------------------------------- lock
def test_game_owned_by_another_client_process_is_left_alone(env):
    """`run` tiene el lock del juego mientras se juega: el vigilante ni avisa ni sube; lo hace `run`."""
    env.put("a.sav", b"x")
    w = env.make()
    w.start()
    with locks.exclusive(os.path.join(env.cfg, "locks"), locks.game_name(GAME)):
        env.ps.add(PROC)
        w.tick()
        env.ps.clear()
        w.tick()
    assert env.hub.events == [] and not env.hub.files.get(GAME) and env.pending() == []
    assert env.out == [texts.WATCH_START.format(n=1)]


def test_close_while_another_sync_holds_the_lock_is_retried_silently(env):
    env.put("a.sav", b"x")
    w = env.make()
    w.start()
    env.ps.add(PROC)
    w.tick()
    env.ps.clear()
    with locks.exclusive(os.path.join(env.cfg, "locks"), locks.game_name(GAME)):
        w.tick()
        assert env.pending() == [{"id": GAME, "name": "Mi Juego"}] and not env.hub.files.get(GAME)
        assert texts.WATCH_OFFLINE.format(game="Mi Juego") not in env.out
    env.now += watcher.RETRY_S
    w.tick()
    assert env.hub.files[GAME] == {"a.sav": b"x"} and env.pending() == []


def test_run_loop_polls_and_stops_with_ctrl_c(env):
    calls = []

    def sleep(s):
        calls.append(s)
        if len(calls) == 3:
            raise KeyboardInterrupt

    env.sleep = sleep
    w = env.make(poll_s=0.5)
    with pytest.raises(KeyboardInterrupt):
        w.run()
    assert calls == [0.5, 0.5, 0.5]


# ---------------------------------------------------------------- proceso real
def test_real_process_is_detected_while_it_runs(tmp_path):
    """Un `sleep` copiado con otro nombre largo (más de 15 caracteres, como un juego): detección con psutil real."""
    pytest.importorskip("psutil")
    sleep_bin = Path("/bin/sleep")
    if not sleep_bin.exists():
        pytest.skip("no hay /bin/sleep")
    name = "checkpoint-fake-game-xyz.exe"  # 28 caracteres: el comm del kernel se trunca a 15
    fake = tmp_path / name
    try:
        fake.write_bytes(sleep_bin.read_bytes())
        fake.chmod(0o755)
        proc = subprocess.Popen([str(fake), "30"])
    except OSError as e:  # pragma: no cover - depende del entorno
        pytest.skip(f"no se puede ejecutar la copia: {e}")
    try:
        d = watcher.ProcessDetector()
        d.set_games([{"id": GAME, "process": name}])
        for _ in range(50):
            if d.is_running(GAME):
                break
            time.sleep(0.1)
        assert d.is_running(GAME) is True
        proc.kill()
        proc.wait()
        assert d.is_running(GAME) is False
    finally:
        proc.kill()
        proc.wait()


# ---------------------------------------------------------------- aviso de versión nueva
DAY = 24 * 3600


class FakeCheck:
    """`update.check` falso: devuelve `result` (o lanza `exc`) y cuenta las llamadas."""

    def __init__(self, latest="1.5.0", state="available", exc=None):
        self.calls, self.exc = 0, exc
        self.result = {"state": state, "current": "1.0.0", "latest": latest, "wheel_url": None, "reason": None}

    def __call__(self):
        self.calls += 1
        if self.exc:
            raise self.exc
        return self.result


def update_logs(logs):
    return [m for m in logs if texts.UPDATE_NOTICE.format(v="1.5.0", c="1.0.0") in m]


@pytest.fixture
def upd(env):
    logs = []
    chk = FakeCheck()

    def make(**kw):
        w = env.make(log=logs.append, update_check=chk, spawn=lambda f: f(), **kw)
        w.start()
        return w

    return types.SimpleNamespace(env=env, logs=logs, chk=chk, make=make)


def test_update_notice_is_logged_at_start_once_per_version(upd):
    w = upd.make()
    w.tick()
    assert upd.chk.calls == 1
    (line,) = update_logs(upd.logs)
    assert line.startswith("[INFO] ")
    for _ in range(5):
        upd.env.now += 3600
        w.tick()
    assert upd.chk.calls == 1 and len(update_logs(upd.logs)) == 1  # no repite ni consulta antes de 24 h


def test_update_check_repeats_after_24h_and_warns_again_only_for_a_newer_version(upd):
    w = upd.make()
    w.tick()
    upd.env.now += DAY - 1
    w.tick()
    assert upd.chk.calls == 1
    upd.env.now += 1
    w.tick()
    assert upd.chk.calls == 2 and len(update_logs(upd.logs)) == 1  # misma versión: sin aviso nuevo
    upd.chk.result["latest"] = "1.6.0"
    upd.env.now += DAY
    w.tick()
    assert upd.chk.calls == 3
    assert any("1.6.0" in m and m.startswith("[INFO] ") for m in upd.logs)


def test_update_up_to_date_logs_nothing(upd):
    upd.chk.result.update(state="up_to_date", latest=None)
    w = upd.make()
    w.tick()
    assert upd.chk.calls == 1 and upd.logs == []


def test_update_network_error_goes_to_debug_and_does_not_stop_the_loop(upd):
    upd.chk.result.update(state="error", latest=None, reason="network")
    w = upd.make()
    w.tick()
    (line,) = upd.logs
    assert line.startswith("[DEBUG] ") and "network" in line
    assert upd.chk.calls == 1
    upd.env.now += 3600
    w.tick()
    assert upd.chk.calls == 1  # un error también espera 24 h: no martillea la red


def test_update_check_exception_does_not_kill_the_watcher(upd):
    upd.chk.exc = RuntimeError("boom")
    w = upd.make()
    w.tick()  # no lanza
    assert upd.chk.calls == 1 and any(m.startswith("[DEBUG] ") and "RuntimeError" in m for m in upd.logs)
    upd.env.now += 3
    w.tick()  # y el vigilante sigue detectando juegos
    upd.env.ps.add(PROC)
    w.tick()
    assert upd.env.out[-1] == texts.WATCH_OPENED.format(game="Mi Juego")


def test_update_check_never_runs_inline_by_default(env):
    """Sin `spawn` la comprobación va a un hilo daemon: `tick()` no espera a una red lenta."""
    import threading

    gate, seen = threading.Event(), []

    def slow():
        seen.append(threading.current_thread().daemon)
        gate.wait(5)
        return {"state": "up_to_date", "current": "1.0.0", "latest": None, "wheel_url": None, "reason": None}

    w = env.make(update_check=slow)
    w.start()
    t0 = time.monotonic()
    w.tick()
    assert time.monotonic() - t0 < 2
    w.tick()  # con la comprobación aún en vuelo no lanza otra
    gate.set()
    for _ in range(100):
        if seen:
            break
        time.sleep(0.01)
    assert seen == [True]


def test_watcher_without_update_check_never_checks(env):
    w = env.make()
    w.start()
    w.tick()  # nada que comprobar y sin error


# ---------------------------------------------------------------- foto de procesos solo si hace falta
def count_snapshots(env):
    return env.ps.iters


def test_no_snapshot_without_watchable_games_but_update_notice_and_retries_go_on(env):
    env.hub.games.clear()
    logs, chk, retried = [], FakeCheck(), []
    w = env.make(log=logs.append, update_check=chk, spawn=lambda f: f())
    w.start()
    w._retry = lambda: retried.append(1)
    w._pending = [{"id": "x", "name": "x"}]
    for _ in range(3):
        w.tick()
        env.now += watcher.RETRY_S
    assert count_snapshots(env) == 0
    assert chk.calls == 1 and len(update_logs(logs)) == 1
    assert len(retried) >= 2


def test_no_snapshot_with_disabled_or_unwatchable_games(env):
    env.hub.games[0]["enabled"] = False
    env.hub.games.append({**env.hub.games[0], "id": "g2", "enabled": True, "process": None, "path": None})
    w = env.make()
    w.start()
    for _ in range(3):
        w.tick()
    assert count_snapshots(env) == 0


def test_no_snapshot_with_only_steam_appid_games_on_windows(env, monkeypatch):
    state = _windows(monkeypatch, None)
    steam_game(env)
    w = env.make()
    w.start()
    w.tick()
    state["appid"] = APPID
    w.tick()
    assert env.out[-1] == texts.WATCH_OPENED.format(game="Mi Juego")
    assert count_snapshots(env) == 0


def test_one_snapshot_per_tick_with_a_process_game_and_open_close_still_detected(env):
    w = env.make()
    w.start()
    w.tick()
    assert count_snapshots(env) == 1
    env.ps.add(PROC)
    w.tick()
    assert count_snapshots(env) == 2
    assert env.out[-1] == texts.WATCH_OPENED.format(game="Mi Juego")
    env.ps.clear()
    w.tick()
    assert texts.WATCH_CLOSED.format(game="Mi Juego") in env.out


def test_snapshot_resumes_when_a_process_game_arrives_after_the_refresh(env):
    game = env.hub.games.pop()
    w = env.make()
    w.start()
    w.tick()
    assert count_snapshots(env) == 0
    env.hub.games.append(game)
    env.now += watcher.REFRESH_S
    w.tick()
    assert count_snapshots(env) == 1
