"""Tarea Programada de Windows: argumentos exactos de `schtasks` sin ejecutar `schtasks` real.

El ejecutor de comandos se inyecta: aquí es un registro que contesta lo que cada test pida."""

import subprocess
import sys
from types import SimpleNamespace

import pytest
from conftest import KEY

from checkpoint_client import cli, settings, texts, windows_task

EXE = r"C:\Users\Ana\AppData\Local\Programs\Python\Python312\pythonw.exe"
EXEC = [EXE, "-m", "checkpoint_client", "watch"]
TASK = windows_task.TASK_NAME


class Schtasks:
    """Ejecutor falso: guarda cada comando y contesta con `answers[<verbo>]` o con éxito."""

    def __init__(self, **answers):
        self.calls = []
        self.answers = answers

    def __call__(self, argv):
        self.calls.append(list(argv))
        code, err = self.answers.get(argv[1].lstrip("/").lower(), (0, ""))
        return SimpleNamespace(returncode=code, stdout="", stderr=err)


# ---------------------------------------------------------------- argumentos
def test_task_command_quotes_every_part_and_escapes_inner_quotes():
    assert windows_task.task_command(EXEC) == (
        '"C:\\Users\\Ana\\AppData\\Local\\Programs\\Python\\Python312\\pythonw.exe" "-m" "checkpoint_client" "watch"'
    )


def test_task_command_keeps_spaces_in_the_path_inside_one_pair_of_quotes():
    assert windows_task.task_command([r"C:\Program Files\Py\pythonw.exe", "watch"]) == (
        r'"C:\Program Files\Py\pythonw.exe" "watch"'
    )


@pytest.mark.parametrize("bad", ['C:\\a"b\\x.exe', "C:\\a\nb\\x.exe", "C:\\a\x00b.exe", ""])
def test_task_command_rejects_quotes_newlines_nul_and_empty(bad):
    with pytest.raises(windows_task.InstallError):
        windows_task.task_command([bad, "watch"])


def test_create_args_are_exact_and_without_admin_or_shell():
    args = windows_task.create_args(EXEC)
    assert args == [
        "schtasks",
        "/Create",
        "/TN",
        TASK,
        "/SC",
        "ONLOGON",
        "/TR",
        windows_task.task_command(EXEC),
        "/RL",
        "LIMITED",
        "/IT",
        "/F",
    ]
    assert "/RU" not in args and "/RP" not in args and "HIGHEST" not in args


def test_query_and_delete_args_are_exact():
    assert windows_task.query_args() == ["schtasks", "/Query", "/TN", TASK]
    assert windows_task.delete_args() == ["schtasks", "/Delete", "/TN", TASK, "/F"]


