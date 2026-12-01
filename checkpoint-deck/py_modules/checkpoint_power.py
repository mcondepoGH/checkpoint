"""Vigilante de suspender y reanudar la Deck (solo biblioteca estándar).

Steam no avisa al plugin de la suspensión (no existen `SteamClient.System.RegisterForOnSuspendRequest` ni
`RegisterForOnResumeFromSuspend` y no manda `bRunning=false`), así que se escucha a systemd-logind: `gdbus monitor` sobre
`org.freedesktop.login1` imprime `Manager.PrepareForSleep (true,)` al ir a dormir y `(false,)` al despertar.

Estados:

    despierto (inhibidor tomado) --PrepareForSleep(true)--> on_suspend (con tope) --> inhibidor soltado --> dormido
    dormido --PrepareForSleep(false)--> inhibidor tomado --> on_resume --> despierto
    gdbus termina o no existe: inhibidor soltado, espera `retry_s` y vuelve a lanzarlo (sin bucles calientes)

El inhibidor (`systemd-inhibit --what=sleep --mode=delay`) hace que logind espere a soltarlo antes de dormir: da tiempo a
subir el checkpoint. logind solo espera `InhibitDelayMaxSec` (5 s por defecto) y luego duerme igual; por eso `on_suspend`
tiene un tope de `SUSPEND_TIMEOUT_S`, por debajo de ese margen. Si el inhibidor falta, `on_suspend` se llama igual, sin
garantía de tiempo. Se suelta cuando no se vigila (gdbus caído, cierre) para no retrasar cada suspensión sin motivo.

Nada se pasa por una shell ni lleva datos externos: los argumentos son listas fijas. Nunca lanza hacia fuera.
"""

import asyncio
import os
import re
import signal
from typing import Any, Awaitable, Callable, List, Optional

GDBUS = "/usr/bin/gdbus"
SYSTEMD_INHIBIT = "/usr/bin/systemd-inhibit"
SUSPEND_TIMEOUT_S = 4.0  # tope de `on_suspend`: por debajo de los 5 s de `InhibitDelayMaxSec` de systemd
RETRY_S = 30.0  # espera antes de relanzar gdbus si termina o no existe
INHIBIT_GRACE_S = 0.5  # espera tras lanzar el inhibidor para notar que muere enseguida (p. ej. polkit lo deniega)
STOP_WAIT_S = 2.0  # espera a que un hijo muera tras terminarlo antes de matarlo
INHIBIT_WHY = "Checkpoint sube el punto de guardado antes de suspender"

_SLEEP_RE = re.compile(r"org\.freedesktop\.login1\.Manager\.PrepareForSleep \((true|false),?\)\s*$")


def parse_line(line: str) -> Optional[bool]:
    """Una línea de `gdbus monitor`: True si la Deck va a dormir, False si se reanudó, None si es otra cosa."""
    m = _SLEEP_RE.search(line)
    return None if m is None else m.group(1) == "true"


async def _spawn(argv: List[str], *, read_stdout: bool, new_session: bool) -> Any:
    return await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE if read_stdout else asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=new_session,
    )


