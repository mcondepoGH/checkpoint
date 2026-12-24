"""Sube a la nube, en un hilo propio, cada versión guardada y la partida actual de cada juego, y borra de ella las copias
que se borran en local a propósito.

Funciona por comparación: lo que hay en `hub/` y `versions/` contra el registro de lo subido (`registry`). Las marcas de
`queue` dicen qué juegos mirar enseguida; un repaso completo al arrancar, al activar y cada hora recoge el resto.

Reglas que no se pueden romper: solo borra de la nube las versiones ocultas de la clave que acaba de reemplazar y las
copias con un aviso de borrado en `queue`, nunca por comparar (unos datos sin montar no son un borrado); nunca borra la
última copia de algo que no se ha borrado a propósito (ante la duda, sobra una copia); una partida actual desconocida se
guarda como versión antes de reemplazarla; y un fallo de la nube no llega nunca a una sincronización: mientras se copia
un juego se tiene su lock, pero se cede en cuanto otro lo pide."""

import logging
import os
import shutil
import threading
import time
import uuid
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Callable, Optional

from app.core import settings as core
from app.shared.cloud import archive, devices, index, queue, registry, settings
from app.shared.cloud.client import CloudClient, CloudError, Connection, Stored
from app.shared.config.models import Config
from app.shared.sync import locking, trash
from app.shared.sync.trash import plain_name
from app.shared.sync.versions import VERSION_RE, _version_key
from app.shared.time import iso_z, utcnow

log = logging.getLogger("checkpoint.sync")

POLL = 30  # s entre miradas a la cola, y sin tocar un juego cuyo lock se ha cedido
SWEEP = 3600  # s entre repasos completos
RETRY_FIRST, RETRY_MAX = 60, 3600  # s
STOP_WAIT = 3  # s que se espera al hilo al parar
DELETES = "delete/"  # delante de la clave, en los fallos al borrar
FREE_MARGIN = 100 << 20  # bytes que deben quedar libres además de la copia y su zip
# Fallos que afectan a todo: seguir con otra copia daría lo mismo
_GENERAL = {
    f"err.cloud.{c}" for c in "bad_keys no_bucket forbidden unreachable no_space https_only invalid_address".split()
}


@dataclass(frozen=True)
class _Item:
    key: str  # relativa a `<hub>/`
    game: str
    path: Path
    version: str = ""  # vacía: la partida actual


@dataclass
class _Failure:
    code: str
    params: dict
    attempts: int
    at: float  # no se reintenta antes


def _subdirs(root: Path) -> "list[Path]":
    try:
        with os.scandir(root) as entries:
            return [
                Path(e.path)
                for e in entries
                if plain_name(e.name) and not e.is_junction() and e.is_dir(follow_symlinks=False)
            ]
    except FileNotFoundError:
        return []


