"""`update` en Windows (cliente congelado con el Setup): elección del Setup, descarga verificada y lanzamiento
desacoplado. Sin red ni Windows real: `Popen` y la descarga se simulan."""

import hashlib
import io
import os
import sys
from pathlib import Path

import pytest
from conftest import KEY, release

from checkpoint_client import cli, settings, texts, update
from checkpoint_client.install import windows_setup

BASE = "https://github.com/mcondepoGH/checkpoint/releases/download/v1.4.0/"
SETUP = "Checkpoint-Setup-1.4.0.exe"
SETUP_URL, SETUP_SHA_URL = BASE + SETUP, BASE + SETUP + ".sha256"
SETUP_BODY = b"MZ instalador"
SETUP_DIGEST = hashlib.sha256(SETUP_BODY).hexdigest()


def rel(setup=True, setup_sha=True, **kw):
    r = release(sha256=True, **kw)
    if setup:
        r["assets"].append({"name": SETUP, "browser_download_url": SETUP_URL})
    if setup and setup_sha:
        r["assets"].append({"name": SETUP + ".sha256", "browser_download_url": SETUP_SHA_URL})
    return r


@pytest.fixture
def run(capsys):
    def go(*argv):
        code = cli.main(list(argv))
        cap = capsys.readouterr()
        return code, cap.out, cap.err

    return go


@pytest.fixture
def linked(fakehub, home):
    settings.save_settings(
        settings.config_dir(), {"hub_url": fakehub.url, "key": KEY, "device": "pc-ab12", "device_name": "pc"}
    )
    return fakehub


# ---------------------------------------------------------------- elección del Setup
def test_pick_setup_returns_version_url_and_sha_url():
    assert update.pick_setup(rel()) == ("1.4.0", SETUP_URL, SETUP_SHA_URL)


def test_pick_setup_without_sha_has_none():
    assert update.pick_setup(rel(setup_sha=False)) == ("1.4.0", SETUP_URL, None)


def test_pick_setup_none_without_installer_or_for_prerelease():
    assert update.pick_setup(rel(setup=False)) is None
    assert update.pick_setup(rel(prerelease=True)) is None


@pytest.mark.parametrize(
    "name",
    [
        "Checkpoint-Setup-1.4.0-rc.1.exe",
        "Checkpoint-Setup-1.4.exe",
        "checkpoint-setup-1.4.0.exe",
        "Checkpoint-Setup-1.4.0.exe.zip",
        "../Checkpoint-Setup-1.4.0.exe",
        "Checkpoint-Setup-1.4.0.exe.sha256",
        "Checkpoint-Setup-1.4.0 (1).exe",
    ],
)
def test_pick_setup_is_strict_about_the_name(name):
    r = rel(setup=False)
    r["assets"].append({"name": name, "browser_download_url": BASE + "x.exe"})
    assert update.pick_setup(r) is None


def test_pick_setup_ignores_http_urls_and_the_sha_of_another_file():
    r = rel(setup=False)
    r["assets"].append({"name": SETUP, "browser_download_url": "http://x/" + SETUP})
    assert update.pick_setup(r) is None
    r = rel(setup_sha=False)
    r["assets"].append({"name": "Otro.exe.sha256", "browser_download_url": BASE + "Otro.exe.sha256"})
    r["assets"].append({"name": SETUP + ".sha256", "browser_download_url": "http://x/s.sha256"})
    assert update.pick_setup(r) == ("1.4.0", SETUP_URL, None)


def test_pick_setup_takes_the_highest_version():
    r = rel()
    r["assets"].append(
        {"name": "Checkpoint-Setup-1.10.0.exe", "browser_download_url": BASE + "Checkpoint-Setup-1.10.0.exe"}
    )
    assert update.pick_setup(r)[0] == "1.10.0"


def test_download_verified_setup_checks_sha_and_keeps_the_file(tmp_path):
    class Net:
        def open(self, req, timeout=None):
            u = req.full_url
            return io.BytesIO(SETUP_BODY if u == SETUP_URL else f"{SETUP_DIGEST}  {SETUP}\n".encode())

    path = update.download_verified(SETUP_URL, SETUP_SHA_URL, str(tmp_path), opener=Net(), kind="setup")
    assert Path(path).read_bytes() == SETUP_BODY and Path(path).name == SETUP


