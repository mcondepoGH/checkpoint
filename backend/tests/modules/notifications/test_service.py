import json
import logging
import os
import stat
import urllib.parse
from datetime import datetime, timezone

import pytest

from app.modules.notifications import service, texts
from app.shared.users import history

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


# ---- URL ----
@pytest.mark.parametrize(
    "url,ok",
    [
        ("http://h.example/x", True),
        ("https://h.example:8080/x?a=1", True),
        ("ftp://h.example/x", False),
        ("javascript:alert(1)", False),
        ("https://", False),
        ("h.example/x", False),
        ("", False),
        (None, False),
        (5, False),
    ],
)
def test_validate_url(url, ok):
    assert service.valid_url(url) is ok


def test_mask_url():
    assert service.mask_url("https://user:pw@ntfy.example:8443/topic/secret?x=1") == "https://ntfy.example:8443/…"
    assert service.mask_url("http://h.example/a/b") == "http://h.example/…"
    assert service.mask_url("") == ""


# ---- persistencia ----
def test_defaults_and_corrupt(data_dir):
    s = service.load()
    assert s["enabled"] is False and s["url"] == "" and s["format"] == "generic"
    assert s["events"] == list(service.EVENTS) and s["last_result"] is None and s["state"] == {}
    data_dir.mkdir(parents=True)
    (data_dir / service.FILE).write_text("{no json", encoding="utf-8")
    assert service.load()["enabled"] is False
    (data_dir / service.FILE).write_text(
        json.dumps(
            {"enabled": "x", "format": "zz", "events": ["error", "zz"], "url": 3, "state": [1], "last_result": 5}
        ),
        encoding="utf-8",
    )
    s = service.load()
    assert s["enabled"] is False and s["format"] == "generic" and s["events"] == ["error"]
    assert s["url"] == "" and s["state"] == {} and s["last_result"] is None


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_file_mode_0600(data_dir):
    service.update({"enabled": True, "url": "https://h.example/x"})
    mode = stat.S_IMODE((data_dir / service.FILE).stat().st_mode)
    assert mode == 0o600
    service.update({"format": "ntfy"})
    assert stat.S_IMODE((data_dir / service.FILE).stat().st_mode) == 0o600


# ---- update ----
def err(**body):
    with pytest.raises(service.NotifyError) as e:
        service.update(body)
    return e.value.code


def test_update_validation(data_dir):
    assert err(url="ftp://x/y") == "err.notify.url_invalid"
    assert err(url=7) == "err.notify.url_invalid"
    assert err(enabled=True) == "err.notify.url_missing"
    assert err(enabled="yes") == "err.notify.bool_required"
    assert err(format="xml") == "err.notify.format_invalid"
    assert err(events="error") == "err.notify.events_invalid"
    assert err(events=["error", "nope"]) == "err.notify.events_invalid"
    assert not (data_dir / service.FILE).exists()


def test_update_keep_and_delete_url(data_dir):
    service.update({"enabled": True, "url": "https://h.example/secret", "format": "ntfy", "events": ["error"]})
    service.update({"enabled": True})  # url ausente: conserva
    service.update({"url": ""})  # vacía: conserva
    s = service.load()
    assert s["url"] == "https://h.example/secret" and s["format"] == "ntfy" and s["events"] == ["error"]
    assert err(url=None, enabled=True) == "err.notify.url_missing"
    assert service.load()["url"] == "https://h.example/secret"
    service.update({"url": None, "enabled": False})
    s = service.load()
    assert s["url"] == "" and s["enabled"] is False


def test_public_state_never_full_url(data_dir):
    service.update({"enabled": True, "url": "http://h.example/token123"})
    p = service.public_state()
    assert p["url_set"] is True and p["url_masked"] == "http://h.example/…"
    assert "token123" not in json.dumps(p) and "url" not in p and "state" not in p
    service.update({"url": None, "enabled": False})
    p = service.public_state()
    assert p["url_set"] is False and p["url_masked"] == ""


