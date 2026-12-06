import json
import logging
import os
import stat
import threading
from datetime import datetime, timezone

import pytest
from push_helpers import sub_body

from app.modules.notifications import service, texts, webpush
from app.shared.users import history

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


# ---- persistencia ----
def test_defaults_and_corrupt(data_dir):
    s = service.load()
    assert s["events"] == list(service.EVENTS) and s["last_result"] is None and s["state"] == {}
    assert s["subscriptions"] == [] and not {"url", "format", "enabled"} & set(s)
    data_dir.mkdir(parents=True)
    (data_dir / service.FILE).write_text("{no json", encoding="utf-8")
    assert service.load()["subscriptions"] == []
    (data_dir / service.FILE).write_text(
        json.dumps({"events": ["error", "zz"], "state": [1], "last_result": 5, "subscriptions": [1, {"id": "a"}]}),
        encoding="utf-8",
    )
    s = service.load()
    assert s["events"] == ["error"] and s["state"] == {} and s["last_result"] is None and s["subscriptions"] == []


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_file_mode_0600(data_dir):
    service.subscribe(sub_body())
    assert stat.S_IMODE((data_dir / service.FILE).stat().st_mode) == 0o600
    service.update({"events": ["error"]})
    assert stat.S_IMODE((data_dir / service.FILE).stat().st_mode) == 0o600


def test_legacy_rc1_file_is_rewritten_without_url(data_dir):
    data_dir.mkdir(parents=True)
    legacy = {
        "enabled": True,
        "url": "https://h.example/legacy-token",
        "format": "ntfy",
        "events": ["error"],
        "last_result": None,
        "state": {"z": "error:x"},
    }
    (data_dir / service.FILE).write_text(json.dumps(legacy), encoding="utf-8")
    s = service.load()
    assert not {"url", "format", "enabled"} & set(s) and s["events"] == ["error"] and s["state"] == {"z": "error:x"}
    assert "legacy-token" not in json.dumps(service.public_state())
    service.update({})  # cualquier guardado
    raw = json.loads((data_dir / service.FILE).read_text(encoding="utf-8"))
    assert "legacy-token" not in json.dumps(raw) and not {"url", "format", "enabled"} & set(raw)
    assert raw["events"] == ["error"] and raw["state"] == {"z": "error:x"}


# ---- update ----
def test_update_validation(data_dir):
    for bad in ("error", ["error", "nope"], [1]):
        with pytest.raises(service.NotifyError) as e:
            service.update({"events": bad})
        assert e.value.code == "err.notify.events_invalid"
    assert not (data_dir / service.FILE).exists()


def test_update_events_only_unknown_keys_ignored(data_dir):
    p = service.update({"events": ["recovery", "error"], "url": "https://x/y", "enabled": True})
    assert p["events"] == ["error", "recovery"]
    assert service.load()["events"] == ["error", "recovery"]
    assert "url" not in service.load() and "enabled" not in service.load()


def test_public_state_shape_never_exposes_endpoints(data_dir):
    r = service.subscribe(sub_body())
    p = service.public_state()
    assert set(p) == {"events", "vapid_public_key", "devices", "last_result"}
    assert p["vapid_public_key"] == webpush.public_key_b64url()
    assert p["devices"] == [{"id": r["id"], "label": "Móvil", "created": p["devices"][0]["created"]}]
    txt = json.dumps(p)
    assert "secret-endpoint" not in txt and "p256dh" not in txt and "auth" not in txt and "state" not in p


# ---- dispositivos ----
def bad(**mod):
    b = sub_body()
    b.update(mod)
    return b


def code_of(body):
    with pytest.raises(service.NotifyError) as e:
        service.subscribe(body)
    return e.value.code