def test_download_verified_setup_wrong_hash_deletes_it(tmp_path):
    class Net:
        def open(self, req, timeout=None):
            return io.BytesIO(SETUP_BODY if req.full_url == SETUP_URL else (("0" * 64) + "\n").encode())

    with pytest.raises(update.UpdateError) as e:
        update.download_verified(SETUP_URL, SETUP_SHA_URL, str(tmp_path), opener=Net(), kind="setup")
    assert e.value.reason == "sha_mismatch" and os.listdir(tmp_path) == []


def test_download_verified_setup_refuses_a_wheel_name(tmp_path):
    with pytest.raises(update.UpdateError) as e:
        update.download_verified(BASE + "x-1.0.0-py3-none-any.whl", SETUP_SHA_URL, str(tmp_path), kind="setup")
    assert e.value.reason == "invalid"


def test_find_latest_exposes_the_setup_urls(fakegithub):
    fakegithub.response = (200, rel(), {})
    r = update.find_latest("1.0.0")
    assert (r["setup_url"], r["setup_sha_url"]) == (SETUP_URL, SETUP_SHA_URL)
    fakegithub.response = (200, rel(setup=False), {})
    r = update.find_latest("1.0.0")
    assert (r["setup_url"], r["setup_sha_url"]) == (None, None)