def _is_real_dir(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink() and not path.is_junction()


def _wait(attempts: int) -> int:
    return min(RETRY_FIRST * 2 ** min(attempts - 1, 10), RETRY_MAX)


def _describe(e: Exception) -> "tuple[str, dict]":
    """Código y parámetros de un fallo. Lo que no viene del servicio es del propio hub."""
    if isinstance(e, CloudError):
        return e.code, e.params
    return "err.cloud.copy_failed", {"reason": type(e).__name__}


def _hub_signature(path: Path, check: Callable[[], None]) -> Optional[str]:
    """Con la fecha de cambio de la carpeta: cada sync la sustituye entera, aunque los ficheros conserven la suya."""
    sig = archive.signature(path, check)
    return sig and f"{sig}-{path.stat().st_ctime_ns}"


class CloudWorker:
    def __init__(self, cfg: Callable[[], Config], clock: Callable[[], float] = time.monotonic):
        self._cfg = cfg
        self._clock = clock
        self._event = threading.Event()
        self._lock = threading.RLock()  # protege todo lo que sigue
        self._thread: Optional[threading.Thread] = None
        self._running = False  # entre start() y stop()
        self._stopping = False
        self._epoch = 0  # sube con cada wake(): los fallos de antes ya no cuentan
        self._forget()

    def _forget(self, target: str = "") -> None:
        """Vuelve al principio, para la conexión `target`."""
        with self._lock:
            self._target = target
            self._dirty: "set[str]" = set()  # juegos por comparar
            self._plans: "dict[str, list[_Item]]" = {}  # lo que falta por subir de cada juego
            self._failed: "dict[str, _Failure]" = {}  # por clave; por juego si no se pudo ni comparar
            self._general: Optional[_Failure] = None
            self._held: "dict[str, float]" = {}  # juegos cuyo lock se ha cedido: hasta cuándo no se tocan
            self._blamed: "dict[str, int]" = {}  # fallos generales de cada clave: las que los dan van al final
            self._done = 0  # subidas desde que no quedaba nada pendiente
            self._sweep_soon()

    def _sweep_soon(self) -> None:
        self._checked = False  # ¿terminó algún repaso?
        self._next_sweep = float("-inf")

    @property
    def _data(self) -> Path:
        return Path(core.DATA_DIR)

    # --- hilo ---

    def start(self) -> None:
        with suppress(locking.LockBusy, OSError):
            if (self._data / "cloud" / "tmp").exists():
                with locking.locked(self._data / "cloud" / "worker.lock"):
                    self._purge()
        with self._lock:
            self._running, self._stopping = True, False
            self._spawn()

    def stop(self) -> None:
        """Sin esperar a una subida larga: se aborta en su siguiente trozo, y el hilo no impide salir al proceso."""
        with self._lock:
            self._running, self._stopping = False, True
            thread = self._thread
            self._event.set()
        if thread:
            thread.join(STOP_WAIT)

    def wake(self) -> None:
        """Repasa ya, sin las esperas por fallos: ha cambiado la conexión o lo ha pedido el usuario."""
        with self._lock:
            self._epoch += 1
            self._general = None
            self._failed.clear()
            self._blamed.clear()
            self._sweep_soon()
            self._event.set()
            self._spawn()

    def _spawn(self) -> None:
        if self._running and self._thread is None and settings.is_enabled():
            self._thread = threading.Thread(target=self._loop, name="cloud-worker", daemon=True)
            self._thread.start()

    def _loop(self) -> None:
        crashes = 0
        while True:
            self._event.clear()
            on, pause = True, POLL
            try:
                on = self.step()
                crashes = 0
            except Exception as e:  # nada debe matar el hilo; wake() acorta la espera
                crashes += 1
                pause = _wait(crashes)
                log.error("nube: error inesperado en la subida (%s); se reintenta en %d s", type(e).__name__, pause)
                with self._lock:
                    self._general = _Failure(*_describe(e), crashes, self._clock() + pause)
            with self._lock:
                if self._stopping or not (on or self._event.is_set()):
                    self._thread = None
                    return
            self._event.wait(pause)

    # --- estado ---

    def status(self, s: settings.CloudSettings) -> dict:
        """Estado para la API, sin tocar la red ni recorrer las partidas. «idle» es que está todo subido: antes del
        primer repaso, con avisos sin recoger o con copias aplazadas es «uploading»."""
        reg = registry.load(self._data, s.target)
        copies = reg.copies.values() if reg else ()
        out = {
            "state": "off" if s.configured else "unconfigured",
            "count": len(copies),
            "size": sum(c["size"] for c in copies),
            "last_upload": reg.last_upload if reg else None,
            "done": 0,
            "total": 0,
            "pending": 0,
            "error": None,
        }
        if not (s.configured and s.enabled):
            return out
        with self._lock:
            pending = sum(map(len, self._plans.values()))
            out.update(done=self._done, total=self._done + pending, pending=pending)
            failure = self._general
            if not failure:
                if self._todo() or self._dirty - set(self._failed) or not self._checked or queue.waiting(self._data):
                    out["state"] = "uploading"
                    return out
                failure = next(iter(self._failed.values()), None)
            out["state"] = "error" if failure else "idle"
            out["error"] = {"code": failure.code, "params": failure.params} if failure else None
        return out

    def _todo(self) -> bool:
        return any(i.key not in self._failed for plan in self._plans.values() for i in plan)

    # --- una pasada ---

    def step(self) -> bool:
        """Una pasada: recoge las marcas, repasa si toca y sube lo que falte. False si la función está apagada."""
        try:
            s = settings.load()
        except settings.SettingsError:
            return True  # `GET /api/cloud` ya da ese error; se vuelve a mirar en la siguiente
        if not (s.enabled and s.configured):
            self._forget()
            return False
        epoch = self._epoch
        try:
            with locking.locked(self._data / "cloud" / "worker.lock"):
                self._purge()
                self._pass(s, epoch)
        except locking.LockBusy:
            pass  # ya sube otro servidor con los mismos datos
        except Exception as e:
            self._failure(s, epoch, "", e)
        return True

    def _pass(self, s: settings.CloudSettings, epoch: int) -> None:
        target = s.target
        with self._lock:
            if self._target != target:
                self._forget(target)
            if not self._todo():
                self._done = 0
            waiting = self._general is not None and self._clock() < self._general.at
        reg = registry.load(self._data, target)
        if waiting:
            if reg:
                self._collect(reg)  # sin red, pero el estado cuenta lo que se va acumulando
            return
        cloud = CloudClient(Connection(s.endpoint, s.region, s.bucket, s.access_key or "", s.secret_key or ""))
        if reg is None:
            reg = self._rebuild(cloud, s, target)
        if self._collect(reg):
            for key in list(reg.stale):
                self._clean(cloud, s, reg, key)
        self._delete_pending(cloud, s, epoch, reg)  # antes de subir: puede ser lo que haga sitio
        if not self._attempt(s, epoch, index.FILE, lambda: self._send_index(cloud, s, reg)):
            return
        tried: "set[str]" = set()
        while self._current(s):
            self._collect(reg)  # entre copia y copia: la primera subida puede durar horas
            item = self._next(tried)
            if item is None:
                break
            if not self._attempt(s, epoch, item.key, partial(self._send, cloud, s, reg, item), item):
                return
            if not self._is_held(item.game):  # lo cedido se repite en esta misma pasada si dura lo bastante
                tried.add(item.key)
        with self._lock:
            if self._epoch == epoch:
                self._general = None
            if not self._plans:
                self._done = 0

    def _attempt(
        self, s: settings.CloudSettings, epoch: int, key: str, send: Callable[[], None], item: Optional[_Item] = None
    ) -> bool:
        """Hace `send` y apunta cómo ha ido. False: no tiene sentido seguir con esta pasada."""
        failed = self._failed.get(key)
        if failed and self._clock() < failed.at:
            return True
        try:
            send()
        except locking.Yielded:
            if item:
                self._hold(item.game)
            return True
        except locking.LockBusy:
            return True  # el juego se está sincronizando: en la siguiente pasada
        except Exception as e:
            return self._failure(s, epoch, key, e)
        with self._lock:
            self._failed.pop(key, None)
            self._blamed.pop(key, None)
            if item:
                self._done += 1
                self._plans[item.game].remove(item)
                if not self._plans[item.game]:
                    del self._plans[item.game]
        return True

    def _failure(self, s: settings.CloudSettings, epoch: int, key: str, e: Exception) -> bool:
        """Apunta el fallo y su espera. False si afecta a todo (sin `key`: no se llegó a ninguna copia). Uno al borrar
        afecta como mucho a los demás borrados: sin permiso para borrar se puede seguir subiendo."""
        if not self._current(s):
            return False  # parada, desactivada o con otra conexión: la subida se abortó, no falló
        code, params = _describe(e)
        common = not key or code in _GENERAL
        general = common and not key.startswith(DELETES)
        if common and not general:
            key = DELETES
        with self._lock:
            if self._epoch != epoch:
                return True
            before = self._general if general else self._failed.get(key)
            attempts = before.attempts + 1 if before else 1
            failure = _Failure(code, params, attempts, self._clock() + _wait(attempts))
            if general:
                self._general = failure
                self._blamed[key] = self._blamed.get(key, 0) + 1
            else:
                self._failed[key] = failure
        log.warning("nube: %s %s; se reintenta en %d s", code, params.get("reason", ""), _wait(attempts))
        return not common

    def _hold(self, game: str) -> None:
        with self._lock:
            self._held[game] = self._clock() + POLL

    def _is_held(self, game: str) -> bool:
        return self._clock() < self._held.get(game, float("-inf"))

    def _current(self, s: settings.CloudSettings) -> bool:
        """¿Sigue activada y con la conexión con la que empezó la pasada?"""
        if self._stopping:
            return False
        try:
            return replace(settings.load(), on_delete=s.on_delete) == s
        except settings.SettingsError:
            return False

    def _purge(self) -> None:
        shutil.rmtree(self._data / "cloud" / "tmp", ignore_errors=True)

    # --- qué falta por subir ---

    def _games(self) -> "set[str]":
        return {d.name for sub in ("hub", "versions") for d in _subdirs(self._data / sub)}

    def _collect(self, reg: registry.Registry) -> bool:
        """Compara los juegos marcados, y todos si toca repaso (entonces devuelve True)."""
        now = self._clock()
        with self._lock:  # recoger la marca y apuntar el juego es un solo paso para quien pregunte el estado
            self._dirty |= queue.take(self._data)
            sweep = now >= self._next_sweep
            if sweep:
                self._next_sweep = now + SWEEP
        if sweep:
            games = self._games()
            with self._lock:
                self._dirty |= games | set(self._plans)
        for game in sorted(self._dirty):
            failed = self._failed.get(game)
            if (failed and now < failed.at) or self._is_held(game):
                continue
            try:
                plan = self._plan(game, reg)
            except locking.Yielded:
                self._hold(game)
                continue
            except locking.LockBusy:
                continue
            except Exception as e:  # es de este juego: los demás siguen
                attempts = failed.attempts + 1 if failed else 1
                code, params = _describe(e)
                with self._lock:
                    self._failed[game] = _Failure(code, params, attempts, now + _wait(attempts))
                log.warning("nube: no se puede mirar un juego (%s)", type(e).__name__)
                continue
            with self._lock:
                self._dirty.discard(game)
                self._plans.pop(game, None)
                if plan:
                    self._plans[game] = plan
                gone = {game, queue.current_key(game)} - {i.key for i in plan}
                old = f"versions/{game}/"
                gone |= {k for k in self._failed if k.startswith(old)} - {i.key for i in plan}
                for key in gone:
                    self._failed.pop(key, None)
        with self._lock:
            # lo que falla ya está mirado: que conste el fallo. Un wake() entretanto pide otro repaso
            if self._dirty <= set(self._failed) and now < self._next_sweep:
                self._checked = True
        return sweep

    def _plan(self, game: str, reg: registry.Registry) -> "list[_Item]":
        """Copias de `game` que no constan en el registro. Solo nombres y `stat`, y con el lock del juego: en Windows,
        una carpeta que se está listando no se puede renombrar."""
        hub, versions = self._data / "hub" / game, self._data / "versions" / game
        # `.new` y `.old`: a medias de `_replace_dir`
        if not plain_name(game) or game.endswith((".new", ".old")):
            return []
        if not (_is_real_dir(hub) or _is_real_dir(versions)):
            return []
        items = []
        with locking.yielding(self._data / "locks" / f"{game}.lock") as check:
            key = queue.current_key(game)
            sig = _hub_signature(hub, check) if _is_real_dir(hub) else None
            if sig and reg.copies.get(key, {}).get("sig") != sig:
                items.append(_Item(key, game, hub))
            for vdir in _subdirs(versions) if _is_real_dir(versions) else []:
                if not VERSION_RE.match(vdir.name):
                    continue
                for src in _subdirs(vdir):
                    key = queue.version_key(game, vdir.name, src.name)
                    if not reg.has(key) and archive.signature(src, check):
                        items.append(_Item(key, game, src, vdir.name))
        return items

    def _next(self, tried: "set[str]") -> Optional[_Item]:
        """Primero las partidas actuales y luego las versiones, de la más nueva a la más antigua."""
        now = self._clock()
        with self._lock:
            items = [i for plan in self._plans.values() for i in plan if i.key not in tried]
            items = [i for i in items if not self._is_held(i.game)]
            items = [i for i in items if i.key not in self._failed or now >= self._failed[i.key].at]
            items.sort(key=lambda i: _version_key(i.version), reverse=True)
            return min(items, key=lambda i: (self._blamed.get(i.key, 0), bool(i.version)), default=None)

    # --- borrar ---

    def _delete_pending(
        self, cloud: CloudClient, s: settings.CloudSettings, epoch: int, reg: registry.Registry
    ) -> None:
        pending = queue.deletions(self._data)
        alive = {DELETES + d.key for d in pending} | ({DELETES} if pending else set())
        with self._lock:
            for key in [k for k in self._failed if k.startswith(DELETES) and k not in alive]:
                del self._failed[key]
            failed = self._failed.get(DELETES)
        if failed and self._clock() < failed.at:
            return
        for d in pending:
            if not self._current(s):
                return
            if not self._attempt(s, epoch, DELETES + d.key, partial(self._delete, cloud, s, reg, d.path)):
                return
        with self._lock:
            self._failed.pop(DELETES, None)

    def _delete(self, cloud: CloudClient, s: settings.CloudSettings, reg: registry.Registry, notice: Path) -> None:
        """Borra de la nube la copia de un aviso, lo descarta si ya no procede o lo deja para otra pasada."""
        d = queue.read_deletion(notice)  # el borrado de otra copia de esta pasada puede haberlo cambiado
        if d is None:
            return
        valid = registry.is_copy(d.key) and (not d.new or registry.is_copy(d.new)) and d.key != d.new
        # Lo pensado para otro destino no se borra en este
        if not valid or d.target != s.target or settings.load().on_delete != "delete":
            queue.drop(d)
            return
        # Lo reubicado está a salvo si consta su clave nueva: da igual que la papelera guarde otra copia con la antigua
        if self._kept(d.key, in_trash=not d.new):
            for key in filter(None, (d.key, "" if d.ready else d.new)):  # pueden tener otro contenido que en la nube
                reg.redo(key)
                self._mark_dirty(key)
            registry.save(self._data, reg)
            queue.drop(d)
            return
        others = [o for o in queue.deletions(self._data) if o.path != d.path]
        if d.new:
            if not d.ready:
                # Lo que hubiera ya en la nube con ese nombre puede ser otra copia: no vale como confirmación
                reg.redo(d.new)
                registry.save(self._data, reg)
                d = replace(d, ready=True)
                queue.rewrite(d)
                self._mark_dirty(d.new)
            if not reg.has(d.new):
                if self._lost(d, others, reg):
                    self._keep_old(reg, d)
                return
            old = cloud.stat(f"{s.hub_id}/{d.key}")
            if old and (not old.digest or old.digest != reg.copies[d.new].get("hash")):
                self._keep_old(reg, d)  # lo subido con la clave nueva no es esta copia: puede ser la única
                return
        elif any(o.key == d.key and o.new for o in others):
            queue.drop(d)  # lo que hay ahora en la nube con esa clave puede ser lo reubicado: decide su aviso
            return
        if queue.read_deletion(notice) is None:
            return  # se ha elegido conservarlas entretanto
        for o in others:  # quien esperaba a que se subiera esta copia
            if o.new != d.key:
                continue
            # La partida actual cambia de contenido: la que había en la nube pudo no ser la que se reubicó y se borra
            if d.new or not o.key.startswith("current/") or self._same(cloud, s, o.key, d.key):
                queue.rewrite(replace(o, new=d.new, ready=d.ready))
            else:
                self._keep_old(reg, o)
        # Antes de borrar: si la copia vuelve a aparecer entretanto, o el hub se para a medias, se vuelve a subir
        reg.redo(d.key)
        registry.save(self._data, reg)
        self._mark_dirty(d.key)
        cloud.delete(f"{s.hub_id}/{d.key}")
        for known in (reg.copies, reg.stale, reg.rescued):
            known.pop(d.key, None)
        registry.save(self._data, reg)
        queue.drop(d)

    @staticmethod
    def _same(cloud: CloudClient, s: settings.CloudSettings, *keys: str) -> bool:
        """¿Consta que esas copias de la nube tienen el mismo contenido?"""
        found = [cloud.stat(f"{s.hub_id}/{k}") for k in keys]
        return len({o.digest if o else "" for o in found}) == 1 and bool(found[0] and found[0].digest)

    def _keep_old(self, reg: registry.Registry, d: queue.Deletion) -> None:
        """Descarta el aviso de una copia reubicada: la antigua puede ser la única que queda. Se olvida que la subió
        este registro, para que otra partida con esa clave la guarde como versión en vez de reemplazarla."""
        reg.redo(d.key)
        registry.save(self._data, reg)
        queue.drop(d)

    def _lost(self, d: queue.Deletion, others: "list[queue.Deletion]", reg: registry.Registry) -> bool:
        """¿Ha desaparecido sin más la copia reubicada, también de donde se haya vuelto a reubicar? Entonces la antigua
        es la única que queda. Si se ha borrado a propósito no: su aviso arrastrará a este."""
        seen, todo = {d.key}, [d.new]
        while todo:
            key = todo.pop()
            if key in seen:
                continue
            seen.add(key)
            if reg.has(key) or self._kept(key):
                return False
            for o in others:
                if o.key == key:
                    if not o.new:
                        return False
                    todo.append(o.new)
        return True

    def _mark_dirty(self, key: str) -> None:
        with self._lock:
            self._dirty.add(key.removesuffix(".zip").split("/")[1])

    def _kept(self, key: str, in_trash: bool = True) -> bool:
        """¿Sigue esa copia en local o, con `in_trash`, en la papelera sin restaurar? Con los locks: mientras
        se mueve de un sitio a otro no está en ninguno. LockBusy si el juego está ocupado."""
        kind, game, *rest = key.removesuffix(".zip").split("/")
        folders = [self._data / "hub" / game, self._data / "versions" / game]
        busy = locking.yielding(self._data / "locks" / f"{game}.lock") if any(map(os.path.lexists, folders)) else None
        with trash.lock, busy or nullcontext():
            if os.path.lexists(folders[kind == "versions"].joinpath(*rest)):
                return True
            return in_trash and any(
                key in trash.copies_in(e, trash.read_manifest(e)) for e in trash.entries(self._data)
            )

    # --- subir ---

    def _rebuild(self, cloud: CloudClient, s: settings.CloudSettings, target: str) -> registry.Registry:
        prefix = f"{s.hub_id}/"
        objects = cloud.list(prefix)
        reg = registry.rebuild(target, prefix, objects)
        if any(o.key == prefix + index.FILE for o in objects):  # sabe los nombres de lo que ya no está en la config
            with self._temporary() as tmp:
                cloud.download(prefix + index.FILE, tmp / index.FILE)
                reg.index = index.parse((tmp / index.FILE).read_bytes())
        # «Subida» solo dice ya que hay algo con ese nombre. Antes de guardar, por si el hub se para entre medias
        for d in queue.deletions(self._data):
            if d.new:
                queue.rewrite(replace(d, ready=False))
        registry.save(self._data, reg)
        return reg

    @contextmanager
    def _temporary(self):
        tmp = self._data / "cloud" / "tmp" / uuid.uuid4().hex
        tmp.mkdir(parents=True)
        try:
            yield tmp
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _send_index(self, cloud: CloudClient, s: settings.CloudSettings, reg: registry.Registry) -> None:
        try:
            cfg = self._cfg()
        except RuntimeError:
            return  # config.yaml no válido: el índice que hay sigue sirviendo
        keys = [k.removesuffix(".zip").split("/") for k in reg.copies]
        sources = {k[3] for k in keys if k[0] == "versions"}
        data = index.build(cfg, reg.index, {k[1] for k in keys}, sources, devices.load(self._data))
        if data == reg.index:
            return
        with self._temporary() as tmp:
            (tmp / index.FILE).write_bytes(index.dump(data))
            version = cloud.upload(f"{s.hub_id}/{index.FILE}", tmp / index.FILE, cancelled=lambda: not self._current(s))
        if reg.index and version:
            reg.stale[index.FILE] = version
        reg.index = data
        registry.save(self._data, reg)
        self._clean(cloud, s, reg, index.FILE)

    def _snapshot(self, item: _Item, dst: Path) -> Optional[str]:
        """Copia consistente en `dst`, con el lock del juego solo mientras se copia. None si ya no está. Yielded si
        alguien lo ha necesitado: lo copiado no vale."""
        if not _is_real_dir(item.path):
            return None  # podada o borrada: no es un error
        with locking.yielding(self._data / "locks" / f"{item.game}.lock") as check:
            if not _is_real_dir(item.path):
                return None
            sig = archive.signature(item.path, check) if item.version else _hub_signature(item.path, check)
            if sig is None:
                return None
            if shutil.disk_usage(self._data).free < 2 * archive.total_size(item.path, check) + FREE_MARGIN:
                raise CloudError("err.cloud.no_local_space")
            archive.copy_tree(item.path, dst, check)
            return sig

    def _send(self, cloud: CloudClient, s: settings.CloudSettings, reg: registry.Registry, item: _Item) -> None:
        with self._temporary() as tmp:
            sig = self._snapshot(item, tmp / "copy")
            if sig is None:
                return
            packed = tmp / "copy.zip"
            digest = archive.pack(tmp / "copy", packed)
            shutil.rmtree(tmp / "copy", ignore_errors=True)
            known = reg.copies.get(item.key, {})
            if known.get("hash") == digest:  # cambiaron las fechas, no el contenido
                known["sig"] = sig
                registry.save(self._data, reg)
                return
            key = f"{s.hub_id}/{item.key}"
            remote = cloud.stat(key)
            if remote is None or remote.digest != digest:
                # Si se ha reubicado lo que había, es otra partida, aunque lo subiera este registro
                moved = any(d.key == item.key and d.new for d in queue.deletions(self._data))
                if remote and remote.etag not in (None if moved else known.get("etag"), reg.rescued.get(item.key)):
                    self._rescue(cloud, s, reg, item, remote)
                version = cloud.upload(key, packed, digest, cancelled=lambda: not self._current(s))
                if remote and version:
                    reg.stale[item.key] = version
                remote = self._verified(cloud, key, packed.stat().st_size)
                reg.last_upload = iso_z(utcnow())
        reg.copies[item.key] = {"size": remote.size, "hash": digest, "etag": remote.etag, "sig": sig}
        reg.rescued.pop(item.key, None)
        registry.save(self._data, reg)
        self._clean(cloud, s, reg, item.key)

    @staticmethod
    def _verified(cloud: CloudClient, key: str, size: int) -> Stored:
        stored = cloud.stat(key)
        if stored is None or stored.size != size:
            raise CloudError("err.cloud.copy_failed", reason="VerifyFailed")
        return stored

    def _rescue(
        self, cloud: CloudClient, s: settings.CloudSettings, reg: registry.Registry, item: _Item, remote: Stored
    ) -> None:
        """Lo que hay en la nube en esa clave no lo subió este registro: puede ser la única copia de otra partida. Se
        guarda como versión, con su fecha y un nombre libre, antes de reemplazarlo. Si no se puede, lanza."""
        folder = f"versions/{item.game}/"
        prefix = f"{s.hub_id}/{folder}"
        taken = {o.key.removeprefix(prefix).split("/")[0] for o in cloud.list(prefix)}
        taken |= {k.split("/")[2] for k in reg.copies if k.startswith(folder)}
        with trash.lock:
            taken |= trash.reserved_versions(self._data, item.game)
        now = utcnow()
        stamp = min(remote.modified or now, now).astimezone().strftime("%Y-%m-%d_%H%M%S")
        name, n = stamp, 0
        while name in taken or (self._data / folder / name).exists():
            n += 1
            name = f"{stamp}-{n}"
        source = item.path.name if item.version else "hub"
        key = queue.version_key(item.game, name, source)
        cloud.copy(f"{s.hub_id}/{item.key}", f"{s.hub_id}/{key}")
        saved = self._verified(cloud, f"{s.hub_id}/{key}", remote.size)
        reg.copies[key] = {"size": saved.size, "hash": remote.digest, "etag": saved.etag}
        reg.rescued[item.key] = remote.etag
        registry.save(self._data, reg)
        log.info("nube: la partida actual que había se ha guardado como versión antes de reemplazarla")

    def _clean(self, cloud: CloudClient, s: settings.CloudSettings, reg: registry.Registry, key: str) -> None:
        """Borra las versiones ocultas de la clave recién reemplazada. Si falla solo ocupan sitio: se repite en el
        siguiente repaso."""
        version = reg.stale.get(key)
        if not version:
            return
        try:
            cloud.drop_previous(f"{s.hub_id}/{key}", version)
        except CloudError as e:
            log.info("nube: no se han podido limpiar las versiones ocultas de una copia (%s)", e.code)
            return
        del reg.stale[key]
        registry.save(self._data, reg)
