"""`history.append` avisa a los listeners DESPUÉS de escribir y fuera del candado; ninguno rompe la escritura."""

import logging
import threading
from datetime import datetime, timezone

import pytest

from app.core import settings
from app.shared.users import history

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)


def _entry(i=1):
    return history.make_entry(NOW, 1.0, "scheduled", "ok", {"g": {"result": "ok", "message": ""}}, f"e{i}")


def test_listener_receives_entry_after_write():
    seen = []
    history.add_listener(lambda e: seen.append((e, [x["id"] for x in history.read()])))
    e = _entry()
    history.append(e, now=NOW)
    assert seen == [(e, [e["id"]])]  # al llamarse, la entrada ya está en disco


def test_listener_called_outside_lock():
    got = []

    def cb(e):
        got.append(history._lock.acquire(blocking=False))  # si append lo retuviera, esto sería False
        if got[-1]:
            history._lock.release()

    history.add_listener(cb)
    history.append(_entry(), now=NOW)
    assert got == [True]


def test_failing_listener_does_not_break_append_nor_others(caplog):
    seen = []

    def boom(e):
        raise RuntimeError("token=SECRETO-1")

    history.add_listener(boom)
    history.add_listener(lambda e: seen.append(e["id"]))
    with caplog.at_level(logging.WARNING):
        history.append(_entry(), now=NOW)
    assert len(history.read()) == 1 and len(seen) == 1
    assert "RuntimeError" in caplog.text and "SECRETO-1" not in caplog.text


def test_several_listeners_in_order():
    seen = []
    history.add_listener(lambda e: seen.append("a"))
    history.add_listener(lambda e: seen.append("b"))
    history.append(_entry(), now=NOW)
    assert seen == ["a", "b"]


def test_add_listener_is_idempotent_and_removable():
    seen = []

    def cb(e):
        seen.append(1)

    history.add_listener(cb)
    history.add_listener(cb)
    history.append(_entry(), now=NOW)
    assert seen == [1]
    history.remove_listener(cb)
    history.remove_listener(cb)  # no existe: sin error
    history.append(_entry(2), now=NOW)
    assert seen == [1]


def test_clear_listeners():
    seen = []
    history.add_listener(lambda e: seen.append(1))
    history.clear_listeners()
    history.append(_entry(), now=NOW)
    assert seen == []


def test_listener_not_called_when_write_fails(monkeypatch):
    seen = []
    history.add_listener(lambda e: seen.append(1))

    def fail(entries):
        raise OSError("disco lleno")

    monkeypatch.setattr(history, "_write", fail)
    with pytest.raises(OSError):
        history.append(_entry(), now=NOW)
    assert seen == []  # sin escritura no hay registro que avisar; el llamador ya captura el fallo


def test_listeners_thread_safe_registration():
    def reg(i):
        history.add_listener(lambda e, i=i: None)

    ts = [threading.Thread(target=reg, args=(i,)) for i in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(history._listeners) == 20