def test_subscribe_validation(data_dir):
    inv = "err.notify.subscription_invalid"
    sub = sub_body()["subscription"]
    cases = [
        None,
        [],
        {},
        {"subscription": "x"},
        {"subscription": {"endpoint": sub["endpoint"]}},
        {"subscription": {"endpoint": "http://push.example/x", "keys": sub["keys"]}},
        {"subscription": {"endpoint": "https://", "keys": sub["keys"]}},
        {"subscription": {"endpoint": 5, "keys": sub["keys"]}},
        {"subscription": {"endpoint": sub["endpoint"], "keys": {"p256dh": "AAAA", "auth": sub["keys"]["auth"]}}},
        {"subscription": {"endpoint": sub["endpoint"], "keys": {"p256dh": sub["keys"]["p256dh"], "auth": "AAAA"}}},
        {"subscription": {"endpoint": sub["endpoint"], "keys": {"p256dh": "", "auth": ""}}},
        {"subscription": {"endpoint": sub["endpoint"], "keys": {"p256dh": 1, "auth": 2}}},
        {"subscription": {"endpoint": sub["endpoint"], "keys": {"p256dh": "!!!", "auth": "???"}}},
        bad(label="x" * 61),
        bad(label=5),
    ]
    for c in cases:
        assert code_of(c) == inv, c
    assert service.load()["subscriptions"] == []


def test_subscribe_label_fallback_and_strip(data_dir):
    service.subscribe(bad(label="  Mi tablet "))
    assert service.load()["subscriptions"][0]["label"] == "Mi tablet"
    b = sub_body(2)
    b.pop("label")
    service.subscribe(b)
    service.subscribe(sub_body(3, label="   "))
    assert [s["label"] for s in service.load()["subscriptions"]] == ["Mi tablet", "Dispositivo", "Dispositivo"]


def test_subscribe_idempotent_by_endpoint_keeps_id(data_dir):
    a = service.subscribe(sub_body(1, "Uno"))
    b = service.subscribe(sub_body(1, "Renombrado"))  # mismas URL, claves nuevas
    assert a["id"] == b["id"] and len(b["devices"]) == 1 and b["devices"][0]["label"] == "Renombrado"
    assert b["devices"][0]["created"] == a["devices"][0]["created"]
    assert service.load()["subscriptions"][0]["keys"] != sub_body(1)["subscription"]["keys"]
    c = service.subscribe(sub_body(2))
    assert c["id"] != a["id"] and len(c["devices"]) == 2 and len(c["id"]) >= 8


def test_subscribe_max_20(data_dir):
    for n in range(20):
        service.subscribe(sub_body(n))
    assert code_of(sub_body(99)) == "err.notify.too_many"
    service.subscribe(sub_body(3, "Ya existe"))  # actualizar uno existente sigue permitido
    assert len(service.load()["subscriptions"]) == 20


def test_unsubscribe(data_dir):
    a = service.subscribe(sub_body(1))
    service.subscribe(sub_body(2))
    p = service.unsubscribe(a["id"])
    assert len(p["devices"]) == 1 and len(service.load()["subscriptions"]) == 1
    with pytest.raises(service.NotifyError) as e:
        service.unsubscribe(a["id"])
    assert e.value.code == "err.notify.device_missing"


# ---- envío ----
MSG = {"title": "Zelda: error", "body": "Zelda: error (err.x)", "tag": "Zelda", "event": "error", "game": "Zelda"}


def test_send_to_all_devices_payload_and_urgency(data_dir, pushes):
    service.subscribe(sub_body(1))
    service.subscribe(sub_body(2))
    r = service.send_and_record({**MSG, "failure": True, "code": "err.x", "trigger": "manual"})
    assert r["ok"] is True and r["sent"] == 2 and r["failed"] == 0 and r["removed"] == 0 and r["at"]
    assert "error" not in r
    assert len(pushes.calls) == 2
    assert pushes.payload() == MSG  # solo title/body/tag/event/game
    assert pushes.calls[0]["headers"]["Urgency"] == "high" and pushes.calls[0]["ttl"] == 86400
    assert (
        pushes.calls[0]["timeout"] == 10.0
        and pushes.calls[0]["vapid_claims"]["sub"] == webpush.VAPID_SUB == "https://github.com"
    )
    service.send_and_record({**MSG, "event": "recovery", "failure": False})
    assert pushes.calls[-1]["headers"]["Urgency"] == "normal"
    assert service.load()["last_result"]["ok"] is True


