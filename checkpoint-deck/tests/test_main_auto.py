"""Avisos de abrir y cerrar en `Plugin` (main.py, con `decky` falso y un hub falso por HTTP)."""

import asyncio
import json
import logging
import stat
import threading
from pathlib import Path

from test_main_library import KEY, make_plugin

SAVE = "/home/deck/saves/uno"


def hub_handler(state):
    def handler(r):
        path = r.path.split("?")[0]
        if path == "/api/games":
            return (
                200,
                [
                    {
                        "id": "g1",
                        "name": "Uno",
                        "enabled": True,
                        "steam_appid": 10,
                        "status": None,
                        "path": state["path"],
                    }
                ],
                {},
            )
        if path.endswith("/fingerprint"):
            return 200, {"action": state.get("action", "none")}, {}
        if path.endswith("/closed"):
            return 200, {"game": "g1", "device": "d", "recorded": True, "outcome": "ok"}, {}
        return 404, {"detail": {"code": "nope", "params": {}}}, {}

    return handler


async def drain(p, want, n=300):
    got = []
    for _ in range(n):
        got += await p.take_notices()
        if len(got) >= want:
            return got
        await asyncio.sleep(0.02)
    return got


def test_unlinked_plugin_ignores_events(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)

    async def go():
        await p._main()
        r = await p.game_event(10, True)
        await asyncio.sleep(0.1)
        n = await p.take_notices()
        await p._unload()
        return r, n

    r, n = asyncio.run(go())
    assert r == {"ok": True} and n == []


def test_open_and_close_flow_tells_the_hub(fake_decky, scripthub, tmp_path, monkeypatch, caplog):
    save = tmp_path / "deckhome" / "saves" / "uno"
    state = {"path": str(save)}
    hub = scripthub(hub_handler(state))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    (save / "a.sav").write_bytes(b"1")

    async def go():
        await p._main()
        await p.game_event(10, True)
        await p.game_event(10, False)
        for _ in range(300):
            if any(r.path.endswith("/closed") for r in hub.requests):
                break
            await asyncio.sleep(0.02)
        await p._unload()

    with caplog.at_level(logging.DEBUG):
        asyncio.run(go())
    paths = [(r.method, r.path.split("?")[0]) for r in hub.requests]
    assert ("POST", "/api/hook/g1/fingerprint") in paths
    assert paths[-1] == ("POST", "/api/hook/g1/closed")
    assert KEY not in caplog.text
    f = Path(fake_decky.DECKY_PLUGIN_SETTINGS_DIR) / "auto.json"
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    assert json.loads(f.read_text())["games"] == {"10": {"id": "g1", "name": "Uno"}}


