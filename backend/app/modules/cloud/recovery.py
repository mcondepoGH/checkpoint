"""«Recuperar de la nube»: baja las copias de un hub que faltan en este, como versiones.

Reglas que no se pueden romper: no borra ni sustituye nada en local, no toca `hub/`, no cambia nada en la nube y repetirla
no duplica copias. La descarga y la extracción van a `cloud/recovery/`; el lock del juego solo se tiene para comprobar que
el sitio sigue libre y mover ahí la copia ya entera (cediéndolo a quien lo pida). Mientras dura no se poda (`pause`)."""

import logging
import os
import re
import shutil
import threading
import time
import uuid
from contextlib import nullcontext, suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cached_property, partial
from pathlib import Path
from typing import Callable, Iterable, Optional, TypeVar

from app.core import settings as core
from app.shared.cloud import archive, devices, index, pause, queue, registry, settings
from app.shared.cloud.client import CloudClient, CloudError, Connection
from app.shared.cloud.worker import FREE_MARGIN, STOP_WAIT, _describe, _hub_signature, _is_real_dir, _subdirs
from app.shared.config.models import Config
from app.shared.sync import locking, trash
from app.shared.sync.versions import VERSION_RE, _version_key, cloud_keys, has_files
from app.shared.time import iso_z

log = logging.getLogger("checkpoint.sync")

MAX_INDEX = 4 << 20  # bytes
RETRY = 1.0  # s entre intentos con el lock del juego ocupado
LOCK_WAIT = 300.0  # s que se espera a ese lock al recuperar
PLAN_WAIT = 2.0  # s que se le espera para ver qué falta
_IDLE = {"state": "idle", "done": 0, "total": 0, "damaged": 0, "error": None}
T = TypeVar("T")


class _Stopped(Exception):
    """El hub se está parando."""


@dataclass(frozen=True)
class _Copy:
    key: str  # relativa a `<hub>/`
    game: str
    version: str  # la partida actual se recupera como una versión con la fecha en que se subió
    source: str
    size: int
    current: bool


@dataclass(frozen=True)
class _Job:
    copy: _Copy
    target: str  # juego de este hub


def _invalid() -> CloudError:
    return CloudError("err.cloud.body_invalid")


def _copy(rel: str, size: int, modified: Optional[datetime]) -> Optional[_Copy]:
    """La copia de esa clave; None si no lo es o si este sistema no admite su nombre."""
    if not registry.is_copy(rel):
        return None
    kind, game, *rest = rel.removesuffix(".zip").split("/")
    if rest:
        version, source = rest
    else:
        when = modified or datetime.fromtimestamp(0, timezone.utc)
        version, source = when.astimezone().strftime("%Y-%m-%d_%H%M%S"), "hub"
    try:
        archive._check_path(source)
    except archive.ArchiveError:
        return None
    return _Copy(rel, game, version, source, size, kind == "current")


def _count(copies: Iterable[_Copy]) -> dict:
    sizes = [c.size for c in copies]
    return {"count": len(sizes), "size": sum(sizes)}


def _remove_empty(folder: Path) -> bool:
    """Quita una carpeta sin ficheros. False, sin tocarla, si tiene algo; o si no se puede."""

    def fail(e: OSError) -> None:
        raise e

    if not _is_real_dir(folder):
        return False
    try:
        tree = list(os.walk(folder, topdown=False, onerror=fail))
        if any(files or not all(_is_real_dir(Path(sub, d)) for d in dirs) for sub, dirs, files in tree):
            return False
        for sub, _, _ in tree:
            os.rmdir(sub)
    except OSError:
        return False
    return True


class _Digests:
    """Huellas del contenido de las carpetas de partidas, recordadas mientras no cambien."""

    def __init__(self):
        self._known: "dict[Path, tuple[str, str]]" = {}

    def of(self, folder: Path, check: Callable[[], None]) -> str:
        sig = _hub_signature(folder, check) if _is_real_dir(folder) else None
        if not sig:
            return ""
        known = self._known.get(folder)
        if not known or known[0] != sig:
            known = self._known[folder] = (sig, archive.digest(folder, check))
        return known[1]


