"""Una sola conexión SSH por dispositivo y sincronización (multiplexado de OpenSSH), siempre desde `run_sync`."""

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import bootstrap, settings
from app.shared.config.models import Device, parse_config
from app.shared.sync.engine import fingerprint, run_sync, save_baseline
from app.shared.sync.transport import PosixTransport, base, posix, shared

solo_posix = pytest.mark.skipif(sys.platform == "win32", reason="el ssh de Windows no admite ControlMaster")


def opts(args):
    """Opciones de compartir de una orden ssh, o del `-e` si es rsync."""
    if args[0] == "rsync":
        args = shlex.split(args[args.index("-e") + 1])
    return dict(a.split("=", 1) for a in args if a.startswith("Control"))


class FakeSsh:
    """Sustituye a `base._run` cuando no se comparte: apunta cada orden y responde lo mínimo."""

    def __init__(self):
        self.calls = []
        self.fail = {}  # primera palabra de la orden -> (rc, stderr)

    def __call__(self, args, timeout=600, stdin=None):
        self.calls.append(args)
        cmd = "rsync" if args[0] == "rsync" else args[-1].split()[0]
        if cmd in self.fail:
            rc, err = self.fail[cmd]
            return subprocess.CompletedProcess(args, rc, b"", err)
        if cmd == "rsync" and args[-2].startswith("u@"):  # descarga
            (Path(args[-1]) / "s.sav").write_text("partida", encoding="utf-8")
        return subprocess.CompletedProcess(args, 1 if cmd == "pgrep" else 0, b"ok", b"")

    def kinds(self):
        return ["rsync" if a[0] == "rsync" else a[-1].split()[0] for a in self.calls]


@pytest.fixture
def ssh(monkeypatch):
    fake = FakeSsh()
    monkeypatch.setattr(base, "_run", fake)
    monkeypatch.setattr(bootstrap, "ensure_host_key", lambda h, p: False)
    return fake


# `ssh` y `rsync` falsos en el PATH: apuntan sus argumentos y ejecutan `<orden>.sh` si el test lo ha escrito.
FAKE_BIN = r"""#!/bin/sh
D='@D@'
{ printf '%s\037' "${0##*/}"; for a; do printf '%s\037' "$a"; done; echo; } >> "$D/log"
for last; do :; done
cmd=${last%% *}
[ "${0##*/}" = rsync ] && cmd=rsync
[ "$cmd" = echo ] && echo $$ >> "$D/pids"
[ -f "$D/$cmd.sh" ] && . "$D/$cmd.sh"
case "$cmd" in
  echo) echo ok; exec cat ;;
  pgrep) exit 1 ;;
  rsync) case "$last" in u@*) ;; *) printf partida > "$last/s.sav" ;; esac ;;
esac
exit 0
"""


