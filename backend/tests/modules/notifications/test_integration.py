"""Fallos reales de sync -> historial -> aviso (dispatcher falso, sin red): ciclo del scheduler, sync manual y
cierre automático del vigilante. El listener se registra como lo hace `create_app`, pero con el dispatcher inyectado."""

import asyncio
import threading
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from push_helpers import sub_body

from app.core import settings
from app.modules.hook.service import HookService
from app.modules.notifications import service
from app.shared.sync import runs
from app.shared.sync.scheduler import Scheduler
from app.shared.users import history

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def sent(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setenv("CHECKPOINT_LANG", "es")
    service.subscribe(sub_body())
    out = []
    history.add_listener(lambda e: service.notify_entry(e, dispatcher=out.append))
    return out


@pytest.fixture
def sched(sent):
    mode = {"a": "ok"}

    class Cfg:
        devices = {"pc": SimpleNamespace(http=False)}
        games = {"a": SimpleNamespace(name="Zelda", on_conflict=None, enabled=True, devices=["pc"])}

    def runner(cfg, game, dry, log, **kw):
        if mode["a"] == "error":
            raise RuntimeError("token=SECRETO-1")
        return {"result": "ok", "message": ""}

    s = Scheduler(lambda: Cfg(), lambda g: False, clock=lambda: NOW, runner=runner)
    s.mode = mode
    return s


def test_scheduler_cycle_error_notifies_once_then_recovery(sched, sent):
    sched.mode["a"] = "error"
    asyncio.run(sched._cycle())
    assert len(sent) == 1 and sent[0]["event"] == "error" and sent[0]["game"] == "Zelda" and sent[0]["failure"]
    assert "SECRETO-1" not in repr(sent)
    asyncio.run(sched._cycle())  # mismo fallo: sin aviso nuevo
    assert len(sent) == 1
    sched.mode["a"] = "ok"
    asyncio.run(sched._cycle())
    assert len(sent) == 2 and sent[1]["event"] == "recovery" and sent[1]["failure"] is False


def test_scheduler_busy_skipped_does_not_fake_recovery(sched, sent):
    sched.mode["a"] = "error"
    asyncio.run(sched._cycle())
    sched.busy = lambda g: True  # ocupado: skipped
    asyncio.run(sched._cycle())
    assert len(sent) == 1  # ni recuperación falsa ni repetición
    assert service.load()["state"] == {"a": "error:err.sync.unexpected"}


def test_manual_sync_error_notifies(sent, monkeypatch):
    cfg = SimpleNamespace(games={"g": SimpleNamespace(enabled=True, name="Juego")})
    sc = SimpleNamespace(
        current=None, clock=lambda: NOW, game_detail=Scheduler.game_detail, summarize=Scheduler.summarize
    )

    def boom(*a, **k):
        raise RuntimeError("fallo")

    monkeypatch.setattr(runs, "run_sync", boom)
    reg = runs.RunRegistry()
    runs.start_manual_sync(reg, sc, cfg, "g", {})
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(5)
    assert len(sent) == 1 and sent[0]["event"] == "error" and sent[0]["game"] == "Juego"
    assert sent[0]["trigger"] == "manual"


def _hook():
    sc = SimpleNamespace(clock=lambda: NOW)
    cfg = SimpleNamespace(games={"g1": SimpleNamespace(name="Mi Juego")})
    return HookService(sc, runs.RunRegistry(), lambda: cfg)


def test_watch_note_checkpoint_error_notifies_never_seen_does_not(sent):
    h = _hook()
    h.watch_note("never_seen", "g1", "dev-1")  # skipped: nada
    assert sent == []
    h.watch_note("checkpoint_error", "g1", "dev-1", "OSError: detalle privado")
    assert len(sent) == 1 and sent[0]["event"] == "error" and sent[0]["game"] == "Mi Juego"
    assert sent[0]["code"] == "err.hook.checkpoint_failed" and sent[0]["trigger"] == "hook_closed"
    h.watch_note("checkpoint_error", "g1", "dev-1", "OSError: otra vez")
    assert len(sent) == 1  # dedupe


def test_hook_busy_and_removed_skipped_are_silent(sent):
    h = _hook()
    h.record_event("g1", "dev-1", "error", "err.hook.checkpoint_failed", {"error": "OSError"}, "Mi Juego")
    h.record_event("g1", "dev-1", "skipped", "err.hook.busy", name="Mi Juego")
    h.record_event("g1", "dev-1", "skipped", "err.hook.game_removed")  # sin name: clave id, también skipped
    assert len(sent) == 1
