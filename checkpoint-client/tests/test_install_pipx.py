"""Instalación con pipx: detección de «instalado con pipx» y `pipx install --force`, sin ejecutar pipx real."""

import subprocess
from types import SimpleNamespace

import pytest

from checkpoint_client.install import pipx


def fake_runner(env_value=None, install_rc=0, err=""):
    calls = []

    def run(argv, timeout=None):
        calls.append(list(argv))
        if argv[1:3] == ["environment", "--value"]:
            return SimpleNamespace(returncode=0 if env_value else 1, stdout=(env_value or "") + "\n", stderr="")
        return SimpleNamespace(returncode=install_rc, stdout="", stderr=err)

    run.calls = calls
    return run


WHICH = lambda name: "/usr/bin/pipx"  # noqa: E731
NO_PIPX = lambda name: None  # noqa: E731


def test_pipx_install_detected_with_pipx_home(tmp_path):
    venv = tmp_path / "ph" / "venvs" / "checkpoint-client"
    venv.mkdir(parents=True)
    assert pipx.is_pipx_install(str(venv), env={"PIPX_HOME": str(tmp_path / "ph")}, which=WHICH, runner=fake_runner())


def test_pipx_install_detected_with_pipx_local_venvs(tmp_path):
    venv = tmp_path / "v" / "checkpoint-client"
    venv.mkdir(parents=True)
    assert pipx.is_pipx_install(
        str(venv), env={"PIPX_LOCAL_VENVS": str(tmp_path / "v")}, which=WHICH, runner=fake_runner()
    )


def test_pipx_install_detected_with_the_directory_pipx_reports(tmp_path):
    venv = tmp_path / "raro" / "checkpoint-client"
    venv.mkdir(parents=True)
    assert pipx.is_pipx_install(str(venv), env={}, which=WHICH, runner=fake_runner(env_value=str(tmp_path / "raro")))


def test_pipx_install_detected_in_the_default_directory(home):
    venv = home / ".local" / "share" / "pipx" / "venvs" / "checkpoint-client"
    venv.mkdir(parents=True)
    assert pipx.is_pipx_install(str(venv), env={}, which=WHICH, runner=fake_runner())


def test_a_plain_venv_is_not_pipx(home, tmp_path):
    venv = tmp_path / "proyecto" / ".venv"
    venv.mkdir(parents=True)
    assert not pipx.is_pipx_install(str(venv), env={}, which=WHICH, runner=fake_runner())


def test_a_nested_path_is_not_a_pipx_venv(home):
    inner = home / ".local" / "share" / "pipx" / "venvs" / "otro" / "lib"
    inner.mkdir(parents=True)
    assert not pipx.is_pipx_install(str(inner), env={}, which=WHICH, runner=fake_runner())


def test_without_pipx_in_path_it_is_not_a_pipx_install(home):
    venv = home / ".local" / "share" / "pipx" / "venvs" / "checkpoint-client"
    venv.mkdir(parents=True)
    assert not pipx.is_pipx_install(str(venv), env={}, which=NO_PIPX, runner=fake_runner())


def test_pipx_environment_failure_falls_back_to_defaults(home):
    venv = home / ".local" / "share" / "pipx" / "venvs" / "checkpoint-client"
    venv.mkdir(parents=True)

    def boom(argv, timeout=None):
        raise subprocess.TimeoutExpired(argv, 1)

    assert pipx.is_pipx_install(str(venv), env={}, which=WHICH, runner=boom)


def test_install_wheel_runs_pipx_with_an_argument_list():
    run = fake_runner()
    whl = "/tmp/x/checkpoint_client-1.2.0-py3-none-any.whl"
    pipx.install_wheel(whl, which=WHICH, runner=run, python="/usr/bin/python3.12")
    assert run.calls == [["/usr/bin/pipx", "install", "--force", "--python", "/usr/bin/python3.12", whl]]


def test_install_wheel_defaults_to_the_base_python_of_the_current_env(monkeypatch):
    monkeypatch.setattr(pipx, "base_python", lambda: "/usr/bin/python3.12")
    run = fake_runner()
    pipx.install_wheel("/x.whl", which=WHICH, runner=run)
    assert run.calls[0][3:5] == ["--python", "/usr/bin/python3.12"]


