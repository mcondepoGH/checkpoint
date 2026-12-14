"""Vigilante de /proc: juegos de Lutris abiertos fuera de Steam (modo escritorio, solo biblioteca estándar, solo lectura).

En modo escritorio Steam no avisa de nada, pero el backend del plugin sigue vivo y puede mirar /proc. Un proceso es
candidato si su entorno tiene `GAME_NAME` y `WINEPREFIX` no vacíos y NO tiene `SteamAppId` numérico ni `SteamOverlayGameId`
(con alguno de los dos lo lanzó Steam y ya lo cubre su aviso; `SteamAppId=default` lo pone umu aunque no haya Steam).
Los procesos se agrupan por prefijo normalizado (`checkpoint_lutris.norm_prefix`): apertura = el prefijo aparece en un
barrido; cierre = lleva `GRACE_S` o más sin ningún proceso. Solo se leen los pids numéricos de /proc, sin recursión, y
solo se registra el nombre del juego y el prefijo (nunca el entorno). Raíz de /proc y reloj son inyectables para las pruebas.
"""

import asyncio
import os
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from checkpoint_lutris import norm_prefix

PROC_ROOT = "/proc"
INTERVAL_S = 15.0  # entre barridos
GRACE_S = 10.0  # un prefijo sin procesos durante tanto se da por cerrado
MAX_ENVIRON = 1024 * 1024  # tope de bytes leídos del entorno de un proceso
MAX_PIDS = 20000  # tope de procesos mirados por barrido

Event = Tuple[str, str, str]  # ("open" | "close", prefijo, nombre del juego)
OnEvent = Callable[[str, str, str], Awaitable[Any]]


def _noop(_m: str) -> None:
    pass


def _read_environ(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read(MAX_ENVIRON)


def _candidate(raw: bytes) -> Optional[Tuple[str, str]]:
    """(prefijo normalizado, nombre) si el entorno es el de un juego de Lutris lanzado fuera de Steam; si no, None."""
    name = prefix = None
    for item in raw.split(b"\0"):
        key, sep, val = item.partition(b"=")
        if not sep:
            continue
        if key == b"SteamOverlayGameId":
            return None
        if key == b"SteamAppId" and val.isdigit():
            return None
        if key == b"GAME_NAME":
            name = val.decode("utf-8", "replace").strip()
        elif key == b"WINEPREFIX":
            prefix = val.decode("utf-8", "replace").strip()
    if not name or not prefix:
        return None
    norm = norm_prefix(prefix)
    return (norm, name) if norm else None


class ProcWatch:
    def __init__(
        self,
        on_event: Optional[OnEvent],
        proc_root: Any = None,
        clock: Callable[[], float] = time.monotonic,
        log: Callable[[str], None] = _noop,
        interval: float = INTERVAL_S,
        grace: float = GRACE_S,
    ):
        self._on_event, self._clock, self._log = on_event, clock, log
        self._root = str(PROC_ROOT if proc_root is None else proc_root)
        self._interval, self._grace = interval, grace
        self._seen: Dict[str, Tuple[str, float]] = {}  # prefijo -> (nombre, último instante con procesos)
        self._task: Optional["asyncio.Task[None]"] = None

    def _scan(self) -> Dict[str, str]:
        found: Dict[str, str] = {}
        try:
            pids = [n for n in os.listdir(self._root) if n.isdigit()][:MAX_PIDS]
        except OSError:
            return found
        for pid in pids:
            try:
                cand = _candidate(_read_environ(os.path.join(self._root, pid, "environ")))
            except OSError:  # PermissionError, proceso desaparecido...
                continue
            if cand:
                found.setdefault(cand[0], cand[1])
        return found

    def poll(self) -> List[Event]:
        """Un barrido: eventos de apertura y de cierre desde el anterior. Síncrono (lee /proc): fuera del bucle de eventos."""
        now = self._clock()
        found = self._scan()
        events: List[Event] = []
        for prefix, name in found.items():
            if prefix not in self._seen:
                events.append(("open", prefix, name))
            self._seen[prefix] = (name, now)
        for prefix, (name, last) in list(self._seen.items()):
            if prefix not in found and now - last >= self._grace:
                del self._seen[prefix]
                events.append(("close", prefix, name))
        for kind, prefix, name in events:
            self._log(f"procwatch: {'abierto' if kind == 'open' else 'cerrado'} «{name}» ({prefix})")
        return events

    async def sweep(self) -> None:
        events = await asyncio.to_thread(self.poll)
        for kind, prefix, name in events:
            if self._on_event is None:
                continue
            try:
                await self._on_event(kind, prefix, name)
            except Exception as e:  # un fallo al tratar un evento no para el vigilante
                self._log(f"procwatch: fallo al tratar el evento ({type(e).__name__})")

    async def _run(self) -> None:
        while True:
            try:
                await self.sweep()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self._log(f"procwatch: fallo en el barrido ({type(e).__name__})")
            await asyncio.sleep(self._interval)

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if not self.running:
            self._task = asyncio.get_running_loop().create_task(self._run())

    def stop(self) -> None:
        """Para el vigilante sin esperar: un `start()` posterior crea una tarea nueva (sin carrera con la cancelación)."""
        if self._task is not None:
            self._task.cancel()
            self._task = None

    async def close(self) -> None:
        t = self._task
        if t is None:
            return
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass
