"""Avisos por webhook: ajustes (`DATA_DIR/notifications.json`, 0600: contiene la URL, que es un secreto), envío HTTP
(solo stdlib) y lógica de qué avisar (`notify_entry`, con dedupe por juego). Ningún fallo de envío propaga excepción."""

import json
import logging
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from app.core import settings
from app.core.redact import redact
from app.core.updates import installed_version
from app.modules.notifications import texts
from app.shared.time import iso, utcnow

FILE = "notifications.json"
EVENTS = ("error", "conflict", "aborted", "partial", "recovery")
FORMATS = ("generic", "ntfy")
TIMEOUT = 5.0
GLOBAL_KEY = "_global"
DISCORD_MAX = 2000
log = logging.getLogger("checkpoint.notifications")
_lock = threading.RLock()


class NotifyError(ValueError):
    """Validación fallida: `code` es el código de error (`err.notify.*`) que devuelve la API."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# ---- URL ----
def valid_url(url) -> bool:
    if not isinstance(url, str):
        return False
    try:
        p = urllib.parse.urlsplit(url.strip())
        return p.scheme in ("http", "https") and bool(p.hostname)
    except ValueError:
        return False


def mask_url(url: str) -> str:
    """`esquema://host[:puerto]/…`: nunca la ruta, la consulta ni credenciales (suelen llevar el token)."""
    if not valid_url(url):
        return ""
    p = urllib.parse.urlsplit(url.strip())
    host = p.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    port = f":{p.port}" if p.port else ""
    return f"{p.scheme}://{host}{port}/…"


# ---- persistencia ----
def _path():
    return settings.DATA_DIR / FILE


def defaults() -> dict:
    return {
        "enabled": False,
        "url": "",
        "format": "generic",
        "events": list(EVENTS),
        "last_result": None,
        "state": {},
    }


def load() -> dict:
    cfg = defaults()
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            return cfg
    except (OSError, ValueError):
        return cfg
    if saved.get("enabled") is True:
        cfg["enabled"] = True
    if valid_url(saved.get("url")):
        cfg["url"] = saved["url"].strip()
    if saved.get("format") in FORMATS:
        cfg["format"] = saved["format"]
    if isinstance(saved.get("events"), list):
        cfg["events"] = [e for e in EVENTS if e in saved["events"]]
    if isinstance(saved.get("last_result"), dict):
        cfg["last_result"] = saved["last_result"]
    if isinstance(saved.get("state"), dict):
        cfg["state"] = {str(k): v for k, v in saved["state"].items() if v is None or isinstance(v, str)}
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


def public_state() -> dict:
    cfg = load()
    return {
        "enabled": cfg["enabled"],
        "format": cfg["format"],
        "events": cfg["events"],
        "url_set": bool(cfg["url"]),
        "url_masked": mask_url(cfg["url"]),
        "last_result": cfg["last_result"],
    }


def update(body: dict) -> dict:
    """Aplica `{enabled, format, events, url?}`. `url` ausente o "" conserva la guardada; `None` la borra."""
    with _lock:
        cfg = load()
        if "enabled" in body:
            if not isinstance(body["enabled"], bool):
                raise NotifyError("err.notify.bool_required")
            cfg["enabled"] = body["enabled"]
        if "format" in body:
            if body["format"] not in FORMATS:
                raise NotifyError("err.notify.format_invalid")
            cfg["format"] = body["format"]
        if "events" in body:
            ev = body["events"]
            if not isinstance(ev, list) or not all(isinstance(e, str) and e in EVENTS for e in ev):
                raise NotifyError("err.notify.events_invalid")
            cfg["events"] = [e for e in EVENTS if e in ev]
        if "url" in body:
            u = body["url"]
            if u is None:
                cfg["url"] = ""
            elif u != "":
                if not valid_url(u):
                    raise NotifyError("err.notify.url_invalid")
                cfg["url"] = u.strip()
        if cfg["enabled"] and not cfg["url"]:
            raise NotifyError("err.notify.url_missing")
        save(cfg)
    return public_state()


# ---- envío ----
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # la redirección sube como HTTPError (un 3xx es un fallo; el cuerpo no se reenvía a otro sitio)


def _post(req: urllib.request.Request) -> int:
    opener = urllib.request.build_opener(_NoRedirect())
    with opener.open(req, timeout=TIMEOUT) as r:
        return r.status


def _request(cfg: dict, message: dict) -> urllib.request.Request:
    title, text = str(message.get("title", "")), str(message.get("message", ""))
    headers = {"User-Agent": f"Checkpoint/{installed_version()}"}
    url = cfg["url"]
    if cfg["format"] == "ntfy":
        p = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qsl(p.query, keep_blank_values=True)
        q.append(("title", title))
        if message.get("failure"):
            q.append(("priority", "high"))
        url = urllib.parse.urlunsplit(p._replace(query=urllib.parse.urlencode(q, quote_via=urllib.parse.quote)))
        data = text.encode("utf-8")
        headers["Content-Type"] = "text/plain; charset=utf-8"
    else:
        data = json.dumps(
            {
                "title": title,
                "message": text,
                "body": text,
                "content": f"**{title}**\n{text}"[:DISCORD_MAX],
                "event": message.get("event"),
                "code": message.get("code"),
                "params": message.get("params") or {},
                "game": message.get("game"),
                "trigger": message.get("trigger"),
            },
            ensure_ascii=False,
        ).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    return urllib.request.Request(url, data=data, headers=headers, method="POST")


def _failure(err: BaseException) -> dict:
    if isinstance(err, urllib.error.HTTPError):
        return {"status": err.code}
    reason = getattr(err, "reason", None) if isinstance(err, urllib.error.URLError) else None
    return {"type": type(reason if isinstance(reason, BaseException) else err).__name__}


def send(cfg: dict, message: dict) -> dict:
    """Un único intento; devuelve `{ok, at, code?, params?}`. Nunca lanza ni deja la URL en logs."""
    at = iso(utcnow())
    if not cfg.get("url"):
        return {"ok": False, "at": at, "code": "err.notify.url_missing", "params": {}}
    try:
        status = _post(_request(cfg, message))
        if 200 <= status < 300:
            return {"ok": True, "at": at}
        params = {"status": status}
    except Exception as e:
        params = _failure(e)
    log.warning(redact(f"aviso no enviado: {params}"))
    return {"ok": False, "at": at, "code": "err.notify.send_failed", "params": params}


def send_and_record(message: dict) -> dict:
    """Envía con los ajustes guardados y persiste `last_result`."""
    with _lock:
        cfg = load()
    res = send(cfg, message)
    with _lock:
        cfg = load()  # recarga: `notify_entry` o la UI pueden haber cambiado ajustes mientras se enviaba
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
    return {"title": title, "message": text, "event": "test", "code": None, "params": {}, "game": None, "trigger": None}


# ---- qué avisar ----
def _signature(result, code) -> Optional[str]:
    """None = sano (`ok`). `skipped` no llega aquí: no se ejecutó, así que no cambia el estado (ni fallo ni recuperación)."""
    return None if result == "ok" else f"{result}:{code or ''}"


def notify_entry(entry, dispatcher: Callable[[dict], object] = dispatch) -> Optional[dict]:
    """Procesa una entrada de historial: avisa solo de cambios de firma por juego (`resultado:code`) y de
    recuperaciones, en un único mensaje. Con avisos desactivados no toca nada. Devuelve el mensaje enviado o None."""
    if not isinstance(entry, dict):
        return None
    with _lock:
        cfg = load()
        if not cfg["enabled"] or not cfg["url"]:
            return None
        games = entry.get("games")
        if isinstance(games, dict) and games:
            items = [(str(k), v if isinstance(v, dict) else {"result": v}, True) for k, v in games.items()]
        else:
            items = [(GLOBAL_KEY, entry, False)]
        state, changes = dict(cfg["state"]), []
        for key, d, named in items:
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
                    "game": name or (key if named else "Checkpoint"),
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
            "message": text,
            "event": one["event"] if one else "multiple",
            "code": one["code"] if one else None,
            "params": one["params"]
            if one
            else {"changes": [{k: c[k] for k in ("game", "event", "code")} for c in changes]},
            "game": one["game"] if one else None,
            "trigger": entry.get("trigger"),
            "failure": any(c["event"] != "recovery" for c in changes),
        }
    dispatcher(message)
    return message
