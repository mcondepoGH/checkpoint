"""Avisos Web Push: ajustes y dispositivos suscritos (`DATA_DIR/notifications.json`, 0600: los endpoints son URL-capacidad,
secretos), envío (`webpush`) y lógica de qué avisar (`notify_entry`, con dedupe por juego). Ningún fallo de envío
propaga excepción."""

import base64
import binascii
import json
import logging
import os
import secrets
import threading
import urllib.parse
from typing import Callable, List, Optional

from app.core import settings
from app.core.redact import redact
from app.modules.notifications import texts, webpush
from app.shared.time import iso, utcnow

FILE = "notifications.json"
EVENTS = ("error", "conflict", "aborted", "partial", "recovery")
GLOBAL_KEY = "_global"
MAX_DEVICES = 20
LABEL_MAX = 60
DEFAULT_LABEL = "Dispositivo"
GENERIC_TAG = "checkpoint"
log = logging.getLogger("checkpoint.notifications")
_lock = threading.RLock()


class NotifyError(ValueError):
    """Validación fallida: `code` es el código de error (`err.notify.*`) que devuelve la API."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# ---- persistencia ----
def _path():
    return settings.DATA_DIR / FILE


def defaults() -> dict:
    return {"events": list(EVENTS), "last_result": None, "state": {}, "subscriptions": []}


def _b64_len(v, n: int) -> bool:
    """`v` es base64url (con o sin relleno) y decodifica a exactamente `n` bytes."""
    if not isinstance(v, str) or not v or len(v) > 200:
        return False
    try:
        return len(base64.urlsafe_b64decode(v + "=" * (-len(v) % 4))) == n
    except (binascii.Error, ValueError):
        return False


def _valid_endpoint(url) -> bool:
    if not isinstance(url, str) or len(url) > 2048:
        return False
    try:
        p = urllib.parse.urlsplit(url.strip())
        return p.scheme == "https" and bool(p.hostname)
    except ValueError:
        return False


def _clean_sub(raw) -> Optional[dict]:
    """Suscripción guardada válida o None (se descartan entradas dañadas al cargar)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not raw["id"]:
        return None
    keys = raw.get("keys")
    if not isinstance(keys, dict) or not _valid_endpoint(raw.get("endpoint")):
        return None
    if not _b64_len(keys.get("p256dh"), 65) or not _b64_len(keys.get("auth"), 16):
        return None
    label = raw.get("label") if isinstance(raw.get("label"), str) else DEFAULT_LABEL
    return {
        "id": raw["id"],
        "endpoint": raw["endpoint"].strip(),
        "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
        "label": label[:LABEL_MAX] or DEFAULT_LABEL,
        "created": raw.get("created") if isinstance(raw.get("created"), str) else "",
    }


def load() -> dict:
    """Lee los ajustes. Las claves heredadas de la rc.1 (`url`, `format`, `enabled`) se ignoran y desaparecen al guardar."""
    cfg = defaults()
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            return cfg
    except (OSError, ValueError):
        return cfg
    if isinstance(saved.get("events"), list):
        cfg["events"] = [e for e in EVENTS if e in saved["events"]]
    if isinstance(saved.get("last_result"), dict):
        cfg["last_result"] = saved["last_result"]
    if isinstance(saved.get("state"), dict):
        cfg["state"] = {str(k): v for k, v in saved["state"].items() if v is None or isinstance(v, str)}
    if isinstance(saved.get("subscriptions"), list):
        subs = (_clean_sub(s) for s in saved["subscriptions"])
        cfg["subscriptions"] = [s for s in subs if s][:MAX_DEVICES]
    return cfg


def save(cfg: dict) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(cfg))
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def _devices(cfg: dict) -> List[dict]:
    return [{"id": s["id"], "label": s["label"], "created": s["created"]} for s in cfg["subscriptions"]]