def test_base_python_prefers_the_real_base_executable(tmp_path):
    base = tmp_path / "python3.12"
    base.write_text("#!/bin/sh\n", encoding="utf-8")
    base.chmod(0o755)
    assert pipx.base_python(base=str(base), executable="/otro/venv/bin/python") == str(base)


def test_base_python_falls_back_to_the_real_target_of_sys_executable(tmp_path):
    real = tmp_path / "python3.12"
    real.write_text("#!/bin/sh\n", encoding="utf-8")
    link = tmp_path / "venv" / "bin" / "python"
    link.parent.mkdir(parents=True)
    link.symlink_to(real)
    assert pipx.base_python(base=str(tmp_path / "no-existe"), executable=str(link)) == str(real)


REAL_PIPX_OUTPUT = """creating virtual environment...
determining package name from '/tmp/checkpoint_client-0.1.0-py3-none-any.whl'...
ERROR: Package 'checkpoint-client' requires a different Python: 3.11.2 not in '>=3.12'
Cannot determine package name from spec '/tmp/checkpoint_client-0.1.0-py3-none-any.whl'. Check package spec for errors.
"""


def test_error_reason_skips_progress_lines_with_the_real_pipx_output():
    with pytest.raises(pipx.PipxError) as e:
        pipx.install_wheel("/x.whl", which=WHICH, runner=fake_runner(install_rc=1, err=REAL_PIPX_OUTPUT), python="/p")
    assert e.value.reason == "ERROR: Package 'checkpoint-client' requires a different Python: 3.11.2 not in '>=3.12'"


def test_error_reason_without_error_line_is_the_last_non_empty_line():
    res = SimpleNamespace(returncode=1, stdout="creating virtual environment...\nalgo raro\n\n", stderr="")
    assert pipx.error_reason(res) == "algo raro"


def test_error_reason_is_case_insensitive_and_checks_stdout_too():
    res = SimpleNamespace(returncode=1, stdout="installing...\nSome Error happened\nfin", stderr="")
    assert pipx.error_reason(res) == "Some Error happened"


def test_install_wheel_failure_carries_the_first_output_line():
    with pytest.raises(pipx.PipxError) as e:
        pipx.install_wheel("/x.whl", which=WHICH, runner=fake_runner(install_rc=1, err="creating...\nerror: boom\nmás"))
    assert e.value.reason == "error: boom"


def test_install_wheel_without_output_reports_the_code():
    with pytest.raises(pipx.PipxError) as e:
        pipx.install_wheel("/x.whl", which=WHICH, runner=fake_runner(install_rc=7))
    assert "7" in e.value.reason


def test_install_wheel_timeout_and_missing_binary():
    def slow(argv, timeout=None):
        raise subprocess.TimeoutExpired(argv, 1)

    with pytest.raises(pipx.PipxError):
        pipx.install_wheel("/x.whl", which=WHICH, runner=slow)
    with pytest.raises(pipx.PipxError):
        pipx.install_wheel("/x.whl", which=NO_PIPX, runner=fake_runner())


def test_run_command_gives_pipx_a_wide_terminal_so_errors_are_not_split(monkeypatch):
    seen = {}

    def fake_run(argv, **kw):
        seen.update(kw)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setattr(subprocess, "run", fake_run)
    pipx.run_command(["pipx", "list"])
    assert seen["env"]["COLUMNS"] == "10000"
    assert seen["env"]["PATH"] == __import__("os").environ["PATH"]  # copia del entorno, no lo sustituye
    assert __import__("os").environ["COLUMNS"] == "80"  # no toca el entorno del proceso


def test_run_command_sets_uv_venv_clear_so_pipx_with_uv_replaces_the_env(monkeypatch):
    seen = {}

    def fake_run(argv, **kw):
        seen.update(kw)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.delenv("UV_VENV_CLEAR", raising=False)
    monkeypatch.setattr(subprocess, "run", fake_run)
    pipx.run_command(["pipx", "install", "--force", "x.whl"])
    assert seen["env"]["UV_VENV_CLEAR"] == "1"
    assert seen["env"]["PATH"] == __import__("os").environ["PATH"]  # conserva el resto del entorno
    assert "UV_VENV_CLEAR" not in __import__("os").environ  # no toca el entorno del proceso