class _Local:
    """Lo que hay en este hub, visto desde las copias de otro (o del mismo)."""

    def __init__(self, data: Path, s: settings.CloudSettings, client: CloudClient, hub: str, digests: _Digests):
        self._data, self._target, self._client, self._hub, self._digests = data, s.target, client, hub, digests
        self._own = hub == s.hub_id
        self._versions: "dict[str, set[str]]" = {}
        self._folders: "dict[str, set[Optional[str]]]" = {}
        self._remote: "dict[str, Optional[str]]" = {}

    def _hold(self, game: str, fn: Callable[[Callable[[], None]], T]) -> T:
        """`fn` con el lock del juego. LockBusy si no se libera pronto."""
        end = time.monotonic() + PLAN_WAIT
        while True:
            try:
                with locking.yielding(self._data / "locks" / f"{game}.lock") as check:
                    return fn(check)
            except locking.LockBusy:
                if time.monotonic() > end:
                    raise
                time.sleep(0.05)

    def versions(self, game: str) -> "set[str]":
        """Claves de las versiones de `game` que hay en local."""
        if game not in self._versions:
            root = self._data / "versions" / game

            def look(_check) -> "set[str]":
                found = [d for d in _subdirs(root) if VERSION_RE.match(d.name)]
                return {k for d in found for k in cloud_keys(game, d.name, d)}

            keys: "set[str]" = set()
            if root.is_dir():
                try:
                    keys = self._hold(game, look)
                except locking.LockBusy:
                    keys = look(None)  # solo se miran nombres; al recuperar se vuelve a comprobar con el lock
            self._versions[game] = keys
        return self._versions[game]

    @cached_property
    def _deleted(self) -> "set[str]":
        """Copias de este hub quitadas a propósito: las de la papelera y las que esperan a borrarse de la nube."""
        with trash.lock:
            keys = {k for e in trash.entries(self._data) for k in trash.copies_in(e, trash.read_manifest(e))}
            return keys | {d.key for d in queue.deletions(self._data) if d.target == self._target}

    @cached_property
    def _uploaded(self) -> "dict[str, dict]":
        reg = registry.load(self._data, self._target)
        return reg.copies if reg else {}

    def _known(self, c: _Copy) -> bool:
        """¿Es una copia de este hub que está en su sitio de siempre o que se quitó a propósito?"""
        if not self._own:
            return False
        if c.key in self._deleted:
            return True
        if not c.current:
            return c.key in self.versions(c.game)
        return "hash" in self._uploaded.get(c.key, {}) and has_files(self._data / "hub" / c.game)

    def missing(self, c: _Copy, target: Optional[str]) -> bool:
        """¿Falta en `target`? Sin él, en un juego que no tuviera ninguna copia."""
        if self._known(c):
            return False
        if target is None:
            return True
        if not c.current:
            return queue.version_key(target, c.version, c.source) not in self.versions(target)
        same = [self._data / f.removesuffix(".zip") for f in self.versions(target) if _is_stamp(f, c.version)]
        if not same and not has_files(self._data / "hub" / target):
            return True
        digest = self._digest(c)
        if digest is None:  # no se sabe qué contiene sin bajarla
            return not same
        return digest not in self._contents(target, c.version, same)

    def _digest(self, c: _Copy) -> Optional[str]:
        if c.key not in self._remote:
            found = self._client.stat(f"{self._hub}/{c.key}")
            self._remote[c.key] = found.digest if found else None
        return self._remote[c.key]

    def recovered(self, copies: "list[_Copy]", target: str) -> bool:
        """¿Son de `target` estas copias, que ya no le faltan? Dos juegos sincronizados a la vez tienen versiones con el
        mismo nombre: hace falta que coincida el contenido de todas. Si no se puede saber, no."""
        for c in copies:
            digest = self._digest(c)
            if not digest:
                return False
            if c.current:
                continue  # `missing` ya la ha comparado
            folder = self._data / "versions" / target / c.version / c.source
            try:
                if self._hold(target, partial(self._digests.of, folder)) != digest:
                    return False
            except (locking.LockBusy, OSError):
                return False
        return bool(copies)

    def _contents(self, target: str, version: str, same: "list[Path]") -> "set[Optional[str]]":
        """Huellas de la partida actual de `target` y de esas versiones."""
        name = f"{target}/{version}"
        if name not in self._folders:
            folders = [self._data / "hub" / target, *same]
            try:
                self._folders[name] = self._hold(target, lambda check: {self._digests.of(f, check) for f in folders})
            except (locking.LockBusy, OSError):
                return set()  # al recuperar se vuelve a comprobar, con más paciencia
        return self._folders[name]


