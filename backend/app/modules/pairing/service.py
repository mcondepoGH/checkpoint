"""Vinculación de dispositivos por solicitud y código (sin FastAPI).

Flujo: el dispositivo pide acceso SIN key (`create`) y recibe un código de 6 dígitos (para enseñárselo al usuario) y un
secreto de solicitud (solo lo conoce él). El usuario, con sesión, compara el código y acepta (`accept`: crea el
dispositivo `http` en config.yaml si no existe) o rechaza (`reject`). El dispositivo consulta (`status`) con su secreto
y, aceptada, recibe su key `ckd_`. La key se genera una sola vez, en la primera entrega (no antes), y se guarda en
memoria en la solicitud: si el dispositivo reintenta (su petición agotó el tiempo con un disco lento), recibe la MISMA
key mientras dure la gracia (`GRACE_S` tras la primera entrega, nunca más allá de la caducidad); luego la solicitud se
borra y la key sale de la memoria. Nunca hay más de una key ni más de un dispositivo por solicitud. Las escrituras lentas
(config, key) se hacen sin el cerrojo general.

Alternativa sin código: el usuario, con sesión, crea un token de un solo uso con el nombre del dispositivo
(`create_token`) y el equipo lo canjea (`redeem`) por su key `ckd_` (`checkpoint-client link <URL> --token <t>`).
Del token solo se guarda su sha256.

Todo vive en memoria (se pierde al reiniciar; el dispositivo vuelve a pedir). Reloj inyectable para los tests.
Nada de aquí escribe secretos, keys ni códigos en logs."""

import hashlib
import hmac
import logging
import secrets
import threading
import time
import unicodedata
from typing import Callable, Dict, List, Optional

from app.shared.config.models import (
    AGENTS,
    RESERVED_SLUGS,
    ConfigError,
    Device,
    OSES,
    name_error,
    normalize_path,
)
from app.shared.config.store import ConfigStore, InvalidConfig
from app.core.errors import ApiError
from app.shared.users import apikey

api_log = logging.getLogger("checkpoint.api")  # DEBUG: detalle por endpoint (sin secretos)

TTL_S = 600  # caducidad de una solicitud: 10 minutos
GRACE_S = 60  # tras la primera entrega, los reintentos con el secreto reciben la misma key este tiempo
MAX_PENDING = 10  # solicitudes pendientes a la vez en todo el hub
MAX_PENDING_PER_IP = 3  # ... y por IP
MAX_REQUESTS_PER_IP = 5  # solicitudes que una IP puede crear por ventana (se cuentan aunque ya no estén pendientes)
WINDOW_S = 600  # ventana del límite anterior
MAX_CODE_TRIES = 3  # códigos equivocados al aceptar antes de anular la solicitud
SECRET_BYTES = 32
_DUMMY = hashlib.sha256(b"pairing-dummy").digest()  # comparación señuelo: misma ruta con id desconocido


class _Req:
    __slots__ = (
        "id",
        "name",
        "os",
        "agent",
        "code",
        "secret_hash",
        "ip",
        "expires",
        "state",
        "device",
        "tries",
        "key",
        "deliver",
    )

    def __init__(self, id, name, os, agent, code, secret_hash, ip, expires):
        self.id, self.name, self.os, self.agent, self.code, self.secret_hash = id, name, os, agent, code, secret_hash
        self.ip, self.expires = ip, expires
        self.state = "pending"  # pending | accepting | accepted | rejected
        self.device: Optional[str] = None
        self.tries = 0
        self.key: Optional[str] = None  # solo desde la primera entrega y hasta la gracia
        self.deliver = threading.Lock()  # serializa las entregas de esta solicitud: una sola key


class _Tok:
    __slots__ = ("id", "name", "token_hash", "expires", "state")

    def __init__(self, id, name, token_hash, expires):
        self.id, self.name, self.token_hash, self.expires = id, name, token_hash, expires
        self.state = "pending"  # pending | redeeming | linked


def id_prefix(name: str) -> str:
    """Prefijo legible del id (igual que `idPrefix` de `frontend/.../draft.js`): parte ASCII del nombre, minúsculas,
    `[a-z0-9_-]`, máx. 40, o `device`."""
    base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    out, prev = [], False
    for ch in base:
        if ch.isalnum() and ch.isascii() or ch in "_-":
            out.append(ch)
            prev = False
        elif not prev:
            out.append("-")
            prev = True
    return "".join(out)[:40].strip("-_") or "device"


def _hash(secret: str) -> bytes:
    return hashlib.sha256(secret.encode()).digest()


