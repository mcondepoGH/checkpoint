"""Lock por juego portable: flock (POSIX), msvcrt (simulado) y fallback O_EXCL + PID."""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from app.shared.sync import locking
from app.shared.sync.locking import LockBusy, acquire, locked

solo_posix = pytest.mark.skipif(sys.platform == "win32", reason="fcntl no existe en Windows")
solo_windows = pytest.mark.skipif(sys.platform != "win32", reason="msvcrt solo existe en Windows")


@pytest.mark.parametrize(
    "backend", [None, pytest.param("flock", marks=solo_posix), "excl"]
)  # en Windows None es el backend real (msvcrt)
def test_exclusion_y_liberacion(tmp_path, backend):
    p = tmp_path / "locks" / "g.lock"
    h = acquire(p, backend)
    with pytest.raises(LockBusy):
        acquire(p, backend)
    h.release()
    h2 = acquire(p, backend)  # se puede volver a tomar
    h2.release()


@pytest.mark.parametrize("backend", [pytest.param("flock", marks=solo_posix), "excl"])
def test_context_manager_libera_con_excepcion(tmp_path, backend):
    p = tmp_path / "g.lock"
    with pytest.raises(RuntimeError):
        with locked(p, backend):
            raise RuntimeError("x")
    acquire(p, backend).release()


@solo_posix
def test_flock_compatible_con_fcntl_directo(tmp_path):
    """Los tests históricos y otros procesos toman el mismo fichero con fcntl.flock."""
    import fcntl

    p = tmp_path / "g.lock"
    f = open(p, "w", encoding="utf-8")
    fcntl.flock(f, fcntl.LOCK_EX)
    with pytest.raises(LockBusy):
        acquire(p, "flock")
    fcntl.flock(f, fcntl.LOCK_UN)
    f.close()
    acquire(p, "flock").release()


@solo_posix
def test_flock_entre_procesos(tmp_path):
    p = tmp_path / "g.lock"
    code = (
        "import sys,time;sys.path.insert(0,%r);from app.shared.sync.locking import acquire;"
        "h=acquire(%r,'flock');print('ok',flush=True);time.sleep(30)"
        % (os.path.dirname(os.path.dirname(os.path.dirname(locking.__file__))), str(p))
    )
    c = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
    try:
        assert c.stdout.readline().strip() == b"ok"
        with pytest.raises(LockBusy):
            acquire(p, "flock")
        c.kill()
        c.wait()  # al morir el proceso, el SO libera el lock
        acquire(p, "flock").release()
    finally:
        if c.poll() is None:
            c.kill()
            c.wait()


@solo_posix  # _pid_alive devuelve siempre True en Windows (no hay comprobación segura): un PID muerto no se detecta
def test_excl_pid_muerto_es_huerfano(tmp_path):
    p = tmp_path / "g.lock"
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    (tmp_path / "g.lock.excl").write_text(str(dead.pid), encoding="utf-8")
    acquire(p, "excl").release()


def test_excl_pid_vivo_bloquea(tmp_path):
    p = tmp_path / "g.lock"
    live = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(30)"])
    try:
        (tmp_path / "g.lock.excl").write_text(str(live.pid), encoding="utf-8")
        with pytest.raises(LockBusy):
            acquire(p, "excl")
    finally:
        live.kill()
        live.wait()


def test_excl_fichero_basura_se_retira(tmp_path):
    (tmp_path / "g.lock.excl").write_text("no-es-un-pid", encoding="utf-8")
    acquire(tmp_path / "g.lock", "excl").release()


def test_excl_release_idempotente(tmp_path):
    h = acquire(tmp_path / "g.lock", "excl")
    h.release()
    h.release()  # no falla aunque ya no exista