def _is_stamp(key: str, version: str) -> bool:
    """¿Es la clave de una partida del hub guardada con ese nombre de versión, con o sin sufijo?"""
    return bool(re.search(f"/{re.escape(version)}(-[0-9]+)?/hub\\.zip\\Z", key))


class _Source:
    """Las copias de un hub de la nube y con qué juegos de este se corresponden."""

    def __init__(
        self, cfg: Config, client: CloudClient, hub: str, copies: "list[_Copy]", local: _Local, has_index: bool
    ):
        self._local, self._cfg = local, cfg
        self.games: "dict[str, list[_Copy]]" = {}
        for c in copies:
            self.games.setdefault(c.game, []).append(c)
        self.index = None
        if has_index:
            try:
                self.index = index.parse(client.read(f"{hub}/{index.FILE}", MAX_INDEX))
            except CloudError as e:
                if e.params.get("reason") not in ("TooLarge", "NoSuchKey"):
                    raise
        self._described = self.index["games"] if self.index else {}
        self.direct = {g for g in self.games if g in cfg.games and not self._differs(g)}

    def _appid(self, game: str) -> Optional[int]:
        return self._described.get(game, {}).get("steam_appid")

    def _differs(self, game: str) -> bool:
        there, here = self._appid(game), self._cfg.games[game].steam_appid
        return bool(there and here and there != here)

    def _proposal(self, game: str) -> Optional[str]:
        appid = self._appid(game)
        # La configuración no admite dos juegos con el mismo appid
        return next((g for g, v in self._cfg.games.items() if appid and v.steam_appid == appid), None)

    def _missing(self, game: str, target: Optional[str]) -> "list[_Copy]":
        return [c for c in self.games[game] if self._local.missing(c, target)]

    def jobs(self, matched: "dict[str, str]") -> "list[_Job]":
        """Lo que falta, de lo más nuevo a lo más antiguo: si no cabe todo, queda lo más útil. Con el mismo nombre, las
        versiones van antes que la partida actual, que puede tomar otro."""
        found = {}
        for game, target in {**{g: g for g in sorted(self.direct)}, **matched}.items():
            for c in self._missing(game, target):
                found.setdefault((target, c.version, c.source, c.key if c.current else ""), _Job(c, target))
        return sorted(found.values(), key=lambda j: (_version_key(j.copy.version), not j.copy.current), reverse=True)

    def unmatched(self) -> "list[dict]":
        out = []
        for game in sorted(self.games.keys() - self.direct):
            lost = self._missing(game, None)
            total = _count(lost)
            if not total["count"]:
                continue
            targets = {t: _count(self._missing(game, t)) for t in self._cfg.games}
            if any(not n["count"] and self._local.recovered(lost, t) for t, n in targets.items()):
                continue
            out.append(
                {
                    "id": game,
                    "name": self._described.get(game, {}).get("name", game),
                    "proposal": self._proposal(game),
                    **total,
                    "targets": {t: n for t, n in targets.items() if n != total},
                }
            )
        return out

    def names(self, matched: "dict[str, str]") -> "dict[str, set[str]]":
        """{juego de este hub: versiones que tiene en la nube}: la partida actual no puede quitarles el nombre."""
        out: "dict[str, set[str]]" = {}
        for game, target in {**{g: g for g in self.direct}, **matched}.items():
            out.setdefault(target, set()).update(c.version for c in self.games[game] if not c.current)
        return out