def public_state() -> dict:
    """Sin endpoints ni claves de las suscripciones."""
    cfg = load()
    return {
        "events": cfg["events"],
        "vapid_public_key": webpush.public_key_b64url(),
        "devices": _devices(cfg),
        "last_result": cfg["last_result"],
    }


def update(body: dict) -> dict:
    """Aplica `{events}`; el resto de claves se ignora."""
    with _lock:
        cfg = load()
        if "events" in body:
            ev = body["events"]
            if not isinstance(ev, list) or not all(isinstance(e, str) and e in EVENTS for e in ev):
                raise NotifyError("err.notify.events_invalid")
            cfg["events"] = [e for e in EVENTS if e in ev]
        save(cfg)
    return public_state()


# ---- dispositivos ----
def subscribe(body) -> dict:
    """Alta idempotente por endpoint: `{subscription: {endpoint, keys: {p256dh, auth}}, label}`."""
    sub = body.get("subscription") if isinstance(body, dict) else None
    keys = sub.get("keys") if isinstance(sub, dict) else None
    if not isinstance(keys, dict) or not _valid_endpoint(sub.get("endpoint")):
        raise NotifyError("err.notify.subscription_invalid")
    if not _b64_len(keys.get("p256dh"), 65) or not _b64_len(keys.get("auth"), 16):
        raise NotifyError("err.notify.subscription_invalid")
    label = body.get("label", DEFAULT_LABEL)
    if label is None:
        label = DEFAULT_LABEL
    if not isinstance(label, str) or len(label.strip()) > LABEL_MAX:
        raise NotifyError("err.notify.subscription_invalid")
    label = label.strip() or DEFAULT_LABEL
    endpoint = sub["endpoint"].strip()
    with _lock:
        cfg = load()
        mine = {"endpoint": endpoint, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}, "label": label}
        found = next((s for s in cfg["subscriptions"] if s["endpoint"] == endpoint), None)
        if found:
            found.update(mine)
            sid = found["id"]
        else:
            if len(cfg["subscriptions"]) >= MAX_DEVICES:
                raise NotifyError("err.notify.too_many")
            sid = secrets.token_urlsafe(8)
            cfg["subscriptions"].append({"id": sid, **mine, "created": iso(utcnow())})
        save(cfg)
    log.info("dispositivo de avisos suscrito: %s", sid)
    return {"id": sid, **public_state()}


def unsubscribe(sid: str) -> dict:
    with _lock:
        cfg = load()
        rest = [s for s in cfg["subscriptions"] if s["id"] != sid]
        if len(rest) == len(cfg["subscriptions"]):
            raise NotifyError("err.notify.device_missing")
        cfg["subscriptions"] = rest
        save(cfg)
    log.info("dispositivo de avisos dado de baja: %s", sid)
    return public_state()


# ---- envío ----
def send_and_record(message: dict) -> dict:
    """Envía a todos los dispositivos, borra los caducados (404/410) y persiste `last_result`
    `{ok, at, sent, failed, removed, error?}`. Nunca lanza."""
    at = iso(utcnow())
    with _lock:
        subs = load()["subscriptions"]
    payload = {k: message.get(k) for k in ("title", "body", "tag", "event", "game")}
    urgency = "high" if message.get("failure") else "normal"
    sent = failed = 0
    gone, error = [], None
    for s in subs:
        r = webpush.send(s, payload, urgency, s["id"])
        if r["ok"]:
            sent += 1
        elif r.get("gone"):
            gone.append(s["id"])
        else:
            failed += 1
            error = error or r
    res = {"ok": sent > 0 and failed == 0, "at": at, "sent": sent, "failed": failed, "removed": len(gone)}
    if not subs:
        res["error"] = {"type": "no_devices"}
    elif error:
        res["error"] = {k: error[k] for k in ("status", "type") if k in error}
    elif gone and not sent:
        res["error"] = {"type": "gone"}
    with _lock:
        cfg = load()  # recarga: `notify_entry` o la UI pueden haber cambiado ajustes mientras se enviaba
        if gone:
            cfg["subscriptions"] = [s for s in cfg["subscriptions"] if s["id"] not in gone]
        cfg["last_result"] = res
        try:
            save(cfg)
        except OSError as e:
            log.warning(redact(f"no se pudo guardar el resultado del aviso: {type(e).__name__}"))
    return res


