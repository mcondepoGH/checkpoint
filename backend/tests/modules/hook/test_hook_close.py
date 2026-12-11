"""Cierre automático: `opened` arma el vigilante (proceso real del dispositivo vía transport falso) y el checkpoint
de cierre queda en el historial con trigger `hook_closed`. Servidor con lifespan (`with TestClient`), tiempos mínimos."""

import asyncio
import time

import pytest
import yaml
from fastapi.testclient import TestClient

from app.shared.users import history
from app.shared.sync import locking
from app.core import settings
from app.shared.config.models import atomic_write
from app.shared.api.auth import Auth
from app.main import create_app
from test_hook_opened import Env, PW


class Proc:
    """Estado del «proceso del juego» y del dispositivo remoto, consultados por el transport falso."""

    running = False
    fail = False  # el sondeo del proceso lanza TransportError (SSH caído)
    down = False  # el dispositivo remoto no responde para la sync
    reopen = False  # tras la primera lectura «cerrado» (la del vigilante), el proceso vuelve a verse: la sync aborta
    reads = 0


class Sim:
    """Reloj y `sleep` falsos del vigilante. El reloj solo avanza cuando el test lo pide (`ticking = True`): hasta
    entonces `sleep` solo cede el control, así que «proceso no visto en N s» no depende de cuánto tarde el test (ni
    la máquina cargada) en marcar el proceso como abierto. Con `ticking`, `sleep(s)` suma `s` al reloj."""

    def __init__(self):
        self.t, self.ticking = 0.0, False

    def clock(self):
        return self.t

    async def sleep(self, s):
        if self.ticking:
            self.t += s
        await asyncio.sleep(0.002)


