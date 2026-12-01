"""Vigilante de suspender y reanudar (py_modules/checkpoint_power.py), con procesos falsos: sin D-Bus ni systemd."""

import asyncio

import checkpoint_power as cp

REAL = [
    "Monitoring signals on object /org/freedesktop/login1 owned by org.freedesktop.login1",
    "The name org.freedesktop.login1 is owned by :1.9",
    "/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (true,)",
    "/org/freedesktop/login1: org.freedesktop.DBus.Properties.PropertiesChanged ('org.freedesktop.login1.Manager', "
    "{'DelayInhibited': <'sleep'>, 'NCurrentInhibitors': <uint64 5>}, @as [])",
    "/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (false,)",
]


def test_parse_line_real_lines():
    assert [cp.parse_line(x) for x in REAL] == [None, None, True, None, False]
    assert cp.parse_line("") is None
    assert cp.parse_line("x PrepareForSleep (true,) y") is None


class FakeProc:
    def __init__(self, lines=None, name=""):
        self.name, self.pid, self.returncode = name, None, None
        self.lines: "asyncio.Queue" = asyncio.Queue()
        for ln in lines or []:
            self.feed(ln)
        self.stdout = self
        self.killed = False

    def feed(self, line):
        self.lines.put_nowait((line + "\n").encode())

    def end(self, code=1):
        self.returncode = code
        self.lines.put_nowait(b"")

    async def readline(self):
        return await self.lines.get()

    def terminate(self):
        self.killed = True
        self.returncode = -15
        self.lines.put_nowait(b"")

    kill = terminate

    async def wait(self):
        while self.returncode is None:
            await asyncio.sleep(0.005)
        return self.returncode


class Env:
    """Fábrica de procesos falsa: apunta cada lanzamiento y entrega los gdbus preparados en orden."""

    def __init__(self, monitors=None, inhibit_fails=False, gdbus_fails=False, inhibit_dies=False):
        self.monitors = list(monitors or [FakeProc(name="gdbus")])
        self.inhibitors, self.spawned, self.log = [], [], []
        self.inhibit_fails, self.gdbus_fails, self.inhibit_dies = inhibit_fails, gdbus_fails, inhibit_dies

    async def spawn(self, argv, *, read_stdout, new_session):
        self.spawned.append((argv, read_stdout, new_session))
        if read_stdout:
            if self.gdbus_fails:
                raise FileNotFoundError(argv[0])
            return self.monitors.pop(0) if self.monitors else FakeProc(name="gdbus-extra")
        if self.inhibit_fails:
            raise FileNotFoundError(argv[0])
        p = FakeProc(name="inhibit")
        if self.inhibit_dies:
            p.returncode = 1
        self.inhibitors.append(p)
        return p


async def until(cond, n=300):
    for _ in range(n):
        if cond():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("no se cumple")


def make(env, events, suspend_delay=0.0, **kw):
    async def on_suspend():
        events.append(("suspend", [not i.killed for i in env.inhibitors]))
        await asyncio.sleep(suspend_delay)

    async def on_resume():
        events.append(("resume", [not i.killed for i in env.inhibitors]))

    return cp.PowerWatcher(on_suspend, on_resume, log=env.log.append, gdbus="/g", inhibit="/i", spawn=env.spawn, retry_s=0.05, inhibit_grace=0.02, **kw)


def test_suspend_resume_sequence_takes_and_releases_inhibitor():
    async def go():
        mon = FakeProc(name="gdbus")
        env, events = Env([mon]), []
        w = make(env, events)
        w.start()
        await until(lambda: env.inhibitors)
        for ln in REAL:
            mon.feed(ln)
        await until(lambda: len(events) == 2)
        await w.close()
        return env, events

    env, events = asyncio.run(go())
    # al avisar de suspender el inhibidor sigue tomado; al reanudar hay uno nuevo (el viejo ya soltado)
    assert events[0] == ("suspend", [True])
    assert events[1] == ("resume", [False, True])
    assert env.inhibitors[0].killed and env.inhibitors[1].killed  # close suelta el último
    argv = env.spawned[0][0]
    assert argv == ["/g", "monitor", "--system", "--dest", "org.freedesktop.login1", "--object-path", "/org/freedesktop/login1"]
    inh = env.spawned[1][0]
    assert inh[:5] == ["/i", "--what=sleep", "--mode=delay", "--who=Checkpoint", inh[4]] and inh[-2:] == ["sleep", "infinity"]
    assert inh[4].startswith("--why=") and env.spawned[1][2] is True  # grupo propio: se mata con su `sleep`


def test_suspend_callback_is_capped_and_still_releases():
    async def go():
        mon = FakeProc(name="gdbus")
        env, events = Env([mon]), []
        w = make(env, events, suspend_delay=5.0, suspend_timeout=0.1)
        w.start()
        await until(lambda: env.inhibitors)
        mon.feed(REAL[2])
        await until(lambda: env.inhibitors[0].killed)
        await w.close()
        return env

    env = asyncio.run(go())
    assert any("no terminó en 0.1 s" in m for m in env.log)