# ---- envío ----
def test_send_generic(data_dir, hub):
    service.update({"url": hub.url, "format": "generic"})
    msg = {
        "title": "Checkpoint: Zelda error",
        "message": "Zelda: error (err.sync.x)",
        "event": "error",
        "code": "err.sync.x",
        "params": {"a": 1},
        "game": "Zelda",
        "trigger": "manual",
        "failure": True,
    }
    r = service.send_and_record(msg)
    assert r["ok"] is True and "code" not in r and r["at"]
    req = hub.requests[0]
    assert req["method"] == "POST" and req["path"] == "/hook/secret-token"
    assert req["headers"]["Content-Type"].startswith("application/json")
    assert req["headers"]["User-Agent"].startswith("Checkpoint/")
    b = hub.json()
    assert b["title"] == "Checkpoint: Zelda error" and b["message"] == "Zelda: error (err.sync.x)"
    assert b["body"] == b["message"] and b["content"] == "**Checkpoint: Zelda error**\nZelda: error (err.sync.x)"
    assert b["event"] == "error" and b["code"] == "err.sync.x" and b["params"] == {"a": 1}
    assert b["game"] == "Zelda" and b["trigger"] == "manual"
    assert service.load()["last_result"]["ok"] is True


def test_send_generic_discord_limit(data_dir, hub):
    service.update({"url": hub.url})
    service.send_and_record({"title": "T", "message": "x" * 5000, "event": "error"})
    assert len(hub.json()["content"]) <= 2000


def test_send_ntfy(data_dir, hub):
    service.update({"url": hub.url + "?tag=a", "format": "ntfy"})
    service.send_and_record(
        {"title": "Checkpoint: Ñandú error ✓", "message": "Ñandú: error áé", "event": "error", "failure": True}
    )
    req = hub.requests[0]
    assert req["body"].decode("utf-8") == "Ñandú: error áé"
    assert req["headers"]["Content-Type"].startswith("text/plain")
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(req["path"]).query)
    assert q["title"] == ["Checkpoint: Ñandú error ✓"] and q["priority"] == ["high"] and q["tag"] == ["a"]
    assert "Title" not in req["headers"]
    service.send_and_record({"title": "ok", "message": "m", "event": "recovery", "failure": False})
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(hub.requests[1]["path"]).query)
    assert "priority" not in q


def test_no_redirects(data_dir, hub):
    hub.status, hub.location = 302, "http://127.0.0.1:9/other"
    service.update({"url": hub.url})
    r = service.send_and_record({"title": "t", "message": "m", "event": "error"})
    assert r["ok"] is False and r["code"] == "err.notify.send_failed" and r["params"] == {"status": 302}
    assert len(hub.requests) == 1


def test_http_error_status(data_dir, hub, caplog):
    hub.status = 500
    service.update({"url": hub.url})
    with caplog.at_level(logging.DEBUG):
        r = service.send_and_record({"title": "t", "message": "m", "event": "error"})
    assert r["ok"] is False and r["params"] == {"status": 500}
    assert len(hub.requests) == 1  # un único intento
    assert "secret-token" not in caplog.text and "127.0.0.1" not in caplog.text
    assert service.load()["last_result"]["code"] == "err.notify.send_failed"


def test_timeout_and_connection_failure(data_dir, hub, monkeypatch, caplog):
    monkeypatch.setattr(service, "TIMEOUT", 0.2)
    hub.delay = 0.6
    service.update({"url": hub.url})
    with caplog.at_level(logging.DEBUG):
        r = service.send_and_record({"title": "t", "message": "m", "event": "error"})
    assert r["ok"] is False and r["code"] == "err.notify.send_failed" and "type" in r["params"]
    hub.httpd.shutdown()
    hub.httpd.server_close()
    r = service.send_and_record({"title": "t", "message": "m", "event": "error"})
    assert r["ok"] is False and r["params"]["type"]
    assert "secret-token" not in caplog.text
    hub.httpd.server_close()


def test_send_without_url_or_error_never_raises(data_dir, monkeypatch):
    r = service.send_and_record({"title": "t", "message": "m", "event": "error"})
    assert r["ok"] is False and r["code"] == "err.notify.url_missing"
    service.update({"url": "https://h.example/x"})

    def boom(*a, **k):
        raise RuntimeError("fallo con https://h.example/x")

    monkeypatch.setattr(service, "_post", boom)
    r = service.send_and_record({"title": "t", "message": "m", "event": "error"})
    assert r["ok"] is False and r["params"] == {"type": "RuntimeError"}