def test_gone_subscription_is_deleted(data_dir, pushes):
    a = service.subscribe(sub_body(1))
    service.subscribe(sub_body(2))
    pushes.by_endpoint[sub_body(1)["subscription"]["endpoint"]] = 410
    r = service.send_and_record(MSG)
    assert r["ok"] is True and r["sent"] == 1 and r["removed"] == 1 and r["failed"] == 0
    ids = [s["id"] for s in service.load()["subscriptions"]]
    assert len(ids) == 1 and a["id"] not in ids
    pushes.by_endpoint[sub_body(2)["subscription"]["endpoint"]] = 404
    r = service.send_and_record(MSG)
    assert r["ok"] is False and r["removed"] == 1 and r["sent"] == 0
    assert service.load()["subscriptions"] == []


def test_failure_recorded_without_endpoint(data_dir, pushes, caplog):
    service.subscribe(sub_body(1))
    pushes.status = 503
    with caplog.at_level(logging.DEBUG):
        r = service.send_and_record(MSG)
    assert r["ok"] is False and r["failed"] == 1 and r["error"] == {"status": 503}
    assert len(service.load()["subscriptions"]) == 1  # un fallo transitorio no borra el dispositivo
    assert "secret-endpoint" not in caplog.text and "secret-endpoint" not in json.dumps(service.load()["last_result"])
    pushes.status, pushes.raises = 201, RuntimeError("fallo con https://push.example/secret-endpoint-1")
    r = service.send_and_record(MSG)
    assert r["ok"] is False and r["error"] == {"type": "RuntimeError"}
    assert "secret-endpoint" not in caplog.text


def test_send_without_devices_never_raises(data_dir, pushes):
    r = service.send_and_record(MSG)
    assert r["ok"] is False and r["sent"] == 0 and r["error"] == {"type": "no_devices"} and pushes.calls == []


def test_test_message(data_dir, monkeypatch):
    monkeypatch.setenv("CHECKPOINT_LANG", "es")
    m = service.test_message()
    assert m["title"] == "Aviso de prueba" and m["tag"] == "checkpoint" and m["event"] == "test" and not m["failure"]


def test_dispatch_runs_in_daemon_thread_and_swallows(data_dir):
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
    service.subscribe(sub_body())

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
    assert (
        m["event"] == "recovery"
        and m["title"] == "Zelda: vuelve a sincronizar"
        and m["tag"] == "Zelda"
        and m["failure"] is False
    )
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


def test_no_devices_does_nothing(sent):
    out, d = sent
    service.unsubscribe(service.load()["subscriptions"][0]["id"])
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
    assert len(out) == 1 and m["title"] == "2 juegos con cambios de estado" and m["tag"] == "checkpoint"
    assert m["body"].count("\n") == 1 and "Alfa" in m["body"] and "Beta" in m["body"]
    assert "Gama" not in m["body"] and "(err.x)" in m["body"]
    assert m["trigger"] == "hook" and m["failure"] is True
    assert service.load()["state"] == {"a": "error:err.x", "b": "conflict:err.sync.conflict", "c": None}


def test_game_name_falls_back_to_key_and_lang(sent, monkeypatch):
    out, d = sent
    monkeypatch.setenv("CHECKPOINT_LANG", "en")
    m = run(entry("aborted", {"zelda": g("aborted")}), d)
    assert m["title"] == "zelda: aborted" and m["game"] == "zelda"


def test_last_result_not_touched_by_notify_without_send(sent):
    out, d = sent
    run(entry("ok", {"z": g("ok")}), d)
    assert service.load()["last_result"] is None


def test_notify_entry_default_dispatcher_and_invalid_entry(sent, pushes):
    out, d = sent
    assert service.notify_entry({"result": "error"}, dispatcher=d)["event"] == "error"  # sin games: _global
    assert service.notify_entry("basura", dispatcher=d) is None
    t = []
    service.notify_entry(
        entry("error", {"q": g("error", "err.q", "Q")}), dispatcher=lambda m: t.append(service.dispatch(m))
    )
    t[0].join(5)
    assert pushes.calls and pushes.payload()["tag"] == "Q" and service.load()["last_result"]["ok"] is True