def test_suspend_callback_failure_is_logged_and_does_not_stop_watching():
    async def go():
        mon = FakeProc(name="gdbus")
        env, got = Env([mon]), []

        async def bad():
            raise RuntimeError("boom")

        async def ok():
            got.append("resume")

        w = cp.PowerWatcher(bad, ok, log=env.log.append, gdbus="/g", inhibit="/i", spawn=env.spawn, retry_s=0.05, inhibit_grace=0.02)
        w.start()
        await until(lambda: env.inhibitors)
        mon.feed(REAL[2])
        mon.feed(REAL[4])
        await until(lambda: got)
        await w.close()
        return env

    env = asyncio.run(go())
    assert any("fallo al avisar de suspender (RuntimeError)" in m for m in env.log)


def test_without_inhibitor_still_calls_on_suspend():
    async def go():
        mon = FakeProc(name="gdbus")
        env, events = Env([mon], inhibit_fails=True), []
        w = make(env, events)
        w.start()
        await until(lambda: env.spawned)
        mon.feed(REAL[2])
        mon.feed(REAL[4])
        await until(lambda: len(events) == 2)
        await w.close()
        return env, events

    env, events = asyncio.run(go())
    assert [e[0] for e in events] == ["suspend", "resume"]
    assert sum("sin systemd-inhibit" in m for m in env.log) == 1  # una sola línea, no una por intento


def test_missing_gdbus_logs_once_and_keeps_retrying_without_crashing():
    async def go():
        env, events = Env(gdbus_fails=True), []
        w = make(env, events)
        w.start()
        await until(lambda: sum(1 for s in env.spawned if s[1]) >= 3)
        await w.close()
        return env, events

    env, events = asyncio.run(go())
    assert sum("sin gdbus" in m for m in env.log) == 1
    assert env.inhibitors == [] and events == []


def test_gdbus_dies_releases_inhibitor_and_retries_with_wait():
    async def go():
        first, second = FakeProc(name="g1"), FakeProc(name="g2")
        env, events = Env([first, second]), []
        w = make(env, events)
        w.start()
        await until(lambda: env.inhibitors)
        first.end(1)
        await until(lambda: env.inhibitors[0].killed)
        await until(lambda: len(env.inhibitors) == 2)  # el segundo gdbus tomó su inhibidor
        second.feed(REAL[2])
        await until(lambda: events)
        await w.close()
        return env, events

    env, events = asyncio.run(go())
    assert any("gdbus terminó" in m for m in env.log)
    assert events[0][0] == "suspend"


def test_close_kills_children_and_is_idempotent():
    async def go():
        mon = FakeProc(name="gdbus")
        env = Env([mon])
        w = make(env, [])
        w.start()
        await until(lambda: env.inhibitors)
        await w.close()
        await w.close()
        return mon, env

    mon, env = asyncio.run(go())
    assert mon.killed and env.inhibitors[0].killed
    assert mon.returncode is not None and env.inhibitors[0].returncode is not None  # esperados con `wait`: sin zombis


def test_close_without_start_is_safe():
    asyncio.run(cp.PowerWatcher(lambda: None, lambda: None).close())


def test_inhibitor_that_dies_at_once_is_logged_once_and_suspend_still_notifies():
    async def go():
        mon = FakeProc(name="gdbus")
        env, events = Env([mon], inhibit_dies=True), []
        w = make(env, events)
        w.start()
        await until(lambda: any("terminó nada más lanzarlo" in m for m in env.log))
        for _ in range(2):
            mon.feed(REAL[2])
            mon.feed(REAL[4])
        await until(lambda: len(events) == 4)
        await w.close()
        return env

    env = asyncio.run(go())
    assert sum("terminó nada más lanzarlo (código 1)" in m for m in env.log) == 1
    assert sum("el retraso de suspensión no está activo (código 1)" in m for m in env.log) == 1
    assert "energía: se va a suspender (retraso=no)" in env.log


def test_dead_inhibitor_at_suspend_time_is_logged_and_alive_one_says_si():
    async def go():
        mon = FakeProc(name="gdbus")
        env, events = Env([mon]), []
        w = make(env, events)
        w.start()
        await until(lambda: env.inhibitors)
        mon.feed(REAL[2])
        await until(lambda: len(events) == 1)
        env.inhibitors[0].returncode = None
        mon.feed(REAL[4])
        await until(lambda: len(events) == 2)
        env.inhibitors[-1].returncode = 3  # muere estando despierto
        mon.feed(REAL[2])
        await until(lambda: len(events) == 3)
        await w.close()
        return env

    env = asyncio.run(go())
    assert "energía: se va a suspender (retraso=sí)" in env.log
    assert any("no está activo (código 3)" in m for m in env.log)


def test_missing_inhibitor_logs_no_delay_at_suspend():
    async def go():
        mon = FakeProc(name="gdbus")
        env, events = Env([mon], inhibit_fails=True), []
        w = make(env, events)
        w.start()
        await until(lambda: env.spawned)
        mon.feed(REAL[2])
        await until(lambda: events)
        await w.close()
        return env

    env = asyncio.run(go())
    assert "energía: se va a suspender (retraso=no)" in env.log
    assert any("no está activo (sin proceso)" in m for m in env.log)