def test_dispatch_runs_in_daemon_thread_and_swallows(data_dir):
    import threading

    seen = []
    t = service.dispatch({"title": "t"}, sender=lambda m: seen.append((m, threading.current_thread())))
    t.join(2)
    assert seen[0][0] == {"title": "t"} and seen[0][1] is not threading.main_thread() and t.daemon

    def boom(m):
        raise RuntimeError("x")

    t = service.dispatch({"title": "t"}, sender=boom)
    t.join(2)
    assert not t.is_alive()


# ---- notify_entry ----
def entry(result="error", games=None, trigger="scheduled", code=None, params=None):
    games = games if games is not None else {}
    return history.make_entry(NOW, 1.0, trigger, result, games, code=code, params=params)


def g(result, code=None, name=None, params=None):
    d = {"result": result, "message": ""}
    if code:
        d["code"], d["params"] = code, params or {}
    if name:
        d["name"] = name
    return d


@pytest.fixture
def sent(data_dir, monkeypatch):
    out = []
    monkeypatch.setenv("CHECKPOINT_LANG", "es")
    service.update({"enabled": True, "url": "https://h.example/x"})

    def d(m):
        out.append(m)

    return out, d


def run(e, d):
    return service.notify_entry(e, dispatcher=d)


def test_dedupe_same_failure_does_not_repeat(sent):
    out, d = sent
    e = entry("error", {"z": g("error", "err.sync.a", "Zelda")})
    assert run(e, d)["event"] == "error"
    assert run(e, d) is None and len(out) == 1
    assert service.load()["state"] == {"z": "error:err.sync.a"}


def test_recovery_and_change_of_code(sent):
    out, d = sent
    run(entry("error", {"z": g("error", "err.sync.a", "Zelda")}), d)
    m = run(entry("error", {"z": g("error", "err.sync.b", "Zelda")}), d)
    assert m and m["event"] == "error" and m["code"] == "err.sync.b"
    m = run(entry("ok", {"z": g("ok", name="Zelda")}), d)
    assert m["event"] == "recovery" and "vuelve a sincronizar" in m["title"] and m["failure"] is False
    assert service.load()["state"] == {"z": None}
    assert run(entry("ok", {"z": g("ok")}), d) is None
    assert run(entry("skipped", {"z": g("skipped")}), d) is None
    assert len(out) == 3


def test_ok_without_previous_failure_silent(sent):
    out, d = sent
    assert run(entry("ok", {"z": g("ok")}), d) is None and out == []


def test_events_filter_still_updates_state(sent):
    out, d = sent
    service.update({"events": ["conflict"]})
    assert run(entry("error", {"z": g("error", "err.x")}), d) is None
    assert service.load()["state"] == {"z": "error:err.x"}
    # recuperación filtrada también
    assert run(entry("ok", {"z": g("ok")}), d) is None
    assert out == []
    service.update({"events": ["conflict", "recovery"]})
    assert run(entry("conflict", {"z": g("conflict", "err.sync.conflict")}), d)["event"] == "conflict"
    assert run(entry("ok", {"z": g("ok")}), d)["event"] == "recovery"


def test_disabled_does_nothing(sent):
    out, d = sent
    service.update({"enabled": False})
    assert run(entry("error", {"z": g("error", "err.x")}), d) is None
    assert service.load()["state"] == {} and out == []


def test_global_key_when_no_games(sent):
    out, d = sent
    m = run(entry("error", {}, code="err.sync.global"), d)
    assert m and m["code"] == "err.sync.global"
    assert service.load()["state"] == {"_global": "error:err.sync.global"}
    assert run(entry("error", {}, code="err.sync.global"), d) is None


def test_several_games_one_message(sent):
    out, d = sent
    e = entry(
        "partial",
        {"a": g("error", "err.x", "Alfa"), "b": g("conflict", "err.sync.conflict", "Beta"), "c": g("ok", name="Gama")},
        trigger="hook",
    )
    m = run(e, d)
    assert len(out) == 1 and m["title"] == "Checkpoint: 2 juegos con cambios de estado"
    assert m["message"].count("\n") == 1 and "Alfa" in m["message"] and "Beta" in m["message"]
    assert "Gama" not in m["message"] and "(err.x)" in m["message"]
    assert m["trigger"] == "hook" and m["failure"] is True
    assert service.load()["state"] == {"a": "error:err.x", "b": "conflict:err.sync.conflict", "c": None}