# ---- textos ----
def test_texts_recuperacion_sin_codigo():
    rec = [{"game": "Zelda", "event": "recovery", "code": "err.sync.done", "params": {}}]
    assert texts.render(rec, "es") == ("Zelda: vuelve a sincronizar", "Zelda: vuelve a sincronizar")
    assert texts.render(rec, "en") == ("Zelda: syncs again", "Zelda: syncs again")
    mixed = rec + [{"game": "Mario", "event": "error", "code": "err.sync.x", "params": {}}]
    assert texts.render(mixed, "en")[1] == "Zelda: syncs again\nMario: error (err.sync.x)"


def test_texts_es_en():
    one = [{"game": "Zelda", "event": "conflict", "code": "err.sync.conflict", "params": {}}]
    t, m = texts.render(one, "es")
    assert t == "Zelda: conflicto" and "(err.sync.conflict)" in m
    t, m = texts.render(one, "en")
    assert t == "Zelda: conflict" and "(err.sync.conflict)" in m
    for ev, es, en in [
        ("error", "error", "error"),
        ("aborted", "cancelada", "aborted"),
        ("partial", "parcial", "partial"),
    ]:
        c = [{"game": "G", "event": ev, "code": None, "params": {}}]
        assert texts.render(c, "es")[0] == f"G: {es}"
        assert texts.render(c, "en")[0] == f"G: {en}"
        assert "(" not in texts.render(c, "es")[1]
    rec = [{"game": "G", "event": "recovery", "code": None, "params": {}}]
    assert texts.render(rec, "es")[0] == "G: vuelve a sincronizar"
    assert texts.render(rec, "en")[0] == "G: syncs again"
    many = one + rec
    assert texts.render(many, "en")[0] == "2 games changed state"
    assert texts.render(many, "es")[0] == "2 juegos con cambios de estado"
    assert texts.test_message("es") == ("Aviso de prueba", "Si ves esto, las notificaciones funcionan.")
    assert texts.test_message("en") == ("Test notification", "If you see this, notifications work.")
    assert texts.render(one, "xx")[0] == "Zelda: conflict"  # idioma desconocido: inglés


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


# ---- dispositivo http: estado de dedupe propio ----
def dev_entry(result, device, name, code=None):
    return history.make_entry(
        NOW, 0.0, "hook", result, {"z": g(result, code, "Zelda")}, code=code, device=device, device_name=name
    )


def test_two_devices_same_game_do_not_flap(sent):
    out, d = sent
    err = lambda: dev_entry("error", "deck", "Steam Deck", "err.sync.a")  # noqa: E731
    ok = lambda: dev_entry("ok", "pc", "PC")  # noqa: E731
    assert run(err(), d)["event"] == "error"
    assert run(ok(), d) is None
    assert run(err(), d) is None
    assert run(ok(), d) is None
    assert len(out) == 1
    assert service.load()["state"] == {"z@deck": "error:err.sync.a", "z@pc": None}


def test_device_recovery_is_real_and_named(sent):
    out, d = sent
    run(dev_entry("error", "deck", "Steam Deck", "err.sync.a"), d)
    m = run(dev_entry("ok", "deck", "Steam Deck"), d)
    assert m["event"] == "recovery" and m["title"] == "Zelda (Steam Deck): vuelve a sincronizar"
    assert m["tag"] == "Zelda@Steam Deck"


def test_entry_without_device_keeps_plain_key_and_text(sent):
    out, d = sent
    m = run(entry("error", {"z": g("error", "err.sync.a", "Zelda")}), d)
    assert m["title"] == "Zelda: error" and m["tag"] == "Zelda"
    assert service.load()["state"] == {"z": "error:err.sync.a"}


def test_texts_device_name_es_en():
    c = [{"game": "Zelda", "device": "Steam Deck", "event": "error", "code": "err.x", "params": {}}]
    assert texts.render(c, "es") == ("Zelda (Steam Deck): error", "Zelda (Steam Deck): error (err.x)")
    assert texts.render(c, "en")[0] == "Zelda (Steam Deck): error"
    many = c + [{"game": "Mario", "event": "recovery", "code": None, "params": {}}]
    assert texts.render(many, "en")[1] == "Zelda (Steam Deck): error (err.x)\nMario: syncs again"