def test_conflict_on_open_gives_a_notice(fake_decky, scripthub, tmp_path, monkeypatch):
    save = tmp_path / "deckhome" / "saves" / "uno"
    hub = scripthub(hub_handler({"path": str(save), "action": "conflict"}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    (save / "a.sav").write_bytes(b"1")

    async def go():
        await p._main()
        await p.game_event(10, True)
        got = await drain(p, 1)
        await p._unload()
        return got

    got = asyncio.run(go())
    assert [(x["code"], x["game"], x["level"]) for x in got] == [("conflict", "Uno", "warning")]


def test_manual_sync_is_refused_while_the_game_runs(fake_decky, scripthub, tmp_path, monkeypatch):
    save = tmp_path / "deckhome" / "saves" / "uno"
    hub = scripthub(hub_handler({"path": str(save), "action": "none"}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    (save / "a.sav").write_bytes(b"1")

    async def settle():
        for _ in range(300):
            s = await p.get_sync_state()
            if not s["running"]:
                return s
            await asyncio.sleep(0.02)

    async def seen(suffix):
        for _ in range(500):
            if any(r.path.split("?")[0].endswith(suffix) for r in hub.requests):
                return
            await asyncio.sleep(0.02)
        raise AssertionError(f"el hub no recibió {suffix}")

    async def go():
        await p._main()
        await p.game_event(10, True)  # solo anota «abierto»; el evento se procesa aparte
        await seen("/opened")  # la sync del evento tiene el lock del juego hasta avisar al hub; antes sería «busy»
        await p.sync_game("g1")
        s1 = await settle()
        await p.game_event(10, False)
        await seen("/closed")  # idem con la sync del cierre
        await p.sync_game("g1")
        s2 = await settle()
        await p._unload()
        return s1, s2

    s1, s2 = asyncio.run(go())
    g1 = [g for g in s1["games"] if g["id"] == "g1"][0]
    assert g1["state"] == "error" and g1["code"] == "game_running"
    g2 = [g for g in s2["games"] if g["id"] == "g1"][0]
    assert g2["state"] == "up_to_date"


def test_unload_stops_the_event_worker(fake_decky, scripthub, tmp_path, monkeypatch):
    hub = scripthub(hub_handler({"path": "/x"}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)

    async def go():
        await p._main()
        await p.game_event(10, True)
        await p._unload()
        return p.auto_runner._task.done()

    assert asyncio.run(go()) is True


def test_main_retries_the_queue_saved_before_a_reboot(fake_decky, scripthub, tmp_path, monkeypatch):
    save = tmp_path / "deckhome" / "saves" / "uno"
    hub = scripthub(hub_handler({"path": str(save), "action": "none"}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    (save / "a.sav").write_bytes(b"1")
    from checkpoint_hub import save_settings

    save_settings(
        fake_decky.DECKY_PLUGIN_SETTINGS_DIR,
        {"games": {"10": {"id": "g1", "name": "Uno"}}, "pending": [{"id": "g1", "name": "Uno"}]},
        "auto.json",
    )
    import checkpoint_auto

    monkeypatch.setattr(checkpoint_auto, "RETRY_S", 0.05)

    async def go():
        await p._main()  # sin ningún evento de juego: el arranque basta para reintentar la cola
        for _ in range(300):
            if any(r.path.endswith("/closed") for r in hub.requests):
                break
            await asyncio.sleep(0.02)
        await p._unload()

    asyncio.run(go())
    assert any(r.path.endswith("/closed") for r in hub.requests)
    assert json.loads((Path(fake_decky.DECKY_PLUGIN_SETTINGS_DIR) / "auto.json").read_text())["pending"] == []


# ---- 0.2.3: avisos a través de main.py, aviso de prueba, actividad
def sync_returns(monkeypatch, result):
    import checkpoint_sync

    monkeypatch.setattr(checkpoint_sync.SyncEngine, "sync_game", lambda self, gid, games=None, *a, **k: result)


def test_uploaded_via_main_delivers_the_notice(fake_decky, scripthub, tmp_path, monkeypatch):
    save = tmp_path / "deckhome" / "saves" / "uno"
    hub = scripthub(hub_handler({"path": str(save)}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    sync_returns(monkeypatch, {"state": "uploaded", "files": 3})

    async def go():
        await p._main()
        await p.game_event(10, True)
        got = await drain(p, 1)
        again = await p.take_notices()
        await p._unload()
        return got, again

    got, again = asyncio.run(go())
    assert [(x["code"], x["game"], x["level"], x["params"]) for x in got] == [("uploaded", "Uno", "info", {"files": 3})]
    assert again == []


def test_downloaded_via_main_delivers_the_notice(fake_decky, scripthub, tmp_path, monkeypatch):
    save = tmp_path / "deckhome" / "saves" / "uno"
    hub = scripthub(hub_handler({"path": str(save)}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    sync_returns(monkeypatch, {"state": "downloaded", "files": 2})

    async def go():
        await p._main()
        await p.game_event(10, True)
        got = await drain(p, 1)
        await p._unload()
        return got

    got = asyncio.run(go())
    assert [(x["code"], x["params"]) for x in got] == [("downloaded", {"files": 2})]


def test_test_notice_no_longer_exists(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch)
    assert not hasattr(p, "test_notice")


def test_take_notices_logs_each_delivered_code_without_secrets(fake_decky, tmp_path, monkeypatch, caplog):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch)

    async def go():
        await p._main()
        p.notices.add("uploaded", "Uno", "info")
        await p.take_notices()
        await p.take_notices()  # vacío: no se registra nada
        await p._unload()

    with caplog.at_level(logging.DEBUG):
        asyncio.run(go())
    assert caplog.text.count("auto: aviso entregado uploaded") == 1
    assert KEY not in caplog.text


def test_get_activity_no_longer_exists(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch)
    assert not hasattr(p, "get_activity")


def test_events_walk_open_close_and_ignore_leaving_log_lines(fake_decky, scripthub, tmp_path, monkeypatch, caplog):
    save = tmp_path / "deckhome" / "saves" / "uno"
    hub = scripthub(hub_handler({"path": str(save)}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    (save / "a.sav").write_bytes(b"1")

    async def wait_for(text):
        for _ in range(300):
            if text in caplog.text:
                return
            await asyncio.sleep(0.02)

    async def go():
        await p._main()
        await p.game_event(10, True)
        await wait_for("auto: abierto appid 10")
        await p.game_event(999, True)
        await wait_for("auto: abrir appid 999: sin juego en el hub")
        await p.game_event(10, False)
        await wait_for("auto: cierre de g1")
        await p._unload()

    with caplog.at_level(logging.DEBUG):
        asyncio.run(go())
    for line in ("auto: abierto appid 10 (g1)", "auto: abrir appid 999: sin juego en el hub", "auto: cierre de g1"):
        assert line in caplog.text, line
    assert KEY not in caplog.text and str(save) not in caplog.text


def test_outdated_plugin_event_is_logged_and_not_queued(fake_decky, tmp_path, monkeypatch, caplog):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch)

    async def go():
        await p._main()
        p._compat = "plugin_outdated"
        await p.game_event(10, True)
        await p._unload()

    with caplog.at_level(logging.DEBUG):
        asyncio.run(go())
    assert "auto: evento appid 10 descartado: plugin_outdated" in caplog.text


def test_unlinked_event_logs_no_vinculado(fake_decky, tmp_path, monkeypatch, caplog):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)

    async def go():
        await p._main()
        await p.game_event(10, True)
        for _ in range(100):
            if "dispositivo sin vincular" in caplog.text:
                break
            await asyncio.sleep(0.02)
        await p._unload()

    with caplog.at_level(logging.DEBUG):
        asyncio.run(go())
    assert "auto: abrir appid 10: dispositivo sin vincular; no se hace nada" in caplog.text


def _run_event(fake_decky, scripthub, tmp_path, monkeypatch, result, running, appid=10, handler=None):
    save = tmp_path / "deckhome" / "saves" / "uno"
    hub = scripthub((handler or hub_handler)({"path": str(save)}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    sync_returns(monkeypatch, result)

    done = threading.Event()  # el evento ya se procesó entero (avisos incluidos): se espera a esto, no a un tiempo fijo
    from checkpoint_auto import AutoSync

    for name in ("opened", "closed"):
        orig = getattr(AutoSync, name)

        def wrapped(self, appid, _orig=orig):
            try:
                return _orig(self, appid)
            finally:
                done.set()

        monkeypatch.setattr(AutoSync, name, wrapped)

    async def go():
        await p._main()
        await p.game_event(appid, running)
        assert await asyncio.to_thread(done.wait, 10)
        got = await p.take_notices()
        await p._unload()
        return got

    return asyncio.run(go())


def test_every_state_gives_one_notice_on_open_and_close_via_main(fake_decky, scripthub, tmp_path, monkeypatch):
    cases = [
        ("uploaded", {"state": "uploaded", "files": 2}),
        ("downloaded", {"state": "downloaded", "files": 2}),
        ("up_to_date", {"state": "up_to_date"}),
        ("no_path", {"state": "no_path"}),
        ("missing_dir", {"state": "missing_dir"}),
    ]
    for running in (True, False):
        for code, res in cases:
            sub = tmp_path / f"{code}-{running}"
            sub.mkdir()
            got = _run_event(fake_decky, scripthub, sub, monkeypatch, res, running)
            assert [(x["code"], x["game"]) for x in got] == [(code, "Uno")], (code, running)
            assert got[0]["level"] == "info"


def test_disabled_state_and_unmapped_app_give_no_notice_via_main(fake_decky, scripthub, tmp_path, monkeypatch):
    for i, (res, appid) in enumerate([({"state": "disabled"}, 10), ({"state": "up_to_date"}, 777)]):
        for running in (True, False):
            sub = tmp_path / f"{i}-{running}"
            sub.mkdir()
            assert _run_event(fake_decky, scripthub, sub, monkeypatch, res, running, appid=appid) == []


# ---- juegos de Lutris abiertos fuera de Steam (vigilante de /proc)
SHORTCUT_APPID = 3_000_000_001
PROC_PREFIX_NAME = "dqvii"


def lutris_world(tmp_path, with_shortcut=True):
    """Home falso con atajo de Lutris `lutris:rungameid/1`, pga.db y .yml sintéticos, y un /proc falso con el juego."""
    import sqlite3
    import struct

    home = tmp_path / "deckhome"
    if with_shortcut:
        cfg = home / ".local/share/Steam/userdata/111/config"
        cfg.mkdir(parents=True)
        e = b"\x02appid\x00" + struct.pack("<I", SHORTCUT_APPID) + b"\x01AppName\x00Uno\x00"
        e += b"\x01Exe\x00" + b'"/usr/bin/flatpak"\x00' + b"\x01LaunchOptions\x00" + b"run net.lutris.Lutris lutris:rungameid/1\x00"
        (cfg / "shortcuts.vdf").write_bytes(b"\x00shortcuts\x00" + b"\x000\x00" + e + b"\x08" + b"\x08\x08")
    pfx = home / "Games" / PROC_PREFIX_NAME
    pfx.mkdir(parents=True)
    data = home / ".var/app/net.lutris.Lutris/data/lutris"
    (data / "games").mkdir(parents=True)
    con = sqlite3.connect(data / "pga.db")
    con.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, directory TEXT, configpath TEXT)")
    con.execute("INSERT INTO games VALUES (1, 'Uno', ?, 'uno-1')", (str(pfx),))
    con.commit()
    con.close()
    (data / "games" / "uno-1.yml").write_text(f"game:\n  prefix: {pfx}\n")
    proc = tmp_path / "proc"
    (proc / "500").mkdir(parents=True)
    env = {"GAME_NAME": "Uno", "WINEPREFIX": str(pfx) + "/pfx/", "SteamAppId": "default", "UMU_ID": "umu-default"}
    (proc / "500" / "environ").write_bytes(b"\0".join(f"{k}={v}".encode() for k, v in env.items()) + b"\0")
    return proc


def make_watch(p, proc):
    import checkpoint_procwatch as pwm

    t = [1000.0]
    return pwm.ProcWatch(on_event=p._procwatch_event, proc_root=proc, clock=lambda: t[0]), t


def test_procwatch_chain_open_and_close_reach_the_hub(fake_decky, scripthub, tmp_path, monkeypatch):
    save = tmp_path / "deckhome" / "saves" / "uno"
    state = {"path": str(save)}
    base = hub_handler(state)

    def handler(r):
        if r.path.split("?")[0] == "/api/games":
            return 200, [{"id": "g1", "name": "Uno", "enabled": True, "steam_appid": SHORTCUT_APPID, "status": None, "path": state["path"]}], {}
        return base(r)

    hub = scripthub(handler)
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    save.mkdir(parents=True)
    (save / "a.sav").write_bytes(b"1")
    proc = lutris_world(tmp_path)

    async def seen(suffix):
        for _ in range(500):
            if any(r.path.split("?")[0].endswith(suffix) for r in hub.requests):
                return True
            await asyncio.sleep(0.02)
        return False

    async def go():
        await p._main()
        await p.procwatch.close()
        w, t = make_watch(p, proc)
        await w.sweep()
        opened = await seen("/fingerprint")
        running = p.auto.is_running(SHORTCUT_APPID)
        await w.sweep()  # sin cambios: no repite
        (proc / "500" / "environ").unlink()
        (proc / "500").rmdir()
        t[0] += 20
        await w.sweep()
        closed = await seen("/closed")
        await p._unload()
        return opened, running, closed

    opened, running, closed = asyncio.run(go())
    assert opened and running and closed
    paths = [r.path.split("?")[0] for r in hub.requests]
    assert paths.count("/api/hook/g1/opened") == 1 and paths.count("/api/hook/g1/closed") == 1


def test_procwatch_without_shortcut_does_nothing(fake_decky, scripthub, tmp_path, monkeypatch):
    hub = scripthub(hub_handler({"path": "/x"}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    proc = lutris_world(tmp_path, with_shortcut=False)

    async def go():
        await p._main()
        await p.procwatch.close()
        w, _ = make_watch(p, proc)
        await w.sweep()
        await asyncio.sleep(0.2)
        await p._unload()

    asyncio.run(go())
    assert hub.requests == []


def test_procwatch_event_dropped_when_plugin_outdated(fake_decky, scripthub, tmp_path, monkeypatch):
    hub = scripthub(hub_handler({"path": "/x"}))
    p = make_plugin(fake_decky, hub.url, tmp_path, monkeypatch)
    proc = lutris_world(tmp_path)

    async def go():
        await p._main()
        await p.procwatch.close()
        p._compat = "plugin_outdated"
        w, _ = make_watch(p, proc)
        await w.sweep()
        await asyncio.sleep(0.2)
        await p._unload()

    asyncio.run(go())
    assert hub.requests == []


def test_unload_stops_procwatch(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)
    lutris_world(tmp_path)  # procwatch solo arranca con un atajo de Lutris

    async def go():
        await p._main()
        task = p.procwatch._task
        await p._unload()
        return task

    assert asyncio.run(go()).done()


# ---- procwatch solo en marcha si hay atajos de Lutris en Steam
def procwatch_running(p):
    t = p.procwatch._task
    return t is not None and not t.done()


async def wait_procwatch(p, running):
    for _ in range(200):
        if procwatch_running(p) == running:
            return True
        await asyncio.sleep(0.01)
    return False


def test_procwatch_not_started_without_lutris_shortcut(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)
    lutris_world(tmp_path, with_shortcut=False)

    async def go():
        await p._main()
        r = procwatch_running(p)
        await p._unload()  # no falla aunque nunca arrancara
        return r

    assert asyncio.run(go()) is False


def test_procwatch_started_with_lutris_shortcut(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)
    lutris_world(tmp_path)

    async def go():
        await p._main()
        r = procwatch_running(p)
        await p._unload()
        return r, procwatch_running(p)

    assert asyncio.run(go()) == (True, False)


def test_procwatch_follows_rescans(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)
    lutris_world(tmp_path)
    vdf = tmp_path / "deckhome/.local/share/Steam/userdata/111/config/shortcuts.vdf"
    saved = vdf.read_bytes()

    async def go():
        await p._main()
        first = procwatch_running(p)
        vdf.unlink()
        await asyncio.to_thread(p._scan)
        stopped = await wait_procwatch(p, False)
        vdf.write_bytes(saved)
        await asyncio.to_thread(p._scan)
        restarted = await wait_procwatch(p, True)
        await p._unload()
        return first, stopped, restarted

    assert asyncio.run(go()) == (True, True, True)


def test_procwatch_scan_failure_does_not_break_load(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)
    lutris_world(tmp_path)
    import checkpoint_steam

    def boom(*a, **k):
        raise OSError("disco roto")

    monkeypatch.setattr(checkpoint_steam, "scan_games", boom)

    async def go():
        await p._main()
        r = procwatch_running(p)
        await p._unload()
        return r

    assert asyncio.run(go()) is False


def test_procwatch_remove_then_add_shortcut_in_same_tick_keeps_it_running(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)
    lutris_world(tmp_path)

    async def go():
        await p._main()
        first = procwatch_running(p)
        p._has_lutris = False
        p._sync_procwatch()  # quitar el atajo...
        p._has_lutris = True
        p._sync_procwatch()  # ...y volver a ponerlo antes de que el bucle ceda
        await asyncio.sleep(0.05)
        r = procwatch_running(p)
        await p._unload()
        return first, r

    assert asyncio.run(go()) == (True, True)


def test_scan_without_loop_does_not_fail(fake_decky, tmp_path, monkeypatch):
    p = make_plugin(fake_decky, "http://127.0.0.1:9", tmp_path, monkeypatch, with_key=False)
    lutris_world(tmp_path)
    p.pairing = type("P", (), {"key": lambda self: None})()
    assert p._loop is None and p._closing is False
    p._scan()  # sin bucle: no programa nada