# ---------------------------------------------------------------- lanzamiento desacoplado
def test_launch_uses_an_argument_list_and_detached_flags(tmp_path):
    calls = []

    def popen(argv, **kw):
        calls.append((argv, kw))

    setup = str(tmp_path / SETUP)
    windows_setup.launch(setup, popen=popen)
    ((argv, kw),) = calls
    assert argv == [setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MODE=client"]
    assert kw["creationflags"] == 0x00000008 | 0x00000200 | 0x08000000
    assert kw["close_fds"] is True and not kw.get("shell")
    assert all(kw[k] is not None for k in ("stdin", "stdout", "stderr"))  # no hereda las tuberías del proceso


def test_launch_os_error_becomes_setup_error():
    def popen(argv, **kw):
        raise OSError(5, "Acceso denegado")

    with pytest.raises(windows_setup.SetupError) as e:
        windows_setup.launch("x.exe", popen=popen)
    assert "Acceso denegado" in e.value.reason


# ---------------------------------------------------------------- orden update (Windows congelado)
class Env:
    def __init__(self):
        self.popen, self.asked, self.urls = [], [], []
        self.answer = "s"
        self.popen_error = None
        self.setup_seen = None
        self.files = {}


@pytest.fixture
def win(fakegithub, home, monkeypatch, tmp_path):
    e = Env()
    fakegithub.response = (200, rel(), {})
    e.files = {SETUP_URL: SETUP_BODY, SETUP_SHA_URL: f"{SETUP_DIGEST}  {SETUP}\n".encode()}

    class Net:
        def open(self, req, timeout=None):
            e.urls.append(req.full_url)
            return io.BytesIO(e.files[req.full_url])

    monkeypatch.setattr(update, "_DOWNLOADER", Net())
    monkeypatch.setattr(cli, "__version__", "1.0.0")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(cli.tempfile, "tempdir", str(temp))

    def popen(argv, **kw):
        e.setup_seen = Path(argv[0]).read_bytes()  # el Setup existe y es el verificado cuando se lanza
        e.popen.append((argv, kw))
        if e.popen_error:
            raise e.popen_error

    monkeypatch.setattr(windows_setup.subprocess, "Popen", popen)

    def fake_input(prompt=""):
        e.asked.append(prompt)
        return e.answer

    monkeypatch.setattr("builtins.input", fake_input)
    e.tmp = temp
    return e


def test_update_windows_downloads_verifies_and_launches_detached(win, run):
    code, out, err = run("update")
    assert code == 0 and err == ""
    assert win.asked == [texts.UPDATE_ASK]
    assert texts.UPDATE_AVAILABLE.format(v="1.2.0", c="1.0.0") in out
    ((argv, kw),) = win.popen
    assert argv[1:] == ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MODE=client"]
    assert Path(argv[0]).name == SETUP and win.setup_seen == SETUP_BODY
    assert kw["creationflags"] == 0x08 | 0x200 | 0x08000000
    assert texts.UPDATE_SETUP_LAUNCHED in out


def test_update_windows_setup_survives_the_exit(win, run):
    run("update", "--yes")
    argv = win.popen[0][0][0]
    assert Path(argv).exists()  # no se borra al salir: el instalador aún tiene que arrancar
    assert Path(argv).parent.parent == win.tmp and Path(argv).parent.name.startswith("checkpoint-client-update-")


def test_update_windows_yes_does_not_ask(win, run):
    code, out, err = run("update", "--yes")
    assert code == 0 and win.asked == [] and len(win.popen) == 1


@pytest.mark.parametrize("answer", ["", "n", "N", "no", "x"])
def test_update_windows_cancel_downloads_and_launches_nothing(win, run, answer):
    win.answer = answer
    code, out, err = run("update")
    assert code == 0 and texts.UPDATE_CANCELLED in out
    assert win.popen == [] and win.urls == [] and os.listdir(win.tmp) == []


def test_update_windows_up_to_date(win, run, monkeypatch):
    monkeypatch.setattr(cli, "__version__", "1.2.0")
    code, out, err = run("update", "--yes")
    assert code == 0 and texts.UPDATE_UP_TO_DATE.format(v="1.2.0") in out and win.popen == [] and win.urls == []


def test_update_windows_not_frozen_touches_nothing(win, run, monkeypatch):
    monkeypatch.delattr(sys, "frozen")
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_NOT_FROZEN
    assert win.asked == [] and win.urls == [] and win.popen == []


def test_update_windows_frozen_false_is_not_frozen(win, run, monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_NOT_FROZEN and win.popen == []


def test_update_windows_release_without_setup(win, run, fakegithub):
    fakegithub.response = (200, rel(setup=False), {})
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_NO_SETUP
    assert win.urls == [] and win.popen == []


def test_update_windows_setup_without_sha256_installs_nothing(win, run, fakegithub):
    fakegithub.response = (200, rel(setup_sha=False), {})
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_NO_SHA256
    assert win.urls == [] and win.popen == []


def test_update_windows_sha_mismatch_launches_nothing_and_leaves_no_file(win, run):
    win.files[SETUP_SHA_URL] = (("0" * 64) + "\n").encode()
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_SHA_MISMATCH
    assert win.popen == []
    assert [p for p in win.tmp.rglob("*") if p.is_file()] == []


def test_update_windows_download_error(win, run, monkeypatch):
    class Net:
        def open(self, req, timeout=None):
            if req.full_url == SETUP_URL:
                raise OSError("caído")
            return io.BytesIO(f"{SETUP_DIGEST}  {SETUP}\n".encode())

    monkeypatch.setattr(update, "_DOWNLOADER", Net())
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip().startswith("No se pudo descargar la versión nueva") and win.popen == []


def test_update_windows_launch_failure_is_reported(win, run):
    win.popen_error = OSError(5, "Acceso denegado")
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_SETUP_LAUNCH_FAILED.format(reason="Acceso denegado")
    assert texts.UPDATE_SETUP_LAUNCHED not in out


def test_update_windows_does_not_touch_config_or_link(win, linked, run):
    before = {n: (Path(settings.config_dir()) / n).read_bytes() for n in os.listdir(settings.config_dir())}
    run("update", "--yes")
    after = {n: (Path(settings.config_dir()) / n).read_bytes() for n in before}
    assert after == before and linked.requests == []
    assert set(os.listdir(settings.config_dir())) == set(before)


def test_update_windows_does_not_restart_the_task(win, run, monkeypatch):
    from checkpoint_client import windows_task

    for name in dir(windows_task):
        if name in ("start", "stop", "restart", "install", "uninstall", "run", "create", "delete"):
            monkeypatch.setattr(windows_task, name, lambda *a, **k: pytest.fail("update no toca la tarea"))
    assert run("update", "--yes")[0] == 0