@pytest.fixture
def mk(tmp_path, monkeypatch):
    from app.shared.sync import engine as sync
    from app.shared.sync.transport import TransportError
    from fakes import LocalTransport

    e = Env(tmp_path)
    cfg = yaml.safe_load((tmp_path / "config" / "config.yaml").read_text(encoding="utf-8"))
    cfg["games"]["g1"]["process"] = "game.exe"
    cfg["games"]["g2"] = {
        "name": "Sin Proceso",
        "devices": ["dev-1", "dev-2"],
        "paths": {"dev-1": str(tmp_path / "p2"), "dev-2": "/home/u/g2"},
    }
    (tmp_path / "config" / "config.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    p = Proc()

    class T(LocalTransport):
        def process_running(self, name):
            if p.fail:
                raise TransportError("down")
            if p.reopen and not p.running:
                p.reads += 1
                return p.reads > 1
            return p.running

    real = sync.get_transport

    def gt(dev):
        if not dev.local:
            return T(e.laptop, down=p.down)
        t = real(dev)  # «Este equipo» real sobre tmpdir; solo el sondeo del proceso es falso
        t.process_running = lambda name: T(e.laptop).process_running(name)
        return t

    monkeypatch.setattr(sync, "get_transport", gt)
    monkeypatch.setattr(settings, "CONFIG_PATH", tmp_path / "config" / "config.yaml")
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(settings, "STATIC_DIR", tmp_path / "static")
    monkeypatch.setattr(settings, "HOOK_POLL", 0.05)
    monkeypatch.setattr(settings, "HOOK_SETTLE", 0.1)
    monkeypatch.setattr(settings, "HOOK_FIRST_SEEN", 0.6)

    def make():
        c = TestClient(create_app(Auth("admin", PW, 1, rounds=4)))
        c.env, c.proc, c.sim = e, p, Sim()
        c.app.state.watcher.clock, c.app.state.watcher.sleep = c.sim.clock, c.sim.sleep
        return c

    def login(c):
        assert c.post("/api/login", json={"user": "admin", "password": PW}).status_code == 200
        c.key = c.post("/api/profile/apikey").json()["key"]
        c.hdr = {"Authorization": f"Bearer {c.key}"}
        c.cookies.clear()  # sin cookie de sesión; el mismo cliente (`with`) mantiene un solo event loop para los vigilantes
        e.seed()

    make.login = login
    return make


@pytest.fixture
def cl(mk):
    with mk() as c:
        mk.login(c)
        yield c


def write_config(cfg):
    """Reescribe config.yaml de forma atómica: el vigilante la lee en cada sondeo (hilo aparte) y `write_text` trunca
    el fichero antes de escribir; leerlo vacío equivale a «sin juegos» (juego borrado) y falsea el resultado."""
    atomic_write(settings.CONFIG_PATH, cfg if isinstance(cfg, str) else yaml.safe_dump(cfg, allow_unicode=True))


def hopen(c, game="g1", device="dev-1"):
    return c.post(f"/api/hook/{game}/opened?device={device}", headers=c.hdr)


def watches(c):
    return c.get("/api/hook/watches", headers=c.hdr)


def wait_for(cond, secs=5):
    """Sondeo acotado de una condición (el límite solo corta un cuelgue; reloj monotónico, inmune a saltos de hora)."""
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def stopped(c, secs=5):
    """El vigilante ya no está armado: sin más sondeos ni reintentos posibles (sustituye a dormir «por si acaso»)."""
    return wait_for(lambda: watches(c).json() == [], secs)


def hist(trigger):
    return [x for x in history.read() if x["trigger"] == trigger]


def test_opened_arms_watch_and_reports_watching(cl):
    r = hopen(cl)
    j = r.json()
    assert r.status_code == 200 and j["watching"] is True and "watch_reason" not in j and j["outcome"] == "ok"
    w = watches(cl).json()
    assert (
        len(w) == 1
        and w[0]["game"] == "g1"
        and w[0]["device"] == "dev-1"
        and w[0]["state"] == "waiting"
        and w[0]["since"]
    )
    assert set(w[0]) == {"game", "device", "state", "since", "last_poll", "poll"}


def test_windows_without_process_or_appid_does_not_watch(cl, tmp_path):
    f = tmp_path / "config" / "config.yaml"
    cfg = yaml.safe_load(f.read_text(encoding="utf-8"))
    cfg["devices"]["dev-3"] = {"name": "Win", "host": "192.0.2.30", "user": "u", "os": "windows"}
    cfg["games"]["g3"] = {"name": "Win sin proceso", "devices": ["dev-3"], "paths": {"dev-3": "C:/Saves/g3"}}
    atomic_write(f, yaml.safe_dump(cfg, allow_unicode=True))
    r = hopen(cl, "g3", "dev-3")
    assert r.status_code == 200 and r.json()["watching"] is False and r.json()["watch_reason"] == "no_process"
    assert watches(cl).json() == []


def test_windows_without_process_but_with_appid_arms_watch(cl, tmp_path):
    f = tmp_path / "config" / "config.yaml"
    cfg = yaml.safe_load(f.read_text(encoding="utf-8"))
    cfg["devices"]["dev-3"] = {"name": "Win", "host": "192.0.2.30", "user": "u", "os": "windows"}
    cfg["games"]["g3"] = {
        "name": "Win steam",
        "devices": ["dev-3"],
        "paths": {"dev-3": "C:/Saves/g3"},
        "steam_appid": 10,
    }
    atomic_write(f, yaml.safe_dump(cfg, allow_unicode=True))
    r = hopen(cl, "g3", "dev-3")
    assert r.status_code == 200 and r.json()["watching"] is True
    assert len(watches(cl).json()) == 1


def test_game_without_process_but_with_path_arms_watch(cl):
    # Linux sin `process`: se vigila el entorno del proceso (appid o prefijo de la ruta del dispositivo)
    r = hopen(cl, "g2")
    assert r.status_code == 200 and r.json()["watching"] is True
    assert len(watches(cl).json()) == 1


def test_errors_do_not_arm(cl):
    assert hopen(cl, "nope").status_code == 404
    assert hopen(cl, "g1", "ghost").status_code == 404
    assert watches(cl).json() == []


def test_never_seen_is_discarded(cl):
    hopen(cl)
    cl.sim.ticking = True  # el reloj falso corre: los sondeos sin ver el proceso agotan `HOOK_FIRST_SEEN`
    assert wait_for(lambda: watches(cl).json() == [])
    h = hist("hook_closed")  # el descarte queda en el historial como omitido, con código estable
    assert len(h) == 1 and h[0]["result"] == "skipped" and h[0]["code"] == "err.hook.never_seen"
    assert h[0]["params"] == {"seconds": settings.HOOK_FIRST_SEEN} and h[0]["device"] == "dev-1"
    g = h[0]["games"]["g1"]
    assert g["result"] == "skipped" and g["code"] == "err.hook.never_seen" and g["name"]


def test_seen_then_closed_makes_one_hook_closed_checkpoint_with_skip(cl):
    e = cl.env
    hopen(cl)
    cl.proc.running = True
    assert wait_for(lambda: watches(cl).json() and watches(cl).json()[0]["state"] == "running")
    e.write(e.d1, "jugado", 3000)  # el dispositivo guarda partida mientras juega
    cl.proc.running = False
    assert wait_for(lambda: hist("hook_closed"))
    assert stopped(cl)
    h = history.read()
    assert [x["trigger"] for x in h].count("hook_closed") == 1 and h[0]["result"] == "ok"
    assert e.read(e.hub) == "jugado" and e.read(e.d2) == "jugado"
    assert watches(cl).json() == []


def test_closed_with_conflict_skips_never_resolves(cl):
    e = cl.env
    hopen(cl)
    cl.proc.running = True
    assert wait_for(lambda: watches(cl).json() and watches(cl).json()[0]["state"] == "running")
    e.write(e.d1, "pc1", 1000)
    e.write(e.d2, "pc2", 2000)
    cfg = yaml.safe_load(settings.CONFIG_PATH.read_text(encoding="utf-8"))
    cfg["games"]["g1"]["on_conflict"] = "newest"  # la política del juego se ignora
    write_config(cfg)
    cl.proc.running = False
    assert wait_for(lambda: hist("hook_closed"))
    assert hist("hook_closed")[0]["result"] == "conflict"
    assert (e.read(e.d1), e.read(e.d2), e.read(e.hub)) == ("pc1", "pc2", "base")


def test_transport_error_after_seen_counts_as_closed(cl):
    hopen(cl)
    cl.proc.running = True
    assert wait_for(lambda: watches(cl).json() and watches(cl).json()[0]["state"] == "running")
    cl.proc.fail = True
    cl.proc.running = False
    assert wait_for(lambda: watches(cl).json() == [])
    assert wait_for(lambda: hist("hook_closed"))  # el checkpoint corre con el dispositivo caído: aborta
    assert len(hist("hook_closed")) == 1 and hist("hook_closed")[0]["result"] == "aborted"


def test_second_opened_replaces_watch_single_checkpoint(cl):
    hopen(cl, device="dev-1")
    hopen(cl, device="dev-2")
    w = watches(cl).json()
    assert len(w) == 1 and w[0]["device"] == "dev-2"
    cl.proc.running = True
    assert wait_for(lambda: watches(cl).json()[0]["state"] == "running")
    cl.proc.running = False
    assert wait_for(lambda: hist("hook_closed"))
    assert stopped(cl)
    assert len(hist("hook_closed")) == 1


def test_locked_checkpoint_not_retried_and_logged(cl, caplog):
    import logging

    caplog.set_level(logging.INFO)
    hopen(cl)
    cl.proc.running = True
    assert wait_for(lambda: watches(cl).json() and watches(cl).json()[0]["state"] == "running")
    h = locking.acquire(settings.DATA_DIR / "locks" / "g1.lock")
    try:
        cl.proc.running = False
        assert stopped(cl)
        assert wait_for(lambda: hist("hook_closed"))  # el intento ya quedó anotado «ocupado» con el candado aún cogido
    finally:
        h.release()
    assert stopped(cl)
    h = hist("hook_closed")  # una sola entrada «omitido: ocupado», sin reintento y sin checkpoint
    assert len(h) == 1 and h[0]["result"] == "skipped" and h[0]["code"] == "err.hook.busy" and h[0]["device"] == "dev-1"
    assert any("sync_in_progress" in r.getMessage() or "ocupado" in r.getMessage() for r in caplog.records)


def test_aborted_checkpoint_not_retried(cl):
    hopen(cl)
    cl.proc.running = True
    assert wait_for(lambda: watches(cl).json() and watches(cl).json()[0]["state"] == "running")
    cl.proc.reopen = True  # el vigilante lo ve cerrado; al sincronizar el proceso figura abierto: aborta (process_open)
    cl.proc.running = False
    assert wait_for(lambda: hist("hook_closed"))
    assert stopped(cl)
    assert len(hist("hook_closed")) == 1 and hist("hook_closed")[0]["result"] == "aborted"


def test_watches_endpoint_auth(cl):
    assert cl.get("/api/hook/watches").status_code == 401
    bad = {"Authorization": "Bearer ck_" + "x" * 43}
    assert cl.get("/api/hook/watches", headers=bad).status_code == 401
    assert cl.post("/api/login", json={"user": "admin", "password": PW}).status_code == 200
    assert cl.get("/api/hook/watches").status_code == 401  # cookie de sesión sin key


def test_shutdown_cancels_watches(mk):
    c = mk()
    with c:
        mk.login(c)
        hopen(c)
        watcher = c.app.state.watcher
        tasks = list(watcher.tasks.values())
        assert tasks
    assert all(t.done() for t in tasks) and watcher.tasks == {}


def _seen_running(cl):
    hopen(cl)
    cl.proc.running = True
    assert wait_for(lambda: watches(cl).json() and watches(cl).json()[0]["state"] == "running")


def test_skipped_close_shows_reason_in_hook_status(cl):
    _seen_running(cl)
    h = locking.acquire(settings.DATA_DIR / "locks" / "g1.lock")  # lock ajeno: el checkpoint no corre
    try:
        cl.proc.running = False
        assert wait_for(lambda: hist("hook_closed"))
    finally:
        h.release()
    e = hist("hook_closed")
    assert len(e) == 1 and e[0]["result"] == "skipped" and e[0]["code"] == "err.hook.busy"
    assert cl.post("/api/login", json={"user": "admin", "password": PW}).status_code == 200
    st = cl.get("/api/games/g1/hook-status").json()["devices"][0]["last"]
    assert st["outcome"] == "skipped" and st["code"] == "err.hook.busy"


def test_game_removed_before_close_is_logged(cl):
    _seen_running(cl)
    cfg = yaml.safe_load(settings.CONFIG_PATH.read_text(encoding="utf-8"))
    del cfg["games"]["g1"]
    write_config(cfg)
    cl.proc.running = False
    assert wait_for(lambda: hist("hook_closed"))
    e = hist("hook_closed")[0]
    assert e["result"] == "skipped" and e["code"] == "err.hook.game_removed" and "g1" in e["games"]


def test_checkpoint_error_is_logged_without_message(cl):
    _seen_running(cl)
    write_config("games: [no es un mapa\n  secreto-xyz")  # config ilegible: el checkpoint lanza
    cl.proc.running = False
    assert wait_for(lambda: hist("hook_closed"))
    e = hist("hook_closed")[0]
    assert e["result"] == "error" and e["code"] == "err.hook.checkpoint_failed"
    assert set(e["params"]) == {"error"} and "secreto-xyz" not in str(e)


def test_history_failure_never_breaks_watcher(cl, monkeypatch):
    def boom(*a, **k):
        raise OSError("disco lleno")

    monkeypatch.setattr(history, "append", boom)
    hopen(cl)
    cl.sim.ticking = True
    assert wait_for(lambda: watches(cl).json() == [])  # el descarte ocurre aunque el historial falle


def test_disabled_game_not_watched_and_close_is_skipped(cl):
    from test_hook_opened import set_enabled

    cl.proc.running = True
    r = hopen(cl)
    assert r.json()["watching"] is True and len(watches(cl).json()) == 1
    set_enabled(cl.env, "g1", False)
    assert watches(cl).json() == []  # el chip desaparece
    cl.proc.running = False
    assert wait_for(lambda: hist("hook_closed"))
    h = hist("hook_closed")
    assert len(h) == 1 and h[0]["result"] == "skipped" and h[0]["code"] == "err.sync.game_disabled"
    assert h[0]["games"]["g1"]["code"] == "err.sync.game_disabled"
    assert len(hist("hook")) == 1  # solo el aviso de apertura: sin checkpoint de cierre