class FakeBin:
    def __init__(self, d):
        self.dir = d
        for n in ("ssh", "rsync"):
            (d / n).write_text(FAKE_BIN.replace("@D@", str(d)), encoding="utf-8")
            (d / n).chmod(0o755)

    def on(self, cmd, script):
        (self.dir / f"{cmd}.sh").write_text(script + "\n", encoding="utf-8")

    @property
    def calls(self):
        log = self.dir / "log"
        return [x.split("\x1f")[:-1] for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

    def pids(self):
        f = self.dir / "pids"
        return [int(x) for x in f.read_text(encoding="utf-8").split()] if f.exists() else []

    kinds = FakeSsh.kinds


@pytest.fixture
def red(tmp_path, monkeypatch):
    """Red falsa con procesos de verdad. Al terminar CUALQUIER test: hijos recogidos, sin descriptores ni carpetas."""
    d = tmp_path / "bin"
    d.mkdir()
    fake = FakeBin(d)
    monkeypatch.setenv("PATH", f"{d}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(bootstrap, "ensure_host_key", lambda h, p: False)
    # TMPDIR corto (el de pytest puede no caber en un socket UNIX) y propio, para ver qué queda al terminar
    corto = tempfile.mkdtemp(prefix="t", dir="/tmp")
    monkeypatch.setattr(tempfile, "tempdir", corto)
    fds = len(os.listdir("/dev/fd"))
    yield fake
    try:
        for pid in fake.pids():
            with pytest.raises(ChildProcessError):  # ya recogido: no es un zombi ni sigue vivo
                os.waitpid(pid, os.WNOHANG)
        assert os.listdir(corto) == []
        assert len(os.listdir("/dev/fd")) == fds
    finally:
        shutil.rmtree(corto, ignore_errors=True)


def sync(tmp_path, devices=("a",), os_="linux", log=lambda m: None, game="g"):
    ruta = "C:/s" if os_ == "windows" else "/s"
    if game != "g":
        ruta += f"-{game}"
    cfg = parse_config(
        {
            "devices": {n: {"name": n, "host": f"host-{n}", "user": "u", "os": os_} for n in devices},
            "games": {
                game: {
                    "name": game,
                    "devices": list(devices),
                    "paths": {n: ruta for n in devices},
                    "process": f"{game}.exe",
                }
            },
        }
    )
    return run_sync(cfg, game, False, tmp_path / "data", log)


def seed_push(tmp_path):
    """El dispositivo sigue en la línea base y el hub tiene algo nuevo: toca enviar."""
    old, hub = tmp_path / "old", tmp_path / "data/hub/g"
    for d, texto in ((old, "partida"), (hub, "nueva")):
        d.mkdir(parents=True)
        (d / "s.sav").write_text(texto, encoding="utf-8")
    h = fingerprint(old).hash
    save_baseline(tmp_path / "data", "g", {"a": h, "hub": h})


@solo_posix
def test_todas_las_ordenes_usan_la_conexion_del_check(tmp_path, red):
    red.on("echo", 'for a; do case "$a" in ControlPath=*) ls -ld "$(dirname "${a#*=}")" > "$D/modo" ;; esac; done')
    seed_push(tmp_path)
    st = sync(tmp_path)
    assert st["result"] == "ok", st
    assert red.kinds() == ["echo", "pgrep", "test", "rsync", "pgrep", "mkdir", "rsync"]
    first, *rest = [opts(a) for a in red.calls]
    sock = first["ControlPath"]
    assert red.calls[0][-1] == "echo ok && exec cat"
    assert first == {"ControlMaster": "yes", "ControlPersist": "no", "ControlPath": sock}
    assert all(o == {"ControlMaster": "no", "ControlPath": sock} for o in rest)
    # se mantienen las opciones de seguridad y el nombre del socket no delata nada
    for a in red.calls:
        args = shlex.split(a[a.index("-e") + 1]) if a[0] == "rsync" else a
        assert {"BatchMode=yes", "IdentitiesOnly=yes", "StrictHostKeyChecking=yes", "ServerAliveInterval=15"} <= set(
            args
        )
        assert f"UserKnownHostsFile={settings.KNOWN_HOSTS}" in args
    assert "host-a" not in sock and Path(sock).name == "0"
    assert (red.dir / "modo").read_text(encoding="utf-8").startswith("drwx------")
    assert len(red.pids()) == 1


@solo_posix
@pytest.mark.parametrize(
    "cmd, script, result, code",
    [
        ("pgrep", "exit 0", "aborted", "err.sync.process_open"),
        ("rsync", "echo boom >&2; exit 23", "error", "err.transport.rsync_pull_failed"),
        (None, None, "error", "err.sync.unexpected"),
    ],
)
def test_cierra_aunque_la_sincronizacion_falle(tmp_path, red, monkeypatch, cmd, script, result, code):
    if cmd:
        red.on(cmd, script)
    else:

        def raro(self, path):
            raise ValueError("raro")

        monkeypatch.setattr(PosixTransport, "exists", raro)
    st = sync(tmp_path)
    assert (st["result"], st["code"]) == (result, code)
    assert len(red.pids()) == 1


@solo_posix
@pytest.mark.parametrize(
    "stderr, motivo",
    [
        ("Connection refused", "err.transport.ssh_failed detail='Connection refused'"),
        ("REMOTE HOST IDENTIFICATION HAS CHANGED", bootstrap.HOST_KEY_CHANGED),
    ],
)
def test_dispositivo_que_no_responde_un_solo_intento(tmp_path, red, stderr, motivo):
    red.on("echo", f"echo '{stderr}' >&2; exit 255")
    logs = []
    assert sync(tmp_path, log=logs.append)["code"] == "err.sync.all_offline"
    assert red.kinds() == ["echo"]
    assert any(motivo in x for x in logs), logs


@solo_posix
def test_check_que_agota_el_tiempo(tmp_path, red, monkeypatch):
    monkeypatch.setattr(settings, "SSH_TIMEOUT", -8)  # check espera SSH_TIMEOUT + 10
    red.on("echo", "echo hola; exec sleep 60")
    logs = []
    assert sync(tmp_path, log=logs.append)["code"] == "err.sync.all_offline"
    assert red.kinds() == ["echo"]
    assert any("err.transport.timeout" in x for x in logs), logs


@solo_posix
def test_sin_binario_ssh_mismo_error(tmp_path, red, monkeypatch):
    (red.dir / "ssh").unlink()
    monkeypatch.setenv("PATH", str(red.dir))
    logs = []
    assert sync(tmp_path, log=logs.append)["code"] == "err.sync.all_offline"
    assert any("err.transport.missing_binary binary='ssh'" in x for x in logs), logs


@solo_posix
@pytest.mark.parametrize(
    "script",
    [
        "echo Bienvenido; echo ok, casi; printf 'sin salto '",  # saludo del shell remoto antes del `ok`
        "head -c 300000 /dev/zero | tr '\\0' x >&2",  # más de lo que cabe en una tubería
    ],
)
def test_salida_extra_del_ssh_no_molesta(tmp_path, red, script):
    red.on("echo", script)
    st = sync(tmp_path)
    assert st["result"] == "ok", st
    assert red.kinds() == ["echo", "pgrep", "test", "rsync", "pgrep"]


@solo_posix
@pytest.mark.parametrize(
    "script",
    [
        "echo 'unix_listener: cannot bind to path /x: Operation not permitted' >&2; exit 255",
        "echo 'ControlPath too long' >&2; exit 255",
        "echo 'ControlSocket /x already exists' >&2; exit 255",
        "echo 'muxserver_listen: link mux listener' >&2; exit 255",
        "exit 0",  # conecta, pero el remoto no ejecuta la orden (p. ej. comando forzado)
    ],
)
def test_sin_conexion_compartida_se_repite_sin_compartir(tmp_path, red, script):
    red.on("echo", script)
    st = sync(tmp_path)
    assert st["result"] == "ok", st
    assert red.kinds() == ["echo", "true", "pgrep", "test", "rsync", "pgrep"]
    assert all(opts(a) == {} for a in red.calls[1:])


@solo_posix
def test_sin_socket_solo_se_repite_una_vez(tmp_path, red):
    red.on("echo", "echo 'unix_listener: boom' >&2; exit 255")
    red.on("true", "echo 'unix_listener: boom' >&2; exit 255")
    assert sync(tmp_path)["code"] == "err.sync.all_offline"
    assert red.kinds() == ["echo", "true"]


def _ruta_larga(monkeypatch, tmp_path):
    d = tmp_path / ("x" * 90)
    d.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(d))


def _ruta_con_espacios(monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", tempfile.mkdtemp(prefix="a b%", dir=tmp_path))


def _hub_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(shared, "os", SimpleNamespace(name="nt"))


def _sin_carpeta(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise OSError("disco lleno")

    # solo en este módulo: el motor usa tempfile para su propia carpeta de descarga
    monkeypatch.setattr(shared, "tempfile", SimpleNamespace(mkdtemp=boom))


@pytest.mark.parametrize("caso", [_ruta_larga, _ruta_con_espacios, _hub_windows, _sin_carpeta])
def test_si_no_se_puede_compartir_todo_va_como_siempre(tmp_path, ssh, monkeypatch, caso):
    caso(monkeypatch, tmp_path)
    st = sync(tmp_path)
    assert st["result"] == "ok", st
    assert ssh.kinds() == ["true", "pgrep", "test", "rsync", "pgrep"]
    assert all(opts(a) == {} for a in ssh.calls)


def _args_de_hoy(host):
    return [
        *("ssh", "-p", "22", "-i", settings.SSH_KEY, "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes"),
        *("-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={settings.KNOWN_HOSTS}"),
        *("-o", f"ConnectTimeout={settings.SSH_TIMEOUT}", "-o", "ServerAliveInterval=15", f"u@{host}"),
    ]


def test_windows_no_comparte(tmp_path, ssh):
    # `if` = exists; se corta ahí porque la descarga de Windows no pasa por `_run`
    ssh.fail["if"] = (2, b"boom")
    ssh.fail["tasklist"] = (0, b"")
    sync(tmp_path, os_="windows")
    assert ssh.calls[0] == _args_de_hoy("host-a") + ["echo ok"]
    assert all(opts(a) == {} for a in ssh.calls)


def test_fuera_de_run_sync_no_comparte(tmp_path, ssh):
    t = PosixTransport(Device(name="a", host="host-a", user="u", os="linux"))
    t.check()
    t.pull("/s", tmp_path / "d")
    assert ssh.calls[0] == _args_de_hoy("host-a") + ["true"]
    assert ssh.calls[1][5] == shlex.join(_args_de_hoy("host-a")[:-1])
    assert len(ssh.calls) == 2


@solo_posix
def test_dos_dispositivos_dos_conexiones(tmp_path, red):
    st = sync(tmp_path, devices=("a", "b"))
    assert st["result"] == "ok", st
    socks = {}
    for a in red.calls:
        host = next(h for h in ("host-a", "host-b") if any(f"u@{h}" in x for x in a))
        socks.setdefault(host, set()).add(opts(a)["ControlPath"])
    assert all(len(s) == 1 for s in socks.values()) and socks["host-a"] != socks["host-b"]
    assert len(red.pids()) == 2


@solo_posix
def test_conexion_principal_que_muere_a_mitad(tmp_path, red, monkeypatch):
    principales, abrir, run = [], posix.open_master, base._run

    def abre(args, timeout):
        proc, p = abrir(args, timeout)
        principales.append(proc)  # con la referencia viva, el recolector de basura no la recoge por nosotros
        return proc, p

    def muere_antes_de_copiar(args, *a, **k):
        if args[0] == "rsync":
            principales[0].kill()
            principales[0].stdout.read()  # fin de fichero: ya ha muerto (sin recogerla)
        return run(args, *a, **k)

    monkeypatch.setattr(posix, "open_master", abre)
    monkeypatch.setattr(base, "_run", muere_antes_de_copiar)
    st = sync(tmp_path)
    assert st["result"] == "ok", st
    assert red.kinds() == ["echo", "pgrep", "test", "rsync", "pgrep"]
    assert (tmp_path / "data/hub/g/s.sav").read_text(encoding="utf-8") == "partida"
    assert principales[0].returncode == -9


@solo_posix
def test_dos_sincronizaciones_a_la_vez_no_comparten(tmp_path, red, monkeypatch):
    red.on("rsync", 'case "$*" in *:/s-h/*) printf hache > "$last/s.sav"; exit 0 ;; esac')
    barrera, ordenes, run, abrir = threading.Barrier(2, timeout=10), [], base._run, posix.open_master

    def apunta(args):
        ordenes.append((threading.current_thread().name, args))  # el registro del ssh falso no vale con dos hilos

    def abre(args, timeout):
        apunta(args)
        return abrir(args, timeout)

    def a_la_par(args, *a, **k):
        apunta(args)
        if args[-1].startswith("pgrep"):  # las dos principales ya están abiertas
            barrera.wait()
        return run(args, *a, **k)

    monkeypatch.setattr(posix, "open_master", abre)
    monkeypatch.setattr(base, "_run", a_la_par)
    res = {}
    hilos = [threading.Thread(name=g, target=lambda g=g: res.update({g: sync(tmp_path, game=g)})) for g in ("g", "h")]
    for t in hilos:
        t.start()
    for t in hilos:
        t.join()
    assert [res[g]["result"] for g in ("g", "h")] == ["ok", "ok"], res
    socks = {g: {opts(a)["ControlPath"] for hilo, a in ordenes if hilo == g} for g in ("g", "h")}
    assert len(socks["g"]) == len(socks["h"]) == 1 and socks["g"] != socks["h"]
    assert [opts(a)["ControlMaster"] for _, a in ordenes].count("yes") == 2
    assert len(red.pids()) == 2
    for g, texto in (("g", "partida"), ("h", "hache")):
        assert (tmp_path / f"data/hub/{g}/s.sav").read_text(encoding="utf-8") == texto


@solo_posix
def test_conexion_que_no_quiere_cerrarse(tmp_path, red, monkeypatch):
    monkeypatch.setattr(shared, "CLOSE_GRACE", 0.2)
    red.on("echo", "trap '' TERM; echo ok; while :; do sleep 0.1; done")  # ignora el fin de stdin y SIGTERM
    st = sync(tmp_path, devices=("a", "b"))
    assert st["result"] == "ok", st
    assert len(red.pids()) == 2


@solo_posix
def test_un_cierre_fallido_no_cambia_el_resultado(tmp_path, red, monkeypatch):
    cerrados, cerrar = [], PosixTransport.close_connection

    def falla(self):
        cerrar(self)
        cerrados.append(self.dev.name)
        raise ValueError("raro")

    monkeypatch.setattr(PosixTransport, "close_connection", falla)
    assert sync(tmp_path, devices=("a", "b"))["result"] == "ok"
    assert cerrados == ["a", "b"]  # el fallo del primero no impide cerrar el segundo