def test_excl_concurrencia_solo_uno_gana(tmp_path):
    p = tmp_path / "g.lock"
    winners, barrier = [], threading.Barrier(8)

    def w():
        barrier.wait()
        try:
            h = acquire(p, "excl")
            winners.append(h)
        except LockBusy:
            pass

    ts = [threading.Thread(target=w) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    # mismo PID: el fallback trata el lock propio como ocupado, así que exactamente uno lo toma
    assert len(winners) == 1
    winners[0].release()


def test_excl_soltar_insiste_si_otro_lo_esta_leyendo(tmp_path, monkeypatch):
    """En Windows no se puede borrar un fichero que otro tiene abierto: sin insistir, el lock se quedaría tomado."""
    p = tmp_path / "g.lock"
    h = acquire(p, "excl")
    real, left = Path.unlink, [3]

    def unlink(self, *a, **k):
        if self.name == "g.lock.excl" and left[0]:
            left[0] -= 1
            raise PermissionError(13, "en uso")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", unlink)
    h.release()
    acquire(p, "excl").release()


def test_sin_fcntl_ni_msvcrt_elige_excl(monkeypatch, tmp_path):
    monkeypatch.setattr(locking, "fcntl", None)
    monkeypatch.setattr(locking, "msvcrt", None)
    h = acquire(tmp_path / "g.lock")
    assert (tmp_path / "g.lock.excl").exists()
    h.release()


@solo_windows
def test_msvcrt_real_entre_procesos(tmp_path):
    p = tmp_path / "g.lock"
    code = (
        "import sys,time;sys.path.insert(0,%r);from app.shared.sync.locking import acquire;"
        "h=acquire(%r);print('ok',flush=True);time.sleep(30)"
        % (os.path.dirname(os.path.dirname(os.path.dirname(locking.__file__))), str(p))
    )
    c = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
    try:
        assert c.stdout.readline().strip() == b"ok"
        with pytest.raises(LockBusy):
            acquire(p)
        c.kill()
        c.wait()  # al morir el proceso, el SO libera el lock
        acquire(p).release()
    finally:
        if c.poll() is None:
            c.kill()
            c.wait()


def test_pid_alive_windows_no_mata(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    called = []
    monkeypatch.setattr(os, "kill", lambda *a: called.append(a))
    assert locking._pid_alive(12345) is True and not called


class FakeMsvcrt:
    LK_NBLCK, LK_UNLCK = 2, 0
    held = set()

    @classmethod
    def locking(cls, fd, mode, n):
        key = os.fstat(fd).st_ino
        if mode == cls.LK_NBLCK:
            if key in cls.held:
                raise OSError(13, "Permission denied")
            cls.held.add(key)
        else:
            cls.held.discard(key)


def test_backend_msvcrt_simulado(monkeypatch, tmp_path):
    FakeMsvcrt.held = set()
    monkeypatch.setattr(locking, "msvcrt", FakeMsvcrt)
    p = tmp_path / "g.lock"
    h = acquire(p, "msvcrt")
    with pytest.raises(LockBusy):
        acquire(p, "msvcrt")
    h.release()
    acquire(p, "msvcrt").release()


def test_sync_usa_el_lock_portable_y_aborta_si_ocupado(tmp_path):
    from app.shared.sync.engine import SyncAbort, _game_lock

    with _game_lock(tmp_path, "g"):
        with pytest.raises(SyncAbort, match="in_progress"):
            with _game_lock(tmp_path, "g"):
                pass
    with _game_lock(tmp_path, "g"):
        pass


def test_excl_sin_enlaces_duros_usa_creacion_exclusiva(monkeypatch, tmp_path):
    def nolink(a, b):
        raise OSError(1, "Operation not permitted")

    monkeypatch.setattr(os, "link", nolink)
    p = tmp_path / "g.lock"
    h = acquire(p, "excl")
    with pytest.raises(LockBusy):
        acquire(p, "excl")
    h.release()
    acquire(p, "excl").release()
    assert [x.name for x in tmp_path.iterdir()] == []


def test_excl_no_deja_temporales(tmp_path):
    h = acquire(tmp_path / "g.lock", "excl")
    with pytest.raises(LockBusy):
        acquire(tmp_path / "g.lock", "excl")
    assert [x.name for x in tmp_path.iterdir()] == ["g.lock.excl"]
    h.release()


# --- ceder el lock: el marcador de quien copia para la nube ---

BACKENDS = [None, pytest.param("flock", marks=solo_posix), "excl"]


def mark(p):
    return p.with_name(p.name + ".yield")


def want(p):
    return p.with_name(p.name + ".want")


class Copying(threading.Thread):
    """Quien copia: toma el lock cediendo el paso y mira a menudo si se lo piden."""

    def __init__(self, p, backend=None):
        super().__init__(daemon=True)
        self.p, self.backend = p, backend
        self.ready, self.yielded = threading.Event(), False

    def run(self):
        try:
            with locking.yielding(self.p, self.backend) as check:
                self.ready.set()
                end = time.monotonic() + 20
                while time.monotonic() < end:
                    check()
                    time.sleep(0.005)
        except locking.Yielded:
            self.yielded = True


@pytest.mark.parametrize("backend", BACKENDS)
def test_quien_copia_cede_el_lock_a_quien_lo_necesita(tmp_path, backend):
    p = tmp_path / "locks" / "g.lock"
    c = Copying(p, backend)
    c.start()
    assert c.ready.wait(5) and mark(p).exists()
    h = acquire(p, backend)
    c.join(5)
    assert c.yielded and not mark(p).exists() and not want(p).exists()
    with pytest.raises(LockBusy):
        acquire(p, backend)  # y lo tiene de verdad
    h.release()


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("n", [2, 3])
def test_varios_a_la_vez_lo_consiguen_todos(tmp_path, backend, n):
    """El segundo pide el lock cuando el primero ya lo ha pedido y quien copia aún está con un trozo lento."""
    p = tmp_path / "g.lock"
    ready, go, got = threading.Event(), threading.Event(), []

    def slow_copy():
        with pytest.raises(locking.Yielded), locking.yielding(p, backend) as check:
            ready.set()
            assert go.wait(10)
            check()

    def need(i):
        try:
            h = acquire(p, backend)
        except LockBusy:
            got.append("ocupado")
            return
        time.sleep(0.02)
        h.release()
        got.append(i)

    copy = threading.Thread(target=slow_copy)
    copy.start()
    assert ready.wait(5)
    threads = [threading.Thread(target=need, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
        time.sleep(0.1)
    go.set()
    for t in (copy, *threads):
        t.join(15)
    assert sorted(got, key=str) == list(range(n))
    assert not mark(p).exists()


def test_dos_procesos_a_la_vez_lo_consiguen(tmp_path):
    p = tmp_path / "g.lock"
    code = (
        "import sys, time\n"
        "from app.shared.sync.locking import acquire\n"
        "print('listo', flush=True); sys.stdin.readline()\n"
        "h = acquire(sys.argv[1]); time.sleep(0.05); h.release(); print('ok', flush=True)\n"
    )
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", code, str(p)],
            cwd=Path(locking.__file__).parents[3],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        for _ in range(2)
    ]
    try:
        for x in procs:
            assert x.stdout and x.stdout.readline() == "listo\n"
        with pytest.raises(locking.Yielded), locking.yielding(p) as check:
            for x in procs:
                assert x.stdin
                x.stdin.write("\n")
                x.stdin.flush()
            time.sleep(0.5)  # los dos lo han pedido
            check()
        outs = [x.communicate(timeout=20) for x in procs]
    finally:
        for x in procs:
            x.kill()
            x.wait()
    assert [o for o, _ in outs] == ["ok\n", "ok\n"], outs


def test_una_peticion_vieja_no_impide_copiar(tmp_path):
    p = tmp_path / "g.lock"
    want(p).touch()
    with locking.yielding(p) as check:
        check()
        want(p).touch()
        with pytest.raises(locking.Yielded):
            check()


def test_si_quien_copia_lo_suelta_y_lo_coge_otro_que_esperaba_se_sigue_esperando(tmp_path, monkeypatch):
    """Entre encontrarlo ocupado y mirar el marcador, quien copia cede y otro que esperaba se adelanta: ya no hay
    marcador y el lock sigue ocupado, pero por poco."""
    p = tmp_path / "g.lock"
    real, other = locking._try_acquire, []
    copy = locking.yielding(p)
    copy.__enter__()

    def first(path, backend):
        monkeypatch.setattr(locking, "_try_acquire", real)
        try:
            return real(path, backend)  # ocupado por quien copia
        finally:
            copy.__exit__(None, None, None)
            other.append(real(path, backend))
            threading.Timer(0.2, other[0].release).start()

    monkeypatch.setattr(locking, "_try_acquire", first)
    acquire(p).release()


def test_quien_se_cansa_de_esperar_deja_dicho_que_lo_necesita(tmp_path, monkeypatch):
    """Quien copia puede estar vivo con un trozo muy lento: lo soltará en cuanto pueda."""
    monkeypatch.setattr(locking, "YIELD_WAIT", 0.1)
    p = tmp_path / "g.lock"
    with pytest.raises(locking.Yielded), locking.yielding(p) as check:
        with pytest.raises(LockBusy):
            acquire(p)
        check()


def test_sin_marcador_el_lock_ocupado_falla_al_momento(tmp_path, monkeypatch):
    monkeypatch.setattr(locking, "YIELD_WAIT", 30)
    p = tmp_path / "g.lock"
    with locked(p):
        t = time.monotonic()
        with pytest.raises(LockBusy):
            acquire(p)
        assert time.monotonic() - t < 5


@pytest.mark.parametrize("backend", BACKENDS)
def test_marcador_huerfano_solo_cuesta_una_espera_corta(tmp_path, monkeypatch, backend):
    monkeypatch.setattr(locking, "YIELD_WAIT", 0.3)
    p = tmp_path / "g.lock"
    mark(p).touch()
    acquire(p, backend).release()  # libre: ni se mira
    with locked(p, backend):
        mark(p).touch()
        t = time.monotonic()
        with pytest.raises(LockBusy):
            acquire(p, backend)
        assert 0.3 <= time.monotonic() - t < 5
        assert not mark(p).exists()
        monkeypatch.setattr(locking, "YIELD_WAIT", 30)
        t = time.monotonic()
        with pytest.raises(LockBusy):  # a los siguientes ya no les cuesta nada
            acquire(p, backend)
        assert time.monotonic() - t < 5


def test_marcador_que_no_se_puede_borrar_no_hace_fallar_nada(tmp_path, monkeypatch):
    """En Windows, borrar un fichero que otro consulta puede dar PermissionError."""
    monkeypatch.setattr(locking, "YIELD_WAIT", 0.3)
    p = tmp_path / "g.lock"
    real = Path.unlink

    def unlink(self, *a, **k):
        if self.name.endswith((".yield", ".want")):
            raise PermissionError(13, "en uso")
        return real(self, *a, **k)

    with locked(p):
        mark(p).touch()
        monkeypatch.setattr(Path, "unlink", unlink)
        with pytest.raises(LockBusy):
            acquire(p)
    real(want(p))  # la petición se borra en cuanto nadie la consulta
    with locking.yielding(p) as check:
        check()
    acquire(p).release()


def test_quien_copia_no_pide_paso_a_nadie(tmp_path, monkeypatch):
    monkeypatch.setattr(locking, "YIELD_WAIT", 30)
    p = tmp_path / "g.lock"
    with locked(p):
        t = time.monotonic()
        with pytest.raises(LockBusy):
            with locking.yielding(p):
                pass
        assert time.monotonic() - t < 5
        assert not mark(p).exists()


def test_quien_copia_retira_el_marcador_despues_de_soltar(tmp_path):
    """Al revés, otro podría ver el lock ocupado y sin marcador: no esperaría."""
    p = tmp_path / "g.lock"
    seen = []
    real = Path.unlink

    def unlink(self, *a, **k):
        if self == mark(p):
            acquire(p).release()  # ya está libre
            seen.append(1)
        return real(self, *a, **k)

    with pytest.MonkeyPatch.context() as m:
        with locking.yielding(p):
            m.setattr(Path, "unlink", unlink)
    assert seen == [1] and not mark(p).exists()


def test_quien_no_consigue_el_lock_no_quita_el_marcador_de_quien_copia(tmp_path):
    """Dos dispuestos a cederlo (subir a la nube y recuperar de ella): el segundo se va sin dejar al primero ocupado y
    sin marcador, que haría fallar a una sincronización en vez de esperar."""
    p = tmp_path / "g.lock"
    with locking.yielding(p):
        with pytest.raises(locking.LockBusy), locking.yielding(p):
            pass
        assert mark(p).exists()
    assert not mark(p).exists()