class PairingService:
    def __init__(self, store: ConfigStore, cfg: Callable, user: str, clock: Callable[[], float] = time.time):
        self._store, self._cfg, self._user, self._clock = store, cfg, user, clock
        self._lock = threading.Lock()
        self._reqs: Dict[str, _Req] = {}
        self._hits: Dict[str, List[float]] = {}  # ip -> instantes de sus solicitudes recientes
        self._toks: Dict[str, _Tok] = {}

    # ---- mantenimiento ----
    def purge(self):
        """Quita las caducadas y poda el contador por IP. Lo llama el scheduler y cada operación."""
        with self._lock:
            self._purge()

    def _purge(self):
        now = self._clock()
        for k in [k for k, r in self._reqs.items() if r.expires <= now]:
            del self._reqs[k]
        # un token caducado sigue consultable (`expired`) otro TTL para que la web lo vea; luego se olvida
        for k in [k for k, t in self._toks.items() if t.expires + TTL_S <= now]:
            del self._toks[k]
        for ip in list(self._hits):
            self._hits[ip] = [t for t in self._hits[ip] if t + WINDOW_S > now]
            if not self._hits[ip]:
                del self._hits[ip]

    def count(self) -> int:
        with self._lock:
            self._purge()
            return len(self._reqs)

    # ---- dispositivo (público) ----
    def create(self, name, os_, agent, ip: str) -> dict:
        err = name_error(name)
        if err:
            raise ApiError(400, "err.pairing.name_invalid", cause=err)
        self._check_os_agent(os_, agent)
        with self._lock:
            self._purge()
            now = self._clock()
            hits = self._hits.get(ip, [])
            if len(hits) >= MAX_REQUESTS_PER_IP:
                wait = max(1, int(hits[0] + WINDOW_S - now + 0.999))
                raise ApiError(429, "err.pairing.too_many_requests", headers={"Retry-After": str(wait)}, seconds=wait)
            mine = sum(1 for r in self._reqs.values() if r.ip == ip and r.state == "pending")
            if mine >= MAX_PENDING_PER_IP:
                raise ApiError(429, "err.pairing.too_many_pending")
            pending = [r for r in self._reqs.values() if r.state == "pending"]
            if len(pending) >= MAX_PENDING:
                wait = max(1, int(min(r.expires for r in pending) - now + 0.999))
                raise ApiError(503, "err.pairing.busy", headers={"Retry-After": str(wait)}, seconds=wait)
            used = {r.code for r in pending}
            while True:
                code = f"{secrets.randbelow(1_000_000):06d}"
                if code not in used:
                    break
            rid = secrets.token_urlsafe(12)
            secret = secrets.token_urlsafe(SECRET_BYTES)
            self._reqs[rid] = _Req(rid, name, os_, agent, code, _hash(secret), ip, now + TTL_S)
            self._hits[ip] = hits + [now]
        api_log.debug("pairing: solicitud %s creada ip=%s", rid, ip)
        return {"id": rid, "code": code, "secret": secret, "expires_in": TTL_S}

    @staticmethod
    def _check_os_agent(os_, agent):
        if os_ not in OSES or not isinstance(os_, str):
            raise ApiError(400, "err.pairing.os_invalid", options=", ".join(OSES))
        # `agent` es opcional (los clientes antiguos no lo envían); si viene, ha de ser uno conocido
        if agent is not None and (not isinstance(agent, str) or agent not in AGENTS):
            raise ApiError(400, "err.pairing.agent_invalid", options=", ".join(AGENTS))

    def redeem(self, token: Optional[str], os_, agent) -> Optional[dict]:
        """Canjea un token de un solo uso: crea o reutiliza el dispositivo `http` con el nombre fijado en la web y
        devuelve su key `ckd_`. None si el token no vale (inexistente, usado, caducado o revocado: el llamador responde
        un 404 uniforme y cuenta el fallo)."""
        self._check_os_agent(os_, agent)
        given = _hash(token if isinstance(token, str) else "")
        with self._lock:
            self._purge()
            now = self._clock()
            t = next((t for t in self._toks.values() if hmac.compare_digest(given, t.token_hash)), None)
            if t is None or t.state != "pending" or t.expires <= now:
                return None
            device, created = self._ensure_device(t.name, os_, agent)  # 409/422 sin gastar el token
            t.state = "redeeming"  # reservado: otro canje no lo ve y la web lo sigue viendo pending
        try:
            key = apikey.device_create(self._user, device)  # regenera si había: la anterior deja de valer aquí
        except BaseException:
            with self._lock:
                t.state = "pending"  # sin key no se gasta el token
            raise
        with self._lock:
            t.state = "linked"  # solo con la key ya creada: la web recarga y la ve
        api_log.debug("pairing: token %s canjeado dispositivo=%s creado=%s", t.id, device, created)
        return {"device": device, "name": t.name, "key": key}

    def status(self, rid: str, secret: Optional[str]) -> Optional[dict]:
        """Estado de la solicitud, o None si el id o el secreto no valen (el llamador responde un 404 uniforme y cuenta
        el fallo). `accepted` genera la key en la primera consulta y la guarda; las siguientes (reintentos) devuelven
        la misma hasta `GRACE_S` después, cuando la solicitud se purga. `rejected` se entrega una vez y se borra."""
        t_lock = time.monotonic()
        with self._lock:
            api_log.debug("pairing: status espera del cerrojo %d ms", (time.monotonic() - t_lock) * 1000)
            self._purge()
            r = self._reqs.get(rid)
            given = _hash(secret if isinstance(secret, str) else "")
            ok = hmac.compare_digest(given, r.secret_hash if r else _DUMMY)
            if r is None or not ok:
                return None
            if r.state in ("pending", "accepting"):  # accepting: el usuario acaba de aceptar, aún se da de alta
                return {"status": "pending", "expires_in": max(0, int(r.expires - self._clock() + 0.999))}
            if r.state == "rejected":
                del self._reqs[rid]
                return {"status": "rejected"}
            device = r.device
        # Fuera del cerrojo general: el disco. Solo `r.deliver` evita que dos sondeos generen dos keys.
        with r.deliver:
            if r.key is None:
                t0 = time.monotonic()
                # Si el dispositivo ya no es `http`, es como si no existiera.
                t1 = time.monotonic()
                try:
                    http_ids = [i for i, d in self._cfg().devices.items() if d.http]
                except ApiError:
                    http_ids = []
                api_log.debug("pairing: status _cfg() %d ms", (time.monotonic() - t1) * 1000)
                if device not in http_ids:
                    with self._lock:
                        self._reqs.pop(rid, None)
                    return None
                key = apikey.device_create(self._user, device)  # regenera si había: la anterior deja de valer aquí
                with self._lock:
                    r.key = key
                    r.expires = min(r.expires, self._clock() + GRACE_S)  # `_purge` la borra y suelta la key
                api_log.debug(
                    "pairing: solicitud %s entregada dispositivo=%s (%d ms)",
                    rid,
                    device,
                    (time.monotonic() - t0) * 1000,
                )
            return {"status": "accepted", "device": device, "key": r.key}

    # ---- usuario (sesión) ----
    def pending(self) -> List[dict]:
        try:
            devices = self._cfg().devices
        except ApiError:
            devices = {}
        by_name = {d.name.casefold(): d for d in devices.values()}
        with self._lock:
            self._purge()
            now = self._clock()
            out = []
            for r in sorted((r for r in self._reqs.values() if r.state == "pending"), key=lambda r: r.expires):
                d = by_name.get(r.name.casefold())
                out.append(
                    {
                        "id": r.id,
                        "name": r.name,
                        "os": r.os,
                        "code": r.code,
                        "ip": r.ip,
                        "expires_in": max(0, int(r.expires - now + 0.999)),
                        "existing": "none" if d is None else ("http" if d.http else "other"),
                    }
                )
            return out

    def create_token(self, name) -> dict:
        err = name_error(name)
        if err:
            raise ApiError(400, "err.pairing.name_invalid", cause=err)
        with self._lock:
            self._purge()
            now = self._clock()
            live = [t for t in self._toks.values() if t.expires > now]
            if len(live) >= MAX_PENDING:
                wait = max(1, int(min(t.expires for t in live) - now + 0.999))
                raise ApiError(503, "err.pairing.busy", headers={"Retry-After": str(wait)}, seconds=wait)
            tid = secrets.token_urlsafe(12)
            token = secrets.token_urlsafe(SECRET_BYTES)
            self._toks[tid] = _Tok(tid, name, _hash(token), now + TTL_S)
        api_log.debug("pairing: token %s creado", tid)
        return {"id": tid, "token": token, "expires_in": TTL_S}

    def token_status(self, tid: str) -> dict:
        with self._lock:
            self._purge()
            t = self._toks.get(tid)
            if t is None:
                raise ApiError(404, "err.pairing.request_unknown")
            left = max(0, int(t.expires - self._clock() + 0.999))
            st = "linked" if t.state == "linked" else ("pending" if left > 0 else "expired")
            return {"status": st, "name": t.name, "expires_in": left}

    def revoke_token(self, tid: str):
        with self._lock:
            if self._toks.pop(tid, None):
                api_log.debug("pairing: token %s revocado", tid)

    def _pending_req(self, rid: str) -> _Req:
        r = self._reqs.get(rid)
        if r is None:
            raise ApiError(404, "err.pairing.request_unknown")
        if r.state != "pending":
            raise ApiError(409, "err.pairing.not_pending")
        return r

    def reject(self, rid: str) -> dict:
        with self._lock:
            self._purge()
            self._pending_req(rid).state = "rejected"
        api_log.debug("pairing: solicitud %s rechazada", rid)
        return {"id": rid, "rejected": True}

    def accept(self, rid: str, code) -> dict:
        t_lock = time.monotonic()
        with self._lock:
            api_log.debug("pairing: accept espera del cerrojo %d ms", (time.monotonic() - t_lock) * 1000)
            self._purge()
            r = self._pending_req(rid)
            if not (isinstance(code, str) and hmac.compare_digest(code.encode(), r.code.encode())):
                r.tries += 1
                left = max(0, MAX_CODE_TRIES - r.tries)
                if left == 0:
                    r.state = "rejected"  # demasiados intentos: la solicitud queda anulada
                raise ApiError(400, "err.pairing.code_mismatch", remaining=left)
            r.state = "accepting"  # reservada: nadie más la acepta ni la rechaza mientras se escribe la config
        t0 = time.monotonic()
        try:
            device, created = self._ensure_device(r.name, r.os, r.agent)  # escritura lenta: sin el cerrojo general
        except BaseException:
            with self._lock:
                r.state = "pending"  # sin dispositivo no se gasta la solicitud
            raise
        with self._lock:
            if self._reqs.get(rid) is not r:
                # Caducó o desapareció durante la escritura: no se promete nada sobre una solicitud muerta. Un
                # dispositivo recién creado queda sin key; no se deshace (ver README del módulo/informe): editar la
                # config aquí chocaría con ediciones del usuario y el dispositivo vacío se reutiliza al vincular.
                raise ApiError(404, "err.pairing.request_unknown")
            r.state, r.device = "accepted", device
        api_log.debug(
            "pairing: solicitud %s aceptada dispositivo=%s creado=%s (%d ms)",
            rid,
            device,
            created,
            (time.monotonic() - t0) * 1000,
        )
        return {"id": rid, "device": device, "name": self._cfg().devices[device].name, "created": created}

    def _ensure_device(self, name: str, os_: str, agent: Optional[str]):
        """(id, creado). Reutiliza un dispositivo `http` con ese nombre; uno no-http con ese nombre es 409.
        El alta pasa por `ConfigStore.update` (versión base, validación completa, copia de seguridad, YAML con
        comentarios), igual que `PUT /api/config`; si el fichero cambia a mitad, reintenta."""
        box: dict = {}

        def mutate(snap_cfg):
            for did, d in snap_cfg.devices.items():
                if d.name.casefold() == name.casefold():
                    if not d.http:
                        raise ApiError(409, "err.pairing.device_not_http", name=name)
                    box["did"], box["created"] = did, False
                    new_os = os_ if d.os != os_ and self._paths_fit_os(snap_cfg, did, os_) else None
                    new_agent = agent if agent is not None and d.agent != agent else None
                    if not (new_os or new_agent):
                        return None
                    data = snap_cfg.model_dump(exclude_none=True)
                    if new_os:
                        data["devices"][did]["os"] = new_os
                    if new_agent:
                        data["devices"][did]["agent"] = new_agent
                    return data
            did = box["did"] = self._new_id(snap_cfg, name)
            box["created"] = True
            data = snap_cfg.model_dump(exclude_none=True)
            data.setdefault("devices", {})[did] = Device(name=name, http=True, os=os_, agent=agent).model_dump(
                exclude_none=True
            )
            return data

        self._store.update(mutate, InvalidConfig)
        return box["did"], box["created"]

    @staticmethod
    def _paths_fit_os(cfg, did: str, os_name: str) -> bool:
        """True si todas las rutas de juegos de ese dispositivo siguen siendo válidas con `os_name`.
        Si no, el `os` no se cambia: la config quedaría inválida (o con rutas reinterpretadas)."""
        try:
            for g in cfg.games.values():
                if did in g.paths:
                    normalize_path(os_name, g.paths[did])
        except ConfigError:
            return False
        return True

    @staticmethod
    def _new_id(cfg, name: str) -> str:
        taken = {i.casefold() for i in cfg.devices} | set(RESERVED_SLUGS)
        while True:
            did = f"{id_prefix(name)}-{secrets.token_hex(4)}"
            if did.casefold() not in taken:
                return did