def test_secrets_never_reach_the_arguments(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_TEST_SECRET", KEY)
    run = Schtasks()
    windows_task.install(run, exec_command=EXEC)
    assert KEY not in " ".join(" ".join(c) for c in run.calls)


# ---------------------------------------------------------------- exec_command
def test_exec_command_prefers_pythonw_next_to_the_interpreter(tmp_path):
    (tmp_path / "pythonw.exe").write_text("", encoding="utf-8")
    py = str(tmp_path / "python.exe")
    assert windows_task.exec_command(python=py) == [str(tmp_path / "pythonw.exe"), "-m", "checkpoint_client", "watch"]


def test_exec_command_falls_back_to_the_interpreter_without_pythonw(tmp_path):
    py = str(tmp_path / "python.exe")
    assert windows_task.exec_command(python=py) == [py, "-m", "checkpoint_client", "watch"]


def test_exec_command_frozen_runs_the_bundled_exe_without_dash_m(monkeypatch, tmp_path):
    exe = str(tmp_path / "checkpoint-client.exe")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", exe)
    assert windows_task.exec_command() == [exe, "watch"]


def test_exec_command_explicit_python_ignores_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    py = str(tmp_path / "python.exe")
    assert windows_task.exec_command(python=py) == [py, "-m", "checkpoint_client", "watch"]


# ---------------------------------------------------------------- install / uninstall
def test_install_runs_one_create_and_is_idempotent():
    run = Schtasks()
    windows_task.install(run, exec_command=EXEC)
    windows_task.install(run, exec_command=EXEC)  # /F: reinstalar sustituye la tarea, no falla ni la duplica
    assert run.calls == [windows_task.create_args(EXEC)] * 2


def test_install_failure_reports_the_first_non_empty_line():
    run = Schtasks(create=(1, "\nERROR: Acceso denegado.\nmás"))
    with pytest.raises(windows_task.InstallError) as e:
        windows_task.install(run, exec_command=EXEC)
    assert e.value.reason == "ERROR: Acceso denegado."


def test_install_failure_without_output_uses_the_exit_code():
    with pytest.raises(windows_task.InstallError) as e:
        windows_task.install(Schtasks(create=(5, "")), exec_command=EXEC)
    assert "5" in e.value.reason


def test_install_without_schtasks_binary_is_unavailable():
    def missing(argv):
        raise FileNotFoundError("schtasks")

    with pytest.raises(windows_task.Unavailable):
        windows_task.install(missing, exec_command=EXEC)


def test_install_timeout_is_an_install_error():
    def hang(argv):
        raise subprocess.TimeoutExpired(argv, 30)

    with pytest.raises(windows_task.InstallError) as e:
        windows_task.install(hang, exec_command=EXEC)
    assert e.value.reason == "TimeoutExpired"


def test_uninstall_queries_then_deletes():
    run = Schtasks()
    windows_task.uninstall(run)
    assert run.calls == [windows_task.query_args(), windows_task.delete_args()]


def test_uninstall_without_task_is_idempotent_and_does_not_delete():
    run = Schtasks(query=(1, "ERROR: no se puede encontrar el archivo especificado."))
    windows_task.uninstall(run)
    assert run.calls == [windows_task.query_args()]


def test_uninstall_failure_reports_the_reason():
    run = Schtasks(delete=(1, "ERROR: Acceso denegado."))
    with pytest.raises(windows_task.InstallError) as e:
        windows_task.uninstall(run)
    assert e.value.reason == "ERROR: Acceso denegado."


def test_uninstall_without_schtasks_binary_is_unavailable():
    def missing(argv):
        raise FileNotFoundError("schtasks")

    with pytest.raises(windows_task.Unavailable):
        windows_task.uninstall(missing)


def test_default_runner_uses_no_shell_and_captures_text(monkeypatch):
    seen = {}

    def fake_run(argv, **kw):
        seen.update(argv=argv, **kw)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    windows_task.run_command(["schtasks", "/Query"])
    assert seen["argv"] == ["schtasks", "/Query"]
    assert not seen.get("shell") and seen["capture_output"] is True and seen["text"] is True
    assert seen["errors"] == "replace" and seen["timeout"] == windows_task.TIMEOUT_S


# ---------------------------------------------------------------- CLI
@pytest.fixture
def schtasks(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    run = Schtasks()
    monkeypatch.setattr(windows_task, "run_command", run)
    monkeypatch.setattr(windows_task, "exec_command", lambda python=None: EXEC)
    return run


@pytest.fixture
def linked_home(home):
    settings.save_settings(settings.config_dir(), {"hub_url": "http://h:1", "key": KEY, "device": "pc"})
    return home


def cli_run(capsys, *argv):
    code = cli.main(list(argv))
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def test_cli_install_and_uninstall_on_windows(linked_home, schtasks, capsys):
    code, out, err = cli_run(capsys, "install")
    assert code == 0 and err == "" and out.strip() == texts.INSTALL_DONE_WINDOWS
    assert schtasks.calls == [windows_task.create_args(EXEC)]
    code, out, err = cli_run(capsys, "uninstall")
    assert code == 0 and err == "" and out.strip() == texts.UNINSTALL_DONE_WINDOWS


def test_cli_install_refuses_when_not_linked(home, schtasks, capsys):
    code, out, err = cli_run(capsys, "install")
    assert code == 1 and out == "" and err.strip() == texts.ERR_NOT_LINKED
    assert schtasks.calls == []


def test_cli_uninstall_does_not_need_a_link(home, schtasks, capsys):
    code, _, err = cli_run(capsys, "uninstall")
    assert code == 0 and err == ""


def test_cli_install_failure_shows_the_reason_without_secrets(linked_home, monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(windows_task, "run_command", Schtasks(create=(1, f"fallo con {KEY}")))
    monkeypatch.setattr(windows_task, "exec_command", lambda python=None: EXEC)
    code, out, err = cli_run(capsys, "install")
    assert code == 1 and out == "" and KEY not in err
    assert err.startswith("No se pudo crear la Tarea Programada de Windows: fallo con ")


def test_cli_uninstall_failure_text(linked_home, monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(windows_task, "run_command", Schtasks(delete=(1, "x")))
    code, _, err = cli_run(capsys, "uninstall")
    assert code == 1 and err.strip() == texts.UNINSTALL_FAILED_WINDOWS.format(reason="x")


def test_cli_without_schtasks_says_so_without_traceback(linked_home, monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "win32")

    def missing(argv):
        raise FileNotFoundError("schtasks")

    monkeypatch.setattr(windows_task, "run_command", missing)
    monkeypatch.setattr(windows_task, "exec_command", lambda python=None: EXEC)
    for cmd in ("install", "uninstall"):
        code, out, err = cli_run(capsys, cmd)
        assert code == 1 and out == "" and err.strip() == texts.INSTALL_NO_SCHTASKS
        assert "Traceback" not in err


def test_cli_does_not_touch_schtasks_on_linux(linked_home, monkeypatch, capsys):
    """En Linux sigue mandando systemd: nada de `schtasks`."""
    monkeypatch.setattr(sys, "platform", "linux")
    called = []
    monkeypatch.setattr(windows_task, "run_command", lambda argv: called.append(argv))
    from checkpoint_client.install import systemd

    monkeypatch.setattr(systemd, "run_command", lambda argv: SimpleNamespace(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(systemd, "exec_command", lambda python=None: ["/x/checkpoint-client", "watch"])
    code, *_ = cli_run(capsys, "install")
    assert code == 0 and called == []