class Recovery:
    """Una recuperación a la vez, en un hilo propio. `cfg`: la configuración vigente en cada momento."""

    def __init__(self, cfg: Callable[[], Config]):
        self._cfg = cfg
        self._lock = threading.Lock()  # protege el estado y el hilo
        self._state = dict(_IDLE)
        self._thread: Optional[threading.Thread] = None
        self._stopping = threading.Event()
        self._digests = _Digests()

    @property
    def _data(self) -> Path:
        return Path(core.DATA_DIR)

    @property
    def _tmp(self) -> Path:
        return self._data / "cloud" / "recovery"

    def start(self) -> None:
        self._stopping.clear()
        with suppress(locking.LockBusy, OSError):
            if self._tmp.exists():  # de un proceso que murió
                release = pause.take(self._data)
                self._purge()
                release()

    def stop(self) -> None:
        """Se corta entre copias, o a media descarga. No impide salir al proceso."""
        self._stopping.set()
        with self._lock:
            thread = self._thread
        if thread:
            thread.join(STOP_WAIT)

    def state(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _purge(self) -> None:
        shutil.rmtree(self._tmp, ignore_errors=True)

    # --- plan ---

    @staticmethod
    def _connect() -> "tuple[settings.CloudSettings, CloudClient]":
        s = settings.load()
        if not s.configured:
            raise CloudError("err.cloud.not_configured")
        return s, CloudClient(Connection(s.endpoint, s.region, s.bucket, s.access_key or "", s.secret_key or ""))

    def _source(
        self, cfg: Config, s: settings.CloudSettings, client: CloudClient, hub: str, copies: "list[_Copy]", listed: bool
    ) -> _Source:
        return _Source(cfg, client, hub, copies, _Local(self._data, s, client, hub, self._digests), listed)

    @staticmethod
    def _listing(client: CloudClient, hub: str) -> "tuple[list[_Copy], Optional[datetime], bool]":
        """Copias de un hub, la fecha de la última y si tiene índice."""
        copies, dates, has_index = [], [], False
        for o in client.list(f"{hub}/"):
            rel = o.key.removeprefix(f"{hub}/")
            has_index = has_index or rel == index.FILE
            c = _copy(rel, o.size, o.modified)
            if c:
                copies.append(c)
                if o.modified:
                    dates.append(o.modified)
        return copies, max(dates, default=None), has_index

    def plan(self, cfg: Config, wanted: Optional[str] = None) -> dict:
        """Qué hubs tienen copias y qué se recuperaría de `wanted` (o del que toque). Solo lee."""
        s, client = self._connect()
        found = {hub: self._listing(client, hub) for hub in client.hubs()}
        found = {hub: listing for hub, listing in found.items() if listing[0]}
        if wanted is not None and wanted not in found:
            raise _invalid()
        oldest = datetime.fromtimestamp(0, timezone.utc)
        order = sorted(found, key=lambda h: (h == s.hub_id, found[h][1] or oldest), reverse=True)
        if not order:
            return {"hub": None, "hubs": [], **_count([]), "unmatched": []}
        hub = wanted or order[0]
        copies, _, has_index = found[hub]
        source = self._source(cfg, s, client, hub, copies, has_index)
        return {
            "hub": hub,
            "hubs": [
                {"id": h, "current": h == s.hub_id, "last_upload": iso_z(last) if (last := found[h][1]) else None}
                for h in order
            ],
            **_count(j.copy for j in source.jobs({})),
            "unmatched": source.unmatched(),
        }

    # --- recuperar ---

    def run(self, cfg: Config, body: dict) -> None:
        """Comprueba la petición (`hub` y `games`: {juego de la nube: juego de este hub}) y empieza en segundo plano."""
        hub, games = body.get("hub"), body.get("games")
        if not isinstance(hub, str) or not isinstance(games, dict):
            raise _invalid()
        s, client = self._connect()
        try:
            release = pause.take(self._data)
        except locking.LockBusy:
            raise CloudError("err.cloud.recover_busy") from None
        try:
            if hub not in client.hubs():
                raise _invalid()
            copies, _, has_index = self._listing(client, hub)
            if not copies:
                raise _invalid()
            source = self._source(cfg, s, client, hub, copies, has_index)
            for game, target in games.items():
                valid = game in source.games and isinstance(target, str) and target in cfg.games
                if not valid or (game in source.direct and game != target):
                    raise _invalid()
            jobs = source.jobs(games)
            total = sum(j.copy.size for j in jobs)
            if jobs and shutil.disk_usage(self._data).free < total + FREE_MARGIN:
                raise CloudError("err.cloud.recover_no_space")
            names = source.names(games)
            for key in _uploaded_versions(self._data, s):
                names.setdefault(key[1], set()).add(key[2])
            self._remember(cfg, source, jobs)
            thread = threading.Thread(
                target=self._work, args=(client, hub, jobs, names, release), name="cloud-recovery", daemon=True
            )
            with self._lock:
                before = self._state
                self._state = {**_IDLE, "state": "running", "total": len(jobs)}
                self._thread = thread
            try:
                thread.start()
            except BaseException:
                with self._lock:
                    self._state = before
                raise
        except BaseException:
            release()
            raise

    def _remember(self, cfg: Config, source: _Source, jobs: "list[_Job]") -> None:
        """Guarda cómo se llaman los dispositivos de lo que se va a recuperar que aquí no se conocen."""
        known = source.index["devices"] if source.index else {}
        wanted = {j.copy.source for j in jobs} & known.keys() - cfg.devices.keys() - {"hub"}
        try:
            devices.remember(self._data, {d: known[d]["name"] for d in wanted})
        except OSError as e:
            log.warning("nube: no se han podido guardar los nombres de los dispositivos (%s)", type(e).__name__)

    def _add(self, **changes: int) -> None:
        with self._lock:
            for name, n in changes.items():
                self._state[name] += n

    def _work(self, client: CloudClient, hub: str, jobs: "list[_Job]", names, release: Callable[[], None]) -> None:
        end = {"state": "done", "error": None}
        left = [j.target for j in jobs]
        changed: "set[str]" = set()
        log.info("nube: empieza la recuperación de %d copias", len(jobs))
        try:
            self._purge()
            for job in jobs:
                try:
                    if self._recover(client, hub, job, names.get(job.target, set())):
                        self._add(done=1)
                        changed.add(job.target)
                    else:
                        self._add(total=-1)
                except archive.NoSpaceError:
                    raise CloudError("err.cloud.recover_no_space") from None
                except archive.ArchiveError as e:
                    log.warning("nube: una copia está dañada y no se recupera (%s)", e)
                    self._add(damaged=1)
                left.remove(job.target)
                if job.target in changed and job.target not in left:
                    queue.mark(self._data, job.target)
                    changed.discard(job.target)
            if self._state["damaged"]:
                end = {"state": "error", "error": {"code": "err.cloud.recover_damaged", "params": {}}}
        except _Stopped:
            end = {"state": "idle", "error": None}
        except Exception as e:
            if isinstance(e, OSError) and e.errno in archive.FULL:
                e = CloudError("err.cloud.recover_no_space")
            code, params = _describe(e)
            log.warning("nube: la recuperación se para: %s %s", code, params.get("reason", ""))
            end = {"state": "error", "error": {"code": code, "params": params}}
        finally:
            queue.mark(self._data, *changed)
            self._purge()
            with self._lock:  # otra petición que se cuele no puede cambiar el estado antes que esta
                release()
                self._state.update(end)
                self._thread = None
                log.info("nube: recuperación terminada, %d de %d copias", self._state["done"], self._state["total"])

    def _check(self) -> None:
        if self._stopping.is_set():
            raise _Stopped()

    def _recover(self, client: CloudClient, hub: str, job: _Job, taken: "set[str]") -> bool:
        """Baja una copia y la deja en su sitio. False si ya no hace falta."""
        self._check()
        key = f"{hub}/{job.copy.key}"
        remote = client.stat(key)
        if remote is None:
            return False  # se ha borrado de la nube entretanto
        tmp = self._tmp / uuid.uuid4().hex
        tmp.mkdir(parents=True)
        try:
            if shutil.disk_usage(tmp).free < 2 * remote.size + FREE_MARGIN:
                raise CloudError("err.cloud.recover_no_space")
            packed = tmp / "copy.zip"
            try:
                client.download(key, packed, limit=remote.size, cancelled=self._stopping.is_set)
            except CloudError:
                self._check()
                raise
            if packed.stat().st_size != remote.size:
                raise CloudError("err.cloud.unreachable")
            staged = tmp / "copy" / job.copy.source
            archive.extract(packed, staged, margin=FREE_MARGIN)
            packed.unlink()
            digest = archive.digest(staged)
            if not digest:
                raise archive.ArchiveError("sin ficheros")
            return self._place(job, staged, digest, taken)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _place(self, job: _Job, staged: Path, digest: str, taken: "set[str]") -> bool:
        """Espera a que el juego esté libre y mueve la copia a su sitio."""
        lock = self._data / "locks" / f"{job.target}.lock"
        end = time.monotonic() + LOCK_WAIT
        while True:
            self._check()
            try:
                if job.copy.current:  # lee las partidas sin parar la papelera; dentro de `_move` ya se conocen
                    with locking.yielding(lock) as check:
                        self._have(job, digest, check)
                with trash.lock if job.copy.current else nullcontext(), locking.yielding(lock) as check:
                    return self._move(job, staged, digest, taken, check)
            except locking.LockBusy:
                if time.monotonic() > end:
                    raise
            self._stopping.wait(RETRY)

    def _have(self, job: _Job, digest: str, check: Callable[[], None]) -> bool:
        """¿Está ya esa partida en el juego, como actual o como versión de la misma fecha?"""
        base = self._data / "versions" / job.target
        same = [d / "hub" for d in _subdirs(base) if _is_stamp(f"/{d.name}/hub.zip", job.copy.version)]
        return digest in {self._digests.of(f, check) for f in (self._data / "hub" / job.target, *same)}

    def _move(self, job: _Job, staged: Path, digest: str, taken: "set[str]", check: Callable[[], None]) -> bool:
        """Con el lock del juego (y el de la papelera, si es la partida actual, que busca un nombre libre)."""
        self._check()
        if job.target not in self._cfg().games:
            return False  # se ha quitado entretanto
        base = self._data / "versions" / job.target
        name, n = job.copy.version, 0
        if job.copy.current:
            if self._have(job, digest, check):
                return False
            used = taken | trash.reserved_versions(self._data, job.target)
            while name in used or os.path.lexists(base / name):
                n += 1
                name = f"{job.copy.version}-{n}"
        folder = base / name
        if any(os.path.lexists(d) and not _is_real_dir(d) for d in (base, folder)):
            raise CloudError("err.cloud.copy_failed", reason="NotADirectory")
        target = folder / job.copy.source
        if os.path.lexists(target) and not _remove_empty(target):
            return False
        if folder.exists():
            os.rename(staged, target)
        else:  # entera de una vez: nunca se ve una versión sin contenido
            base.mkdir(parents=True, exist_ok=True)
            os.rename(staged.parent, folder)
        return True


def _uploaded_versions(data: Path, s: settings.CloudSettings) -> "list[list[str]]":
    """Versiones que este hub tiene en la nube: [«versions», juego, versión, origen]."""
    reg = registry.load(data, s.target)
    keys = [k.removesuffix(".zip").split("/") for k in (reg.copies if reg else ())]
    return [k for k in keys if k[0] == "versions"]
