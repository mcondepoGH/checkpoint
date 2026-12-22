"""Vigilante de proceso: tras `opened`, vigila el proceso del juego en ese dispositivo y, al cerrarse, lanza el checkpoint.

Una tarea asyncio por juego, solo en memoria (si el hub se reinicia se pierde; lo cubre el cron). Las llamadas a
transport son bloqueantes y van al executor. Reloj, `sleep`, sondeo y checkpoint son inyectables para los tests."""

import asyncio
import logging
import time
from typing import Awaitable, Callable, Dict, List, Optional

from app.core import settings
from app.shared.time import iso, utcnow

log = logging.getLogger("checkpoint.watcher")

WAITING, RUNNING, SETTLING = "waiting", "running", "settling"


def _log_note(kind: str, game: str, device: str, detail: str = ""):
    (log.error if kind == "checkpoint_error" else log.info)(
        "vigilante %s juego=%s dispositivo=%s%s", kind, game, device, f" ({detail})" if detail else ""
    )


def watch_defaults() -> dict:
    """Tiempos sin lo guardado en la config: variable de entorno o valor de fábrica."""
    return {
        "poll": settings.HOOK_POLL,
        "settle": settings.HOOK_SETTLE,
        "first_seen": settings.HOOK_FIRST_SEEN,
        "misses": settings.HOOK_MISSES,
    }


def effective_watch(cfg) -> dict:
    """Tiempos efectivos: valor guardado en la config > variable de entorno > valor de fábrica."""
    saved = {
        "poll": cfg.watch_poll,
        "settle": cfg.watch_settle,
        "first_seen": cfg.watch_first_seen,
        "misses": cfg.watch_misses,
    }
    return {k: saved[k] if saved[k] is not None else v for k, v in watch_defaults().items()}


class Watch:
    def __init__(self, game: str, device: str, poll: float = 0.0):
        # `since`: inicio del estado actual; `last_poll`: último sondeo completado (latido); `poll`: intervalo en segundos.
        self.game, self.device, self.state, self.since = game, device, WAITING, utcnow()
        self.last_poll, self.poll = self.since, poll

    def set(self, state: str):
        self.state, self.since = state, utcnow()


class Watcher:
    def __init__(
        self,
        probe: Callable[[str, str], bool],
        checkpoint: Callable[[str, str], Awaitable],
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable = asyncio.sleep,
        poll: Optional[float] = None,
        settle: Optional[float] = None,
        first_seen: Optional[float] = None,
        misses: Optional[int] = None,
        note: Callable = _log_note,
    ):
        """`probe(game, device)` -> ¿proceso abierto? (bloqueante; lanza si el dispositivo no responde).
        `checkpoint(game, device)` corre una vez al detectar el cierre. Tiempos: por defecto, los de settings (leídos al armar)."""
        self.probe, self.checkpoint, self.clock, self.sleep, self.note = probe, checkpoint, clock, sleep, note
        self._times = (poll, settle, first_seen, misses)
        self.tasks: Dict[str, asyncio.Task] = {}
        self.watches: Dict[str, Watch] = {}

    def arm(self, game: str, device: str, times: Optional[tuple] = None):
        """Arma (o reemplaza) la vigilancia del juego. Debe llamarse con el event loop en marcha.
        `times` = (poll, settle, first_seen, misses) de esta vigilancia; sin él, los del constructor o los de settings."""
        if game in self.tasks:
            log.debug("armar: juego=%s dispositivo=%s reemplaza una vigilancia previa", game, device)
        self._drop(game)
        defaults = (settings.HOOK_POLL, settings.HOOK_SETTLE, settings.HOOK_FIRST_SEEN, settings.HOOK_MISSES)
        poll, settle, first, misses = (v if v is not None else d for v, d in zip(times or self._times, defaults))
        log.debug(
            "armar: juego=%s dispositivo=%s poll=%gs settle=%gs first_seen=%gs misses=%d",
            game,
            device,
            poll,
            settle,
            first,
            misses,
        )
        w = Watch(game, device, poll)
        self.watches[game] = w
        # zip mezcla los tipos de la tupla (float | int); `misses` sale siempre de un valor int
        self.tasks[game] = asyncio.create_task(self._run(w, poll, settle, first, misses))  # pyright: ignore[reportArgumentType]

    def _drop(self, game: str):
        t = self.tasks.pop(game, None)
        self.watches.pop(game, None)
        if t:
            log.debug("cancelar: juego=%s vigilancia descartada", game)
            t.cancel()

    def list(self) -> List[dict]:
        return [
            {
                "game": w.game,
                "device": w.device,
                "state": w.state,
                "since": iso(w.since),
                "last_poll": iso(w.last_poll),
                "poll": w.poll,
            }
            for w in self.watches.values()
        ]

    async def cancel_all(self):
        tasks = list(self.tasks.values())
        self.tasks.clear()
        self.watches.clear()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _seen(self, w: Watch) -> Optional[bool]:
        """True/False según el proceso; None si el dispositivo no responde."""
        try:
            return bool(await asyncio.get_running_loop().run_in_executor(None, self.probe, w.game, w.device))
        except Exception as e:
            self.note("probe_error", w.game, w.device, type(e).__name__)
            return None

    async def _run(self, w: Watch, poll: float, settle: float, first_seen: float, misses: int = 1):
        me = asyncio.current_task()
        try:
            start, seen, failed = self.clock(), False, 0
            while True:
                r = await self._seen(w)
                w.last_poll = utcnow()
                log.debug("sondeo: juego=%s dispositivo=%s resultado=%s estado=%s", w.game, w.device, r, w.state)
                if r:
                    seen, failed = True, 0
                    if w.state != RUNNING:
                        w.set(RUNNING)
                        log.debug(
                            "juego=%s dispositivo=%s: waiting -> running, visto a las %s (UTC)",
                            w.game,
                            w.device,
                            iso(w.since),
                        )
                elif seen and r is None and failed + 1 < misses:
                    # Solo cuenta como fallo el sondeo que lanza (SSH caído): un corte suelto no da el juego por cerrado.
                    failed += 1
                    log.debug("juego=%s dispositivo=%s: sondeo fallido %d/%d", w.game, w.device, failed, misses)
                elif seen:  # visto y ya no (o el dispositivo no responde: suspensión, SSH caído): cierre
                    w.set(SETTLING)
                    log.debug("juego=%s dispositivo=%s: running -> settling (espera %gs)", w.game, w.device, settle)
                    await self.sleep(settle)
                    log.debug("juego=%s dispositivo=%s: iniciando checkpoint", w.game, w.device)
                    try:
                        await self.checkpoint(w.game, w.device)
                    except Exception as e:  # sin reintentos
                        self.note("checkpoint_error", w.game, w.device, f"{type(e).__name__}: {e}")
                    return
                elif self.clock() - start >= first_seen:
                    self.note(
                        "never_seen", w.game, w.device, f"proceso no visto en {first_seen:g} s; vigilancia descartada"
                    )
                    return
                await self.sleep(poll)
        finally:
            if self.tasks.get(w.game) is me:
                self.tasks.pop(w.game, None)
                self.watches.pop(w.game, None)