def _run_safe(sender: Callable[[dict], object], message: dict) -> None:
    try:
        sender(message)
    except Exception as e:
        log.warning(redact(f"fallo inesperado al avisar: {type(e).__name__}"))


def dispatch(message: dict, sender: Optional[Callable[[dict], object]] = None) -> threading.Thread:
    """Envía en un hilo daemon (la sincronización no espera a la red). `sender` solo lo inyectan los tests."""
    t = threading.Thread(target=_run_safe, args=(sender or send_and_record, message), daemon=True)
    t.start()
    return t


def test_message() -> dict:
    title, text = texts.test_message(settings.default_lang())
    return {"title": title, "body": text, "tag": GENERIC_TAG, "event": "test", "game": None, "failure": False}


# ---- qué avisar ----
def _signature(result, code) -> Optional[str]:
    """None = sano (`ok`). `skipped` no llega aquí: no se ejecutó, así que no cambia el estado (ni fallo ni recuperación)."""
    return None if result == "ok" else f"{result}:{code or ''}"


def notify_entry(entry, dispatcher: Callable[[dict], object] = dispatch) -> Optional[dict]:
    """Procesa una entrada de historial: avisa solo de cambios de firma por juego (`resultado:code`) y de
    recuperaciones, en un único mensaje. Sin dispositivos suscritos no toca nada. Devuelve el mensaje enviado o None."""
    if not isinstance(entry, dict):
        return None
    with _lock:
        cfg = load()
        if not cfg["subscriptions"]:
            return None
        games = entry.get("games")
        if isinstance(games, dict) and games:
            items = [(str(k), v if isinstance(v, dict) else {"result": v}, True) for k, v in games.items()]
        else:
            items = [(GLOBAL_KEY, entry, False)]
        state, changes = dict(cfg["state"]), []
        dev = entry.get("device") if isinstance(entry.get("device"), str) and entry["device"] else None
        dev_name = entry.get("device_name") if isinstance(entry.get("device_name"), str) else None
        for gid, d, named in items:
            # un dispositivo http tiene su propio estado: si no, el ok de uno «recupera» el error de otro
            key = f"{gid}@{dev}" if dev and named else gid
            if d.get("result") == "skipped":
                continue  # no se ejecutó (ocupado, desactivado, borrado): no dice nada del estado del juego
            sig = _signature(d.get("result"), d.get("code"))
            if sig == state.get(key) and key in state:
                continue
            prev = state.get(key)
            state[key] = sig
            if sig is not None:
                event = d.get("result")
            elif prev is not None:
                event = "recovery"
            else:
                continue
            if event not in cfg["events"]:
                continue
            name = d.get("name") if named and isinstance(d.get("name"), str) and d["name"] else None
            changes.append(
                {
                    "game": name or (gid if named else "Checkpoint"),
                    "device": (dev_name or dev) if dev and named else None,
                    "key": key,
                    "event": event,
                    "code": d.get("code"),
                    "params": d.get("params") or {},
                }
            )
        if state != cfg["state"]:
            cfg["state"] = state
            save(cfg)
        if not changes:
            return None
        title, text = texts.render(changes, settings.default_lang())
        one = changes[0] if len(changes) == 1 else None
        message = {
            "title": title,
            "body": text,
            "tag": f"{one['game']}@{one['device']}" if one and one["device"] else one["game"] if one else GENERIC_TAG,
            "event": one["event"] if one else "multiple",
            "game": one["game"] if one else None,
            "code": one["code"] if one else None,
            "trigger": entry.get("trigger"),
            "failure": any(c["event"] != "recovery" for c in changes),
        }
    dispatcher(message)
    return message