def test_game_name_falls_back_to_key_and_lang(sent, monkeypatch):
    out, d = sent
    monkeypatch.setenv("CHECKPOINT_LANG", "en")
    m = run(entry("aborted", {"zelda": g("aborted")}), d)
    assert m["title"] == "Checkpoint: zelda aborted" and m["game"] == "zelda"


def test_last_result_not_touched_by_notify_without_send(sent):
    out, d = sent
    run(entry("ok", {"z": g("ok")}), d)
    assert service.load()["last_result"] is None


def test_notify_entry_default_dispatcher_and_invalid_entry(sent, hub):
    out, d = sent
    assert service.notify_entry({"result": "error"}, dispatcher=d)["event"] == "error"  # sin games: _global
    assert service.notify_entry("basura", dispatcher=d) is None
    service.update({"url": hub.url})
    t = []
    service.notify_entry(
        entry("error", {"q": g("error", "err.q", "Q")}), dispatcher=lambda m: t.append(service.dispatch(m))
    )
    t[0].join(5)
    assert hub.requests and service.load()["last_result"]["ok"] is True


# ---- textos ----
def test_texts_recuperacion_sin_codigo():
    rec = [{"game": "Zelda", "event": "recovery", "code": "err.sync.done", "params": {}}]
    assert texts.render(rec, "es") == ("Checkpoint: Zelda vuelve a sincronizar", "Zelda: vuelve a sincronizar")
    assert texts.render(rec, "en") == ("Checkpoint: Zelda syncs again", "Zelda: syncs again")
    mixed = rec + [{"game": "Mario", "event": "error", "code": "err.sync.x", "params": {}}]
    assert texts.render(mixed, "en")[1] == "Zelda: syncs again\nMario: error (err.sync.x)"


def test_texts_es_en():
    one = [{"game": "Zelda", "event": "conflict", "code": "err.sync.conflict", "params": {}}]
    t, m = texts.render(one, "es")
    assert t == "Checkpoint: Zelda conflicto" and "(err.sync.conflict)" in m
    t, m = texts.render(one, "en")
    assert t == "Checkpoint: Zelda conflict" and "(err.sync.conflict)" in m
    for ev, es, en in [
        ("error", "error", "error"),
        ("aborted", "cancelada", "aborted"),
        ("partial", "parcial", "partial"),
    ]:
        c = [{"game": "G", "event": ev, "code": None, "params": {}}]
        assert texts.render(c, "es")[0] == f"Checkpoint: G {es}"
        assert texts.render(c, "en")[0] == f"Checkpoint: G {en}"
        assert "(" not in texts.render(c, "es")[1]
    rec = [{"game": "G", "event": "recovery", "code": None, "params": {}}]
    assert texts.render(rec, "es")[0] == "Checkpoint: G vuelve a sincronizar"
    assert texts.render(rec, "en")[0] == "Checkpoint: G syncs again"
    many = one + rec
    assert texts.render(many, "en")[0] == "Checkpoint: 2 games changed state"
    assert texts.render(many, "es")[0] == "Checkpoint: 2 juegos con cambios de estado"
    assert texts.test_message("es")[0] == "Checkpoint: aviso de prueba"
    assert texts.test_message("en")[0] == "Checkpoint: test alert"
    assert texts.render(one, "xx")[0] == "Checkpoint: Zelda conflict"  # idioma desconocido: inglés


def test_skipped_does_not_change_state(sent):
    out, d = sent
    run(entry("error", {"z": g("error", "err.sync.a", "Zelda")}), d)
    assert run(entry("skipped", {"z": g("skipped", "err.hook.busy")}), d) is None
    assert service.load()["state"] == {"z": "error:err.sync.a"}  # el fallo sigue pendiente de recuperación
    assert run(entry("error", {"z": g("error", "err.sync.a", "Zelda")}), d) is None  # y no se repite
    m = run(entry("ok", {"z": g("ok", name="Zelda")}), d)
    assert m["event"] == "recovery" and len(out) == 2


def test_skipped_alone_leaves_no_state(sent):
    out, d = sent
    assert run(entry("skipped", {"z": g("skipped")}), d) is None
    assert service.load()["state"] == {}
    assert run(entry("skipped", {}, trigger="hook_closed"), d) is None  # global skipped
    assert out == [] and service.load()["state"] == {}