class PowerWatcher:
    def __init__(
        self,
        on_suspend: Callable[[], Awaitable[None]],
        on_resume: Callable[[], Awaitable[None]],
        log: Callable[[str], None] = lambda _m: None,
        gdbus: Optional[str] = None,
        inhibit: Optional[str] = None,
        spawn: Optional[Callable[..., Awaitable[Any]]] = None,  # inyectable en las pruebas
        suspend_timeout: float = SUSPEND_TIMEOUT_S,
        retry_s: float = RETRY_S,
        inhibit_grace: float = INHIBIT_GRACE_S,
    ):
        self._on_suspend, self._on_resume, self._log = on_suspend, on_resume, log
        self._gdbus, self._inhibit = gdbus or GDBUS, inhibit or SYSTEMD_INHIBIT
        self._spawn = spawn or _spawn
        self._timeout, self._retry_s, self._grace = suspend_timeout, retry_s, inhibit_grace
        self._task: Optional["asyncio.Task[None]"] = None
        self._monitor: Any = None
        self._inhibitor: Any = None
        self._warned: set = set()  # fallos ya avisados: una línea al log por tipo, no una por reintento

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def close(self) -> None:
        t = self._task
        if t is not None and not t.done():
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
        await self._release()
        await self._stop(self._monitor, group=False)
        self._monitor = None

    def _warn_once(self, key: str, msg: str) -> None:
        if key not in self._warned:
            self._warned.add(key)
            self._log(msg)

    # ---- hijos
    async def _stop(self, proc: Any, group: bool) -> None:
        """Termina un hijo (y su grupo, para el inhibidor y su `sleep`) y espera a que muera: sin zombis."""
        if proc is None or getattr(proc, "returncode", None) is not None:
            return
        for sig, wait in ((signal.SIGTERM, STOP_WAIT_S), (signal.SIGKILL, STOP_WAIT_S)):
            try:
                pid = getattr(proc, "pid", None)
                if group and isinstance(pid, int) and pid > 1:
                    os.killpg(pid, sig)
                elif sig == signal.SIGTERM:
                    proc.terminate()
                else:
                    proc.kill()
            except (ProcessLookupError, PermissionError, OSError):
                pass
            try:
                await asyncio.wait_for(proc.wait(), wait)
                return
            except asyncio.TimeoutError:
                continue
            except Exception:
                return

    async def _take(self) -> None:
        """Toma el inhibidor de retraso si no lo hay. Si no se puede, sigue sin él."""
        if self._inhibitor is not None and self._inhibitor.returncode is None:
            return
        self._inhibitor = None
        argv = [self._inhibit, "--what=sleep", "--mode=delay", "--who=Checkpoint", f"--why={INHIBIT_WHY}", "sleep", "infinity"]
        try:
            proc = await self._spawn(argv, read_stdout=False, new_session=True)
        except Exception as e:
            self._warn_once("inhibit", f"energía: sin systemd-inhibit ({type(e).__name__}); se avisa al suspender pero sin garantía de tiempo")
            return
        self._inhibitor = proc
        try:
            await asyncio.wait_for(proc.wait(), self._grace)  # si vence, sigue vivo: bien
        except asyncio.TimeoutError:
            return
        except Exception:
            return
        self._warn_once("inhibit-exit", f"energía: systemd-inhibit terminó nada más lanzarlo (código {proc.returncode}); sin retraso de suspensión")

    async def _release(self) -> None:
        proc, self._inhibitor = self._inhibitor, None
        await self._stop(proc, group=True)

    # ---- bucle
    async def _run(self) -> None:
        while True:
            try:
                await self._watch_once()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # el vigilante nunca cae por un fallo suyo
                self._log(f"energía: fallo inesperado ({type(e).__name__})")
            await self._release()  # sin vigilancia, un inhibidor solo retrasaría cada suspensión
            await self._stop(self._monitor, group=False)
            self._monitor = None
            await asyncio.sleep(self._retry_s)

    async def _watch_once(self) -> None:
        argv = [self._gdbus, "monitor", "--system", "--dest", "org.freedesktop.login1", "--object-path", "/org/freedesktop/login1"]
        try:
            self._monitor = await self._spawn(argv, read_stdout=True, new_session=False)
        except Exception as e:
            self._warn_once("gdbus", f"energía: sin gdbus ({type(e).__name__}); no se detecta suspender ni reanudar")
            return
        self._log("energía: vigilando suspender y reanudar (logind)")
        await self._take()
        while True:
            raw = await self._monitor.stdout.readline()
            if not raw:
                self._log(f"energía: gdbus terminó (código {await self._exit_code()}); se reintenta en {self._retry_s:g} s")
                return
            sleeping = parse_line(raw.decode("utf-8", "replace"))
            if sleeping is True:
                await self._going_to_sleep()
            elif sleeping is False:
                await self._woke()

    async def _exit_code(self) -> Any:
        try:
            return await asyncio.wait_for(self._monitor.wait(), STOP_WAIT_S)
        except Exception:
            return "?"

    async def _going_to_sleep(self) -> None:
        proc = self._inhibitor
        active = proc is not None and proc.returncode is None
        self._log(f"energía: se va a suspender (retraso={'sí' if active else 'no'})")
        if not active:
            code = "sin proceso" if proc is None else f"código {proc.returncode}"
            self._warn_once("inhibit-dead", f"energía: el retraso de suspensión no está activo ({code}); se avisa sin garantía de tiempo")
        try:
            await asyncio.wait_for(self._on_suspend(), self._timeout)
        except asyncio.TimeoutError:
            self._log(f"energía: el aviso de suspender no terminó en {self._timeout:g} s; se suspende igual")
        except Exception as e:
            self._log(f"energía: fallo al avisar de suspender ({type(e).__name__})")
        await self._release()  # logind duerme en cuanto se suelta (o al vencer su margen)

    async def _woke(self) -> None:
        self._log("energía: reanudada")
        await self._take()
        try:
            await self._on_resume()
        except Exception as e:
            self._log(f"energía: fallo al avisar de reanudar ({type(e).__name__})")
