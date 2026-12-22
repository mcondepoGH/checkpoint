"""CLI de punta a punta contra el FakeHub: salidas, códigos de salida (0 ok, 1 error, 2 uso, 3 conflicto) y seguridad."""

import ast
import json
import os
import stat
import subprocess
import sys
import types
from pathlib import Path

import pytest
from conftest import KEY, set_hash

from checkpoint_client import cli, hub, locks, settings, texts, update, watcher

SRC = Path(__file__).resolve().parent.parent / "src" / "checkpoint_client"
GAME = "g1"
ACCEPTED = (200, {"status": "accepted", "key": KEY, "device": "pc-ab12"}, {})


@pytest.fixture(autouse=True)
def fast_polling(monkeypatch):
    monkeypatch.setattr(hub, "POLL_S", 0.01)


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
    save = home / "Games" / "g1"
    fakehub.games = [
        {
            "id": GAME,
            "name": "Mi Juego",
            "enabled": True,
            "steam_appid": None,
            "status": None,
            "path": str(save),
            "process": "mijuego.exe",
        }  # fmt: skip
    ]
    fakehub.save = save
    return fakehub


def put(root: Path, rel: str, data: bytes):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def tree(root: Path):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def no_secrets(*outs):
    for o in outs:
        assert KEY not in o and "SECRET-xyz" not in o


# ---------------------------------------------------------------- link
def test_link_saves_key_once_and_prints_code(fakehub, home, run):
    fakehub.script = [(200, {"status": "pending", "expires_in": 500}, {}), ACCEPTED]
    code, out, err = run("link", fakehub.url, "--name", "Mi PC")
    assert code == 0 and err == ""
    assert texts.LINK_CODE.format(code="123 456") in out and texts.LINK_WAITING in out
    assert texts.LINK_DONE.format(device="pc-ab12", where="fichero") in out
    no_secrets(out, err)
    f = Path(settings.config_dir()) / "settings.json"
    assert settings.load_settings(settings.config_dir())["key"] == KEY
    if sys.platform != "win32":  # los modos POSIX no existen en Windows
        assert stat.S_IMODE(os.stat(f).st_mode) == 0o600
    assert b'"name": "Mi PC"' in fakehub.requests[0][3]


def test_link_default_name_is_the_hostname(fakehub, home, run, monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: "mi-portatil")
    fakehub.script = [ACCEPTED]
    assert run("link", fakehub.url)[0] == 0
    assert b'"name": "mi-portatil"' in fakehub.requests[0][3]


def stale_key(hub):
    settings.save_settings(
        settings.config_dir(), {"hub_url": hub.url, "key": "ckd_old", "device": "pc-ab12", "device_name": "pc"}
    )


def test_link_twice_valid_key_is_ok_without_pairing(linked, run, installs):
    for argv in (("link", linked.url), ("link",)):
        code, out, err = run(*argv)
        assert code == 0 and err == "" and out.strip() == texts.LINK_ALREADY_OK.format(device="pc-ab12")
    assert [r[1] for r in linked.requests] == ["/api/games"] * 2 and installs.calls == 0


def test_link_twice_rejected_key_links_again(linked, run):
    linked.script = [ACCEPTED]
    stale_key(linked)
    code, out, err = run("link", "--no-install")
    assert code == 0 and texts.LINK_DONE.format(device="pc-ab12", where="fichero") in out
    assert settings.load_settings(settings.config_dir())["key"] == KEY


def test_link_twice_network_down_fails(linked, run):
    url = linked.url
    linked.stop()
    code, out, err = run("link", url)
    assert code == 1 and out == "" and err.strip() == texts.LINK_ALREADY.format(device="pc-ab12")


def test_link_twice_other_hub_fails(linked, run):
    code, out, err = run("link", "http://127.0.0.1:9")
    assert code == 1 and out == "" and err.strip() == texts.LINK_ALREADY.format(device="pc-ab12")
    assert linked.requests == []


def test_link_without_hub_uses_saved_one_or_fails(linked, home, run):
    linked.script = [ACCEPTED]
    assert run("link", "--force")[0] == 0
    settings.save_settings(settings.config_dir(), {})
    code, _, err = run("link")
    assert code == 2 and texts.LINK_BAD_URL in err


@pytest.mark.parametrize("bad", ["hub:8088", "ftp://x", "http://u:p@h", "http://h/ruta"])
def test_link_bad_url(home, run, bad):
    code, out, err = run("link", bad)
    assert code == 2 and out == "" and texts.LINK_BAD_URL in err


def test_link_bad_name(fakehub, home, run):
    code, _, err = run("link", fakehub.url, "--name", "a/b")
    assert code == 2 and texts.ERR_NAME_INVALID in err
    assert fakehub.requests == []


@pytest.mark.parametrize(
    ("script", "msg"),
    [([(200, {"status": "rejected"}, {})], texts.LINK_REJECTED), ([(404, {}, {})], texts.LINK_EXPIRED)],
)
def test_link_rejected_or_expired_saves_nothing(fakehub, home, run, script, msg):
    fakehub.script = script
    code, _, err = run("link", fakehub.url)
    assert code == 1 and msg in err
    assert settings.load_settings(settings.config_dir()) == {}
    no_secrets(err)


def test_link_connection_error(home, run):
    code, _, err = run("link", "http://127.0.0.1:1")
    assert code == 1 and texts.ERR_CONNECTION.format(url="http://127.0.0.1:1") in err


def test_link_rate_limited_shows_wait(fakehub, home, run):
    fakehub.create = (429, {}, {"Retry-After": "12"})
    code, _, err = run("link", fakehub.url)
    assert code == 1 and texts.ERR_RATE_LIMITED.format(s=12) in err


def test_link_ctrl_c_saves_nothing(fakehub, home, run, monkeypatch):
    def boom(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(hub, "pair", boom)
    assert run("link", fakehub.url)[0] == 1
    assert settings.load_settings(settings.config_dir()) == {}


# ---------------------------------------------------------------- link con token y arranque automático
class Installs:
    """Sustituye la instalación real (systemd o Tarea Programada) y registra las llamadas."""

    def __init__(self):
        self.calls, self.error = 0, None

    def __call__(self, *a, **k):
        self.calls += 1
        if self.error:
            raise self.error


@pytest.fixture
def installs(monkeypatch):
    rec = Installs()
    monkeypatch.setattr(cli.systemd, "install", rec)
    monkeypatch.setattr(cli.windows_task, "install", rec)
    return rec


def tty(monkeypatch, is_tty, answer=""):
    monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: is_tty))
    asked = []
    monkeypatch.setattr("builtins.input", lambda prompt="": asked.append(prompt) or answer)
    return asked


def test_link_token_redeems_links_and_installs(fakehub, home, run, installs):
    code, out, err = run("link", fakehub.url, "--token", "tok-123")
    assert code == 0 and err == ""
    method, path, headers, body = fakehub.requests[0]
    assert (method, path, headers["X-Pairing-Token"]) == ("POST", "/api/pairing/redeem", "tok-123")
    assert [r[1] for r in fakehub.requests] == ["/api/pairing/redeem"]  # sin código ni sondeo
    assert texts.LINK_DONE.format(device="pc-tok", where="fichero") in out
    assert texts.INSTALL_DONE in out or texts.INSTALL_DONE_WINDOWS in out
    s = settings.load_settings(settings.config_dir())
    assert s["key"] == KEY and s["device"] == "pc-tok" and s["device_name"] == "PC tok"
    assert installs.calls == 1
    assert "tok-123" not in out + err + json.dumps(s)


def test_link_token_old_hub_without_name_stores_the_id_as_name(fakehub, home, run, installs):
    fakehub.redeem = (200, {"device": "pc-tok", "key": KEY}, {})
    assert run("link", fakehub.url, "--token", "tok-123")[0] == 0
    assert settings.load_settings(settings.config_dir())["device_name"] == "pc-tok"


def test_link_token_invalid_saves_nothing_and_installs_nothing(fakehub, home, run, installs):
    fakehub.redeem = (404, {"detail": {"code": "err.pairing.request_unknown", "params": {}}}, {})
    code, out, err = run("link", fakehub.url, "--token", "tok-123")
    assert code == 1 and out == "" and texts.LINK_TOKEN_INVALID in err
    assert settings.load_settings(settings.config_dir()) == {}
    assert installs.calls == 0 and "tok-123" not in err


def test_link_token_rate_limited(fakehub, home, run, installs):
    fakehub.redeem = (429, {"detail": {"code": "x"}}, {"Retry-After": "12"})
    code, _, err = run("link", fakehub.url, "--token", "t")
    assert code == 1 and texts.ERR_RATE_LIMITED.format(s=12) in err
    assert settings.load_settings(settings.config_dir()) == {} and installs.calls == 0


def test_link_token_with_name_is_a_usage_error(fakehub, home, run, installs):
    code, _, err = run("link", fakehub.url, "--token", "t", "--name", "Mi PC")
    assert code == 2 and texts.ERR_TOKEN_WITH_NAME in err
    assert fakehub.requests == [] and installs.calls == 0


def test_link_token_no_install_links_only(fakehub, home, run, installs):
    code, out, _ = run("link", fakehub.url, "--token", "t", "--no-install")
    assert code == 0 and texts.LINK_DONE.format(device="pc-tok", where="fichero") in out
    assert installs.calls == 0
    assert settings.load_settings(settings.config_dir())["key"] == KEY


def test_link_token_install_failure_keeps_the_link(fakehub, home, run, installs):
    if sys.platform == "win32":
        installs.error = cli.windows_task.InstallError("boom")
        msg = texts.INSTALL_FAILED_WINDOWS.format(reason="boom")
    else:
        installs.error = cli.systemd.InstallError("boom")
        msg = texts.INSTALL_FAILED.format(reason="boom")
    code, out, err = run("link", fakehub.url, "--token", "t")
    assert code == 1 and msg in err and texts.LINK_DONE.format(device="pc-tok", where="fichero") in out
    assert settings.load_settings(settings.config_dir())["key"] == KEY


def test_link_token_already_linked_valid_key_fails(linked, run, installs):
    code, _, err = run("link", linked.url, "--token", "t")
    assert code == 1 and texts.LINK_ALREADY.format(device="pc-ab12") in err
    assert [r[1] for r in linked.requests] == ["/api/games"] and installs.calls == 0


def test_link_token_already_linked_rejected_key_redeems(linked, run, installs):
    stale_key(linked)
    code, _, err = run("link", linked.url, "--token", "t")
    assert code == 0 and settings.load_settings(settings.config_dir())["key"] == KEY and installs.calls == 1


@pytest.mark.parametrize("answer", ["", "s", "S", "y", "Y"])
def test_link_code_on_tty_asks_and_installs(fakehub, home, run, installs, monkeypatch, answer):
    asked = tty(monkeypatch, True, answer)
    fakehub.script = [ACCEPTED]
    code, out, _ = run("link", fakehub.url)
    assert code == 0 and asked == [texts.LINK_ASK_INSTALL] and installs.calls == 1


def test_link_code_on_tty_answer_n_does_not_install(fakehub, home, run, installs, monkeypatch):
    asked = tty(monkeypatch, True, "n")
    fakehub.script = [ACCEPTED]
    code, out, _ = run("link", fakehub.url)
    assert code == 0 and len(asked) == 1 and installs.calls == 0
    assert texts.LINK_INSTALL_LATER in out


def test_link_code_without_tty_does_not_ask_nor_install(fakehub, home, run, installs, monkeypatch):
    asked = tty(monkeypatch, False, "s")
    fakehub.script = [ACCEPTED]
    code, out, _ = run("link", fakehub.url)
    assert code == 0 and asked == [] and installs.calls == 0
    assert texts.LINK_INSTALL_LATER in out


def test_link_code_no_install_does_not_ask(fakehub, home, run, installs, monkeypatch):
    asked = tty(monkeypatch, True, "s")
    fakehub.script = [ACCEPTED]
    assert run("link", fakehub.url, "--no-install")[0] == 0
    assert asked == [] and installs.calls == 0


def test_link_help_mentions_token_and_no_install(capsys):
    assert cli.main(["link", "--help"]) == 0
    out = " ".join(capsys.readouterr().out.split())
    assert "--token" in out and "--no-install" in out


def test_unlink_removes_key_only(linked, run):
    assert run("unlink")[0] == 0
    s = settings.load_settings(settings.config_dir())
    assert "key" not in s and s["hub_url"] == linked.url
    code, _, err = run("unlink")
    assert code == 1 and texts.ERR_NOT_LINKED in err


# ---------------------------------------------------------------- games
def test_games_lists_tab_separated_and_needs_link(linked, run, home):
    code, out, err = run("games")
    assert code == 0 and err == ""
    assert out.splitlines() == [f"{GAME}\tMi Juego\t{linked.save}\t-"]
    linked.games = []
    assert run("games")[1].strip() == texts.SYNC_NO_GAMES


def test_link_force_has_help(run):
    assert texts.HELP_LINK_FORCE in " ".join(run("link", "--help")[1].split())


def test_games_not_linked(home, run):
    code, out, err = run("games")
    assert code == 1 and out == "" and err.strip() == texts.ERR_NOT_LINKED


def test_games_check_compares_without_changing_anything(linked, run):
    put(linked.save, "a.sav", b"1")
    code, out, _ = run("games", "--check")
    assert code == 0 and texts.CHECK_UPLOAD.format(game="Mi Juego") in out
    assert not linked.files.get(GAME)
    assert not any(r[0] == "PUT" for r in linked.requests)


@pytest.mark.parametrize("kinds", [(cli.CONFLICT, cli.ERROR), (cli.ERROR, cli.CONFLICT)])
def test_games_check_error_wins_over_conflict(linked, run, monkeypatch, kinds):
    linked.games.append({**linked.games[0], "id": "g2", "name": "Otro", "path": str(linked.save) + "2"})
    por_juego = {"g1": kinds[0], "g2": kinds[1]}
    monkeypatch.setattr(cli, "_report", lambda res, ctx, g: por_juego[g["id"]])
    assert run("games", "--check")[0] == cli.ERROR


# ---------------------------------------------------------------- conexión y compatibilidad
def test_unauthorized_key(linked, run):
    linked.key = "ckd_otra"
    code, out, err = run("games")
    assert code == 1 and err.strip() == texts.ERR_UNAUTHORIZED and out == ""


def test_unreachable_hub(linked, run):
    settings.save_settings(settings.config_dir(), {"hub_url": "http://127.0.0.1:1", "key": KEY})
    code, _, err = run("sync", GAME)
    assert code == 1 and texts.ERR_CONNECTION.format(url="http://127.0.0.1:1") in err
    no_secrets(err)


def test_outdated_client_does_not_sync(linked, run):
    linked.ping = (200, {"ok": True, "device": "pc-ab12", "protocol": 5, "min_plugin_protocol": 3}, {})
    put(linked.save, "a.sav", b"1")
    code, _, err = run("sync", GAME)
    assert code == 1 and texts.ERR_CLIENT_OUTDATED.format(min=3, n=1) in err
    assert not linked.files.get(GAME)


def test_old_hub_warns_but_syncs(linked, run):
    linked.ping = (200, {"ok": True, "device": "pc-ab12"}, {})
    put(linked.save, "a.sav", b"1")
    code, out, err = run("sync", GAME)
    assert code == 0 and texts.ERR_HUB_OLD in err
    assert texts.SYNC_UPLOADED.format(game="Mi Juego", n=1) in out


# ---------------------------------------------------------------- sync
def test_sync_upload_then_up_to_date_then_download(linked, run):
    put(linked.save, "a.sav", b"1")
    code, out, err = run("sync", GAME)
    assert code == 0 and err == ""
    assert out.splitlines() == [
        texts.SYNC_UPLOADING.format(game="Mi Juego", n=1),
        texts.SYNC_UPLOADED.format(game="Mi Juego", n=1),
    ]
    assert run("sync", GAME)[1].strip() == texts.SYNC_UP_TO_DATE.format(game="Mi Juego")
    linked.files[GAME] = {"b.sav": b"2", "c.sav": b"3"}
    code, out, _ = run("sync", "Mi Juego")  # también por nombre
    assert code == 0
    assert texts.SYNC_DOWNLOADING.format(game="Mi Juego", n=2) in out
    assert texts.SYNC_DOWNLOADED.format(game="Mi Juego", n=2, path=linked.save) in out
    assert tree(linked.save) == {"b.sav": b"2", "c.sav": b"3"}


@pytest.mark.skipif(sys.platform == "win32", reason="`.config` y `homebrew` solo están prohibidas en Linux")
@pytest.mark.parametrize("sub", [".config", "homebrew"])
def test_sync_refuses_home_system_folders_without_writing(linked, run, home, sub):
    # El punto de entrada real de la ruta del hub es `sync` (`link` no recibe carpetas de juegos).
    linked.games[0]["path"] = str(home / sub)

    def snapshot():  # sin la config del cliente (guarda sus cerrojos)
        return sorted(p for p in home.rglob("*") if "checkpoint-client" not in p.parts)

    before = snapshot()
    code, out, err = run("sync", GAME)
    assert code == 1 and out == ""
    assert texts.ERR_PATH_FORBIDDEN.format(path=home / sub) in err
    assert not any(r[0] == "PUT" for r in linked.requests)
    assert snapshot() == before


def test_sync_dry_run_changes_nothing(linked, run):
    put(linked.save, "a.sav", b"1")
    code, out, _ = run("sync", GAME, "--dry-run")
    assert code == 0 and out.strip() == texts.CHECK_UPLOAD.format(game="Mi Juego")
    assert not linked.files.get(GAME)
    linked.files[GAME] = {"b.sav": b"2"}
    linked.base[GAME] = set_hash({"a.sav": b"1"})  # el equipo no cambió desde la última sync
    code, out, _ = run("sync", GAME, "--dry-run")
    assert out.strip() == texts.CHECK_DOWNLOAD.format(game="Mi Juego") and tree(linked.save) == {"a.sav": b"1"}


def make_conflict(linked, run):
    put(linked.save, "a.sav", b"dispositivo")
    assert run("sync", GAME)[0] == 0
    linked.files[GAME] = {"a.sav": b"hub"}
    put(linked.save, "a.sav", b"cambio local")


def test_sync_conflict_exit_3_touches_nothing(linked, run):
    make_conflict(linked, run)
    code, out, err = run("sync", GAME)
    assert code == 3 and out == ""
    assert err.splitlines() == [
        texts.SYNC_CONFLICT.format(game="Mi Juego"),
        texts.SYNC_CONFLICT_HOW.format(game="Mi Juego"),
    ]
    assert tree(linked.save) == {"a.sav": b"cambio local"} and linked.files[GAME] == {"a.sav": b"hub"}
    assert run("sync", GAME, "--dry-run")[0] == 3


@pytest.mark.parametrize("winner", ["hub", "device"])
def test_sync_resolve(linked, run, winner):
    make_conflict(linked, run)
    code, out, err = run("sync", GAME, "--resolve", winner)
    assert code == 0, err
    assert tree(linked.save) == linked.files[GAME]
    assert linked.files[GAME]["a.sav"] == (b"hub" if winner == "hub" else b"cambio local")


def test_sync_resolve_value_checked(linked, run):
    code, _, err = run("sync", GAME, "--resolve", "newest")
    assert code == 2 and texts.ERR_BAD_RESOLVE in err


def test_sync_usage_errors(linked, run):
    assert run("sync")[0:1] == (2,) and texts.ERR_NEED_GAME in run("sync")[2]
    assert run("sync", GAME, "--all")[0] == 2
    assert run("sync", "--all", "--resolve", "hub")[0] == 2
    assert run("nada")[0] == 2


def test_sync_unknown_game(linked, run):
    code, _, err = run("sync", "no-existe")
    assert code == 1 and texts.SYNC_ERRORS["unknown_game"] in err


def test_sync_skips_without_path_or_disabled(linked, run):
    linked.games[0]["path"] = None
    code, out, _ = run("sync", GAME)
    assert code == 0 and out.strip() == texts.SYNC_NO_PATH.format(game="Mi Juego")
    linked.games[0].update(path=str(linked.save), enabled=False)
    assert run("sync", GAME)[1].strip() == texts.SYNC_DISABLED.format(game="Mi Juego")
    linked.games[0]["enabled"] = True
    assert run("sync", GAME)[1].strip() == texts.SYNC_MISSING_DIR.format(game="Mi Juego")


def test_sync_forbidden_path_message(linked, run):
    linked.games[0]["path"] = "/etc/ssh"
    code, _, err = run("sync", GAME)
    assert code == 1 and err.strip() == texts.ERR_PATH_FORBIDDEN.format(path="/etc/ssh")


def test_sync_open_game_hook(linked, run, monkeypatch):
    put(linked.save, "a.sav", b"1")
    monkeypatch.setattr(cli, "is_running", lambda game: True)
    code, _, err = run("sync", GAME)
    assert code == 1 and err.strip() == texts.SYNC_RUNNING.format(game="Mi Juego")
    assert not linked.files.get(GAME)
    assert run("sync", GAME, "--dry-run")[0] == 0  # comprobar sí vale con el juego abierto


def test_sync_open_game_with_active_watcher_says_it_will_sync_on_close(linked, run, monkeypatch):
    put(linked.save, "a.sav", b"1")
    monkeypatch.setattr(cli, "is_running", lambda game: True)
    with locks.exclusive(os.path.join(settings.config_dir(), "locks"), locks.WATCH):
        code, _, err = run("sync", GAME)
    assert code == 1 and err.strip() == texts.SYNC_RUNNING_WATCHED.format(game="Mi Juego")
    assert not linked.files.get(GAME)


def test_sync_default_hook_says_not_running():
    assert cli.is_running("lo-que-sea") is False


def test_sync_all_summary_and_exit_code(linked, run, home):
    put(linked.save, "a.sav", b"1")
    other = home / "Games" / "g2"
    put(other, "z", b"z")
    linked.games.append({"id": "g2", "name": "Dos", "enabled": True, "path": str(other), "process": None})
    linked.games.append({"id": "g3", "name": "Tres", "enabled": True, "path": "/etc", "process": None})
    code, out, err = run("sync", "--all")
    assert code == 1
    assert (
        texts.SYNC_ITEM.format(i=1, n=3, name="Mi Juego", message=texts.SYNC_UPLOADED.format(game="Mi Juego", n=1))
        in out
    )
    assert texts.SYNC_SUMMARY.format(ok=2, c=0, e=1) in out
    assert texts.ERR_PATH_FORBIDDEN.format(path="/etc") in err
    linked.games.pop()
    assert run("sync", "--all")[0] == 0


def test_sync_all_conflict_is_exit_3(linked, run):
    make_conflict(linked, run)
    code, out, err = run("sync", "--all")
    assert (
        code == 3
        and texts.SYNC_SUMMARY.format(ok=0, c=1, e=0) in out
        and texts.SYNC_CONFLICT.format(game="Mi Juego") in err
    )


def test_sync_all_without_games(linked, run):
    linked.games = []
    code, out, _ = run("sync", "--all")
    assert code == 0 and out.strip() == texts.SYNC_NO_GAMES


# ---------------------------------------------------------------- run
def play(code: str):
    """Comando que 'juega': ejecuta `code` con el Python de los tests."""
    return [sys.executable, "-c", code]


def test_run_downloads_launches_and_uploads_on_close(linked, run, tmp_path):
    linked.files[GAME] = {"slot.sav": b"nivel1"}
    marker = tmp_path / "ran"
    script = (
        f"import pathlib;s=pathlib.Path({str(linked.save)!r});"
        f"assert (s/'slot.sav').read_bytes()==b'nivel1';(s/'slot.sav').write_bytes(b'nivel2');"
        f"(s/'nuevo.sav').write_bytes(b'x');pathlib.Path({str(marker)!r}).write_text('ok', encoding='utf-8')"
    )
    code, out, err = run("run", GAME, "--", *play(script))
    assert code == 0, err
    assert marker.exists()
    assert linked.files[GAME] == {"slot.sav": b"nivel2", "nuevo.sav": b"x"}
    assert texts.SYNC_DOWNLOADED.format(game="Mi Juego", n=1, path=linked.save) in out
    assert texts.SYNC_UPLOADED.format(game="Mi Juego", n=2) in out
    assert [e[0] for e in linked.events] == ["opened", "closed"]
    assert linked.events[1][2] == {"result": {"state": "uploaded"}}


def test_run_with_conflict_does_not_launch(linked, run, tmp_path):
    make_conflict(linked, run)
    marker = tmp_path / "ran"
    code, _, err = run(
        "run", GAME, "--", *play(f"import pathlib;pathlib.Path({str(marker)!r}).write_text('x', encoding='utf-8')")
    )
    assert code == 3 and texts.SYNC_CONFLICT.format(game="Mi Juego") in err
    assert not marker.exists() and tree(linked.save) == {"a.sav": b"cambio local"}


def test_run_game_exit_status_does_not_hide_sync_result(linked, run):
    put(linked.save, "a.sav", b"1")
    code, out, _ = run("run", GAME, "--", *play("import sys;sys.exit(7)"))
    assert code == 0 and texts.SYNC_UPLOADED.format(game="Mi Juego", n=1) in out


def test_run_first_time_with_nothing_anywhere_still_launches_and_uploads(linked, run):
    code, out, err = run(
        "run",
        GAME,
        "--",
        *play(
            f"import pathlib;p=pathlib.Path({str(linked.save)!r});p.mkdir(parents=True);(p/'n.sav').write_bytes(b'1')"
        ),
    )
    assert code == 0, err
    assert linked.files[GAME] == {"n.sav": b"1"}


def test_run_without_command_or_with_missing_binary(linked, run):
    code, _, err = run("run", GAME)
    assert code == 2 and texts.ERR_RUN_NO_COMMAND in err
    code, _, err = run("run", GAME, "--")
    assert code == 2
    code, _, err = run("run", GAME, "--", "/no/existe/juego")
    # el motivo (`strerror`) depende del sistema y de su idioma: se pide al propio sistema
    try:
        subprocess.Popen(["/no/existe/juego"])
    except OSError as e:
        reason = e.strerror
    assert code == 1 and err.strip() == texts.ERR_RUN_LAUNCH.format(reason=reason)
    assert [e[0] for e in linked.events] == ["opened", "closed"]  # el «jugando» del hub no se queda colgado


def test_run_does_not_use_a_shell(linked, run, tmp_path):
    put(linked.save, "a.sav", b"1")
    evil = tmp_path / "pwned"
    code, _, _ = run("run", GAME, "--", sys.executable, "-c", "pass", f"; touch {evil}")
    assert not evil.exists()


def test_run_skip_states_do_not_launch(linked, run, tmp_path):
    linked.games[0]["path"] = None
    marker = tmp_path / "ran"
    code, _, err = run(
        "run", GAME, "--", *play(f"import pathlib;pathlib.Path({str(marker)!r}).write_text('x', encoding='utf-8')")
    )
    assert code == 1 and texts.SYNC_NO_PATH.format(game="Mi Juego") in err and not marker.exists()


def test_run_notification_failures_are_not_fatal(linked, run, monkeypatch):
    put(linked.save, "a.sav", b"1")

    def deaf(*a, **k):
        raise cli.HubApiError(404, None)

    monkeypatch.setattr(cli.SyncEngine, "notify_opened", deaf)
    monkeypatch.setattr(cli.SyncEngine, "notify_closed", deaf)
    code, out, _ = run("run", GAME, "--", *play("pass"))
    assert code == 0 and texts.SYNC_UP_TO_DATE.format(game="Mi Juego") in out


# ---------------------------------------------------------------- status
def test_status_ok(linked, run):
    code, out, err = run("status")
    assert code == 0 and err == ""
    lines = out.splitlines()
    assert texts.STATUS_LINE.format(key=texts.STATUS_KEYS["hub"], value=linked.url) in lines
    assert texts.STATUS_LINE.format(key=texts.STATUS_KEYS["device"], value="pc-ab12") in lines
    assert texts.STATUS_LINE.format(key=texts.STATUS_KEYS["connection"], value=texts.STATUS_OK) in lines
    assert texts.STATUS_LINE.format(key=texts.STATUS_KEYS["protocol"], value="1") in lines
    assert texts.STATUS_LINE.format(key=texts.STATUS_KEYS["version"], value=cli.__version__) in lines
    no_secrets(out)


def _watch_line(out: str) -> str:
    return next(line for line in out.splitlines() if line.startswith(texts.STATUS_KEYS["watch"] + ":"))


def test_status_reports_the_watcher_without_keeping_its_lock(linked, run):
    lock_dir = os.path.join(settings.config_dir(), "locks")
    _, out, _ = run("status")
    assert _watch_line(out) == "vigilante: parado"
    assert not locks.is_locked(lock_dir, locks.WATCH)
    with locks.exclusive(lock_dir, locks.WATCH):
        _, out, _ = run("status")
    assert _watch_line(out) == "vigilante: activo"
    assert not locks.is_locked(lock_dir, locks.WATCH)  # status no dejó el lock tomado
    _, out, _ = run("status")
    assert _watch_line(out) == "vigilante: parado"


def test_status_not_linked_unreachable_or_unauthorized(home, linked, run):
    linked.key = "otra"
    code, out, err = run("status")
    assert code == 1 and texts.ERR_UNAUTHORIZED in err and texts.STATUS_KEYS["version"] in out
    settings.save_settings(settings.config_dir(), {"hub_url": "http://127.0.0.1:1", "key": KEY})
    assert run("status")[0] == 1
    settings.save_settings(settings.config_dir(), {})
    code, out, err = run("status")
    assert code == 1 and texts.ERR_NOT_LINKED in err


# ---------------------------------------------------------------- robustez
def test_unexpected_failure_is_logged_without_secrets(linked, run, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError(f"fallo con {KEY}")

    monkeypatch.setattr(cli.SyncEngine, "sync_game", boom)
    code, out, err = run("sync", GAME)
    log = Path(settings.config_dir()) / "checkpoint-client.log"
    assert code == 1 and err.strip() == texts.ERR_UNEXPECTED.format(log=log)
    no_secrets(out, err, log.read_text(encoding="utf-8"))
    assert "RuntimeError" in log.read_text(encoding="utf-8")
    if sys.platform != "win32":  # los modos POSIX no existen en Windows
        assert stat.S_IMODE(os.stat(log).st_mode) == 0o600


def test_python_dash_m_works(home, fakehub):
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),  # en Windows `expanduser` usa USERPROFILE
        "PYTHONIOENCODING": "utf-8",  # la tubería de stderr, en UTF-8 y no en la codificación local (cp1252)
        "PYTHONPATH": os.pathsep.join([str(SRC.parent), str(SRC.parents[2] / "checkpoint-core" / "src")]),
    }
    r = subprocess.run(
        [sys.executable, "-m", "checkpoint_client", "status"], capture_output=True, text=True, encoding="utf-8", env=env
    )
    assert r.returncode == 1 and texts.ERR_NOT_LINKED in r.stderr


def test_main_script_runs_as_toplevel_script(home):
    """PyInstaller ejecuta `__main__.py` como script de primer nivel (sin paquete padre): no puede usar importaciones relativas."""
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONPATH": os.pathsep.join([str(SRC.parent), str(SRC.parents[2] / "checkpoint-core" / "src")]),
    }
    script = SRC / "__main__.py"
    r = subprocess.run(
        [sys.executable, str(script), "version"], capture_output=True, text=True, encoding="utf-8", env=env
    )
    assert "Traceback" not in r.stderr, r.stderr
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip()[:1].isdigit()


def test_help_texts_come_from_texts_module(capsys):
    assert cli.main(["--help"]) == 0
    out = " ".join(capsys.readouterr().out.split())
    assert texts.HELP_ROOT in out and texts.HELP_LINK in out and texts.HELP_RUN.split(":")[0] in out
    for cmd in ("link", "games", "sync", "run", "status", "unlink", "watch", "install", "uninstall"):
        assert cmd in out
    assert texts.HELP_WATCH in out and texts.HELP_INSTALL in out and texts.HELP_UNINSTALL in out
    assert texts.HELP_VERSION in out and texts.HELP_CHECK_UPDATE in out


def test_cli_has_no_loose_text_literals():
    """Todo texto visible va en texts.py: en cli.py ningún literal lleva espacios (salvo docstrings)."""
    tree_ = ast.parse((SRC / "cli.py").read_text(encoding="utf-8"))
    docs = {
        id(n.body[0].value)
        for n in ast.walk(tree_)
        if isinstance(n, (ast.Module, ast.FunctionDef))
        and n.body
        and isinstance(n.body[0], ast.Expr)
        and isinstance(n.body[0].value, ast.Constant)
    }
    loose = [
        n.value
        for n in ast.walk(tree_)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and " " in n.value
    ]
    assert not loose, loose


# ---------------------------------------------------------------- vigilante y exclusión mutua
def _proc(pid, **info):
    return types.SimpleNamespace(
        pid=pid, as_dict=lambda attrs: {k: info.get(k) for k in attrs}, is_running=lambda: True
    )


class _Psutil:
    def __init__(self, *names):
        self.names = list(names)

    def process_iter(self, attrs=None):
        return [_proc(i, name=n) for i, n in enumerate(self.names)]


def game_lock():
    return locks.exclusive(os.path.join(settings.config_dir(), "locks"), locks.game_name(GAME))


def test_sync_refuses_when_the_real_detector_sees_the_game_open(linked, run, monkeypatch):
    put(linked.save, "a.sav", b"1")
    ps = _Psutil("MIJUEGO.EXE")
    monkeypatch.setattr(cli, "_DETECTOR", watcher.ProcessDetector(ps))
    code, _, err = run("sync", GAME)
    assert code == 1 and err.strip() == texts.SYNC_RUNNING.format(game="Mi Juego")
    assert not linked.files.get(GAME)
    ps.names.clear()
    assert run("sync", GAME)[0] == 0 and linked.files[GAME] == {"a.sav": b"1"}


def test_sync_refuses_while_another_client_process_holds_the_game(linked, run):
    put(linked.save, "a.sav", b"1")
    with game_lock():
        code, _, err = run("sync", GAME)
    assert code == 1 and err.strip() == texts.SYNC_ERRORS["busy"]
    assert not linked.files.get(GAME)


def test_sync_all_reports_the_busy_game_and_goes_on(linked, run):
    put(linked.save, "a.sav", b"1")
    with game_lock():
        code, out, err = run("sync", "--all")
    assert code == 1 and texts.SYNC_ERRORS["busy"] in err
    assert out.strip().endswith(texts.SYNC_SUMMARY.format(ok=0, c=0, e=1))


def test_run_holds_the_game_lock_while_playing_and_releases_it(linked, run, monkeypatch):
    put(linked.save, "a.sav", b"1")
    seen = []

    def fake_launch(command):
        seen.append(locks.is_locked(os.path.join(settings.config_dir(), "locks"), locks.game_name(GAME)))
        return 0

    monkeypatch.setattr(cli, "launch", fake_launch)
    assert run("run", GAME, "--", "x")[0] == 0
    assert seen == [True]
    with game_lock():  # libre al terminar
        pass


def test_run_waits_for_the_game_to_close_before_syncing(linked, run, monkeypatch):
    put(linked.save, "a.sav", b"1")
    events, answers, slept = [], iter([True, True, False]), []

    def fake_launch(command):  # el lanzador sale ya; solo desde aquí se simula el juego abierto
        monkeypatch.setattr(cli, "is_running", lambda game: events.append(("running", game)) or next(answers, False))
        return 0

    monkeypatch.setattr(cli, "launch", fake_launch)
    # solo el `time` de cli: parchear time.sleep global capta otras esperas del proceso (en Windows, sí)
    monkeypatch.setattr(cli, "time", types.SimpleNamespace(sleep=slept.append))
    real_sync = cli.SyncEngine.sync_game

    def spy_sync(self, *a, **k):
        events.append("sync")
        return real_sync(self, *a, **k)

    monkeypatch.setattr(cli.SyncEngine, "sync_game", spy_sync)
    code, out, err = run("run", GAME, "--", "x")
    assert code == 0, err
    assert out.count(texts.RUN_WAITING.format(game="Mi Juego")) == 1
    assert slept == [watcher.POLL_S]
    assert events[:5] == ["sync", *[("running", GAME)] * 3, "sync"]  # la sync final va tras el último False


def test_run_refuses_to_launch_while_the_game_is_held(linked, run, monkeypatch):
    launched = []
    monkeypatch.setattr(cli, "launch", lambda c: launched.append(c) or 0)
    with game_lock():
        code, _, err = run("run", GAME, "--", "x")
    assert code == 1 and err.strip() == texts.SYNC_ERRORS["busy"] and launched == []


def test_watch_starts_and_stops_with_ctrl_c(linked, run, monkeypatch):
    monkeypatch.setattr(cli, "_DETECTOR", watcher.ProcessDetector(_Psutil()))

    def stop(_s):
        raise KeyboardInterrupt

    monkeypatch.setattr(watcher.time, "sleep", stop)
    code, out, err = run("watch")
    assert code == 0 and err == ""
    assert out.splitlines() == [texts.WATCH_START.format(n=1), texts.WATCH_STOPPED]


def test_watch_passes_update_check_to_the_watcher(linked, run, monkeypatch):
    seen = {}

    class FakeWatcher:
        def __init__(self, *args, **kwargs):
            seen.update(kwargs)

        def start(self):
            pass

        def run(self):
            raise KeyboardInterrupt

    calls = []
    monkeypatch.setattr(cli.watcher, "Watcher", FakeWatcher)
    monkeypatch.setattr(cli.update, "check", lambda cfg, current: calls.append((cfg, current)) or "result")
    code, _, _ = run("watch")
    assert code == 0
    assert seen["update_check"]() == "result"
    assert calls == [(settings.config_dir(), cli.__version__)]


def _watch_with_fake_watcher(monkeypatch):
    started = []

    class FakeWatcher:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            started.append("start")

        def run(self):
            started.append("run")
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.watcher, "Watcher", FakeWatcher)
    return started


def test_watch_starts_when_the_hub_is_unreachable(linked, run, monkeypatch):
    # el vigilante arranca con el sistema: si el hub aún no responde, no sale; el Watcher reintenta
    def down(*a, **k):
        raise cli.HubNetworkError("sin red")

    monkeypatch.setattr(cli.hub, "check_connection", lambda *a, **k: ("connection", {}))
    monkeypatch.setattr(cli.SyncEngine, "list_games", down)
    started = _watch_with_fake_watcher(monkeypatch)
    code, out, err = run("watch")
    assert code == 0 and err == "" and started == ["start", "run"]
    assert out.splitlines()[-1] == texts.WATCH_STOPPED


def test_watch_fails_early_when_the_hub_rejects_the_games_request(linked, run, monkeypatch):
    def denied(*a, **k):
        raise cli.HubApiError(403, None)

    monkeypatch.setattr(cli.SyncEngine, "list_games", denied)
    started = _watch_with_fake_watcher(monkeypatch)
    code, out, err = run("watch")
    assert code == 1 and err.strip() and started == []


def test_watch_warns_about_games_without_process(linked, run, monkeypatch):
    linked.games[0].update({"process": None, "steam_appid": None, "path": None})
    monkeypatch.setattr(cli, "_DETECTOR", watcher.ProcessDetector(_Psutil()))
    monkeypatch.setattr(watcher.time, "sleep", lambda _s: (_ for _ in ()).throw(KeyboardInterrupt()))
    code, out, err = run("watch")
    assert code == 0 and err.strip() == texts.WATCH_NO_PROCESS.format(game="Mi Juego")
    assert out.splitlines()[0] == texts.WATCH_START.format(n=0)


@pytest.mark.skipif(sys.platform == "win32", reason="la vía por entorno es solo de Linux")
def test_watch_sees_a_steam_game_without_process_by_environment(linked, run, monkeypatch):
    linked.games[0].update({"process": None, "steam_appid": 480, "path": None})
    proton = _proc(1, name="proton", environ={"SteamAppId": "480"})
    ps = types.SimpleNamespace(process_iter=lambda attrs=None: [proton])
    monkeypatch.setattr(cli, "_DETECTOR", watcher.ProcessDetector(ps))
    monkeypatch.setattr(watcher.time, "sleep", lambda _s: (_ for _ in ()).throw(KeyboardInterrupt()))
    code, out, err = run("watch")
    assert code == 0 and err == ""
    assert out.splitlines()[:2] == [texts.WATCH_START.format(n=1), texts.WATCH_ALREADY_OPEN.format(game="Mi Juego")]


def test_watch_sees_a_windows_steam_game_without_process_by_running_appid(linked, run, monkeypatch):
    linked.games[0].update({"process": None, "steam_appid": 480, "path": None})
    monkeypatch.setattr(watcher.sys, "platform", "win32")
    monkeypatch.setattr(watcher.gameproc, "running_appid", lambda: 480)
    monkeypatch.setattr(cli, "_DETECTOR", watcher.ProcessDetector(_Psutil()))
    monkeypatch.setattr(watcher.time, "sleep", lambda _s: (_ for _ in ()).throw(KeyboardInterrupt()))
    code, out, err = run("watch")
    assert code == 0 and err == ""
    assert out.splitlines()[:2] == [texts.WATCH_START.format(n=1), texts.WATCH_ALREADY_OPEN.format(game="Mi Juego")]


def test_watch_uploads_on_close_end_to_end(linked, run, monkeypatch):
    put(linked.save, "a.sav", b"partida")
    ps = _Psutil("mijuego.exe")
    monkeypatch.setattr(cli, "_DETECTOR", watcher.ProcessDetector(ps))
    steps = []

    def sleep(_s):
        steps.append(_s)
        if len(steps) == 1:  # primera pausa: el juego ya estaba abierto al arrancar; ahora se cierra
            ps.names.clear()
        elif len(steps) >= 3:
            raise KeyboardInterrupt

    monkeypatch.setattr(watcher.time, "sleep", sleep)
    code, out, err = run("watch")
    assert code == 0, err
    lines = out.splitlines()
    assert texts.WATCH_ALREADY_OPEN.format(game="Mi Juego") in lines
    assert texts.WATCH_CLOSED.format(game="Mi Juego") in lines
    assert texts.SYNC_UPLOADED.format(game="Mi Juego", n=1) in lines and lines[-1] == texts.WATCH_STOPPED
    assert linked.files[GAME] == {"a.sav": b"partida"}
    assert [e[:2] for e in linked.events] == [("opened", GAME), ("closed", GAME)]


def test_second_watch_is_refused(linked, run):
    with locks.exclusive(os.path.join(settings.config_dir(), "locks"), "watch"):
        code, out, err = run("watch")
    assert code == 1 and out == "" and err.strip() == texts.WATCH_RUNNING


def test_watch_needs_a_link(home, run):
    code, _, err = run("watch")
    assert code == 1 and err.strip() == texts.ERR_NOT_LINKED


# ---------------------------------------------------------------- version y check-update
WHEEL_URL = "https://github.com/mcondepoGH/checkpoint/releases/download/v1.4.0/checkpoint_client-1.2.0-py3-none-any.whl"


def test_version_prints_the_installed_version_without_network(fakegithub, home, run):
    code, out, err = run("version")
    assert code == 0 and out == cli.__version__ + "\n" and err == ""
    assert fakegithub.requests == []


def test_version_and_check_update_have_the_approved_help(run, capsys):
    assert texts.HELP_VERSION == "muestra la versión instalada"
    assert texts.HELP_CHECK_UPDATE == "comprueba si hay una versión nueva (no instala nada)"
    cli.main(["--help"])
    out = capsys.readouterr().out
    assert "version" in out and texts.HELP_VERSION in out and texts.HELP_CHECK_UPDATE in out


def test_check_update_announces_a_new_version_and_how_to_update(fakegithub, home, run):
    code, out, err = run("check-update")
    assert code == 0 and err == ""
    assert out.splitlines() == [
        texts.UPDATE_AVAILABLE.format(v="1.2.0", c=cli.__version__),
        texts.UPDATE_COMMAND.format(url=WHEEL_URL),
    ]
    assert out.splitlines()[1] == f"UV_VENV_CLEAR=1 pipx install --force {WHEEL_URL}"


def test_check_update_up_to_date(fakegithub, home, run, monkeypatch):
    monkeypatch.setattr(cli, "__version__", "1.2.0")
    code, out, err = run("check-update")
    assert code == 0 and out.strip() == texts.UPDATE_UP_TO_DATE.format(v="1.2.0") and err == ""


def test_check_update_release_without_wheel_means_up_to_date(fakegithub, home, run):
    from conftest import release

    fakegithub.response = (200, release(wheels=()), {})
    code, out, err = run("check-update")
    assert code == 0 and out.strip() == texts.UPDATE_UP_TO_DATE.format(v=cli.__version__) and err == ""


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        ((403, {"message": "rate limit"}, {}), "rate_limited"),
        ((500, {}, {}), "http"),
        ((200, b"no json", {}), "invalid"),
    ],
)
def test_check_update_failure_is_reported_and_exits_1(fakegithub, home, run, response, reason):
    fakegithub.response = response
    code, out, err = run("check-update")
    assert code == 1 and out == ""
    assert err.strip() == texts.UPDATE_FAILED.format(reason=texts.UPDATE_REASONS[reason])


def test_check_update_connection_failure(home, run):  # sin fakegithub: puerto cerrado
    code, out, err = run("check-update")
    assert code == 1 and out == "" and err.strip() == texts.UPDATE_FAILED.format(reason=texts.UPDATE_REASONS["network"])


def test_check_update_works_unlinked_and_never_sends_the_key_nor_installs(fakegithub, linked, run):
    before = sorted(os.listdir(settings.config_dir()))
    code, _, _ = run("check-update")
    assert code == 0
    assert all("authorization" not in r["headers"] for r in fakegithub.requests) and len(fakegithub.requests) == 1
    assert all(KEY not in str(r) for r in fakegithub.requests)
    assert not any(r["path"].endswith(".whl") for r in fakegithub.requests)  # solo avisa: no descarga el wheel
    assert linked.requests == []  # ni habla con el hub
    assert set(os.listdir(settings.config_dir())) - set(before) <= {update.CACHE_FILE}


def test_check_update_uses_the_cache_for_six_hours(fakegithub, home, run):
    run("check-update")
    run("check-update")
    assert len(fakegithub.requests) == 1


def test_other_commands_never_check_for_updates(fakegithub, linked, run):
    put(linked.save, "a.sav", b"1")
    for argv in (("games",), ("sync", GAME), ("sync", "--all"), ("sync", GAME, "--dry-run")):
        run(*argv)
    assert fakegithub.requests == []


# ---------------------------------------------------------------- protocolo (cliente antiguo, hub antiguo, compatible)
OUTDATED = (200, {"ok": True, "device": "pc-ab12", "protocol": 5, "min_plugin_protocol": 3}, {})
OLD_HUB = (200, {"ok": True, "device": "pc-ab12"}, {})


def _line(out: str, key: str) -> str:
    return next(line for line in out.splitlines() if line.startswith(texts.STATUS_KEYS[key] + ":"))


def test_status_protocol_compatible(linked, run):
    code, out, err = run("status")
    assert code == 0 and err == "" and _line(out, "protocol") == "protocolo: 1"


def test_status_outdated_client_says_it_and_still_reports_the_rest(linked, run):
    linked.ping = OUTDATED
    code, out, err = run("status")
    assert code == 1 and err.strip() == texts.ERR_CLIENT_OUTDATED.format(min=3, n=1)
    assert err.strip() == (
        "Este cliente es demasiado antiguo para el hub (exige el protocolo 3 y este es el 1). "
        "Actualízalo; mientras tanto no se sincroniza."
    )
    assert _line(out, "connection") == "conexión: ok" and _line(out, "protocol") == "protocolo: 1"
    assert texts.STATUS_KEYS["version"] in out and texts.STATUS_KEYS["watch"] in out


def test_status_old_hub_warns_but_exits_0(linked, run):
    linked.ping = OLD_HUB
    code, out, err = run("status")
    assert code == 0 and err.strip() == texts.ERR_HUB_OLD
    assert err.strip() == (
        "El hub es de una versión antigua (no anuncia su protocolo): puede que algo no funcione. Actualiza el hub."
    )
    assert _line(out, "protocol") == "protocolo: 1"


@pytest.mark.parametrize(
    "argv",
    [
        ("sync", GAME),
        ("sync", "--all"),
        ("sync", GAME, "--dry-run"),
        ("games",),
        ("games", "--check"),
    ],
)
def test_outdated_client_refuses_every_sync_path(linked, run, argv):
    linked.ping = OUTDATED
    put(linked.save, "a.sav", b"1")
    code, out, err = run(*argv)
    assert code == 1 and err.strip() == texts.ERR_CLIENT_OUTDATED.format(min=3, n=1) and out == ""
    assert not linked.files.get(GAME) and linked.events == []


def test_outdated_client_does_not_launch_the_game_with_run(linked, run, tmp_path):
    linked.ping = OUTDATED
    marker = tmp_path / "launched"
    code, out, err = run("run", GAME, "--", sys.executable, "-c", f"open({str(marker)!r}, 'w').close()")
    assert code == 1 and err.strip() == texts.ERR_CLIENT_OUTDATED.format(min=3, n=1)
    assert not marker.exists() and linked.events == []


def test_outdated_client_watch_does_not_start(linked, run):
    linked.ping = OUTDATED
    code, out, err = run("watch")
    assert code == 1 and err.strip() == texts.ERR_CLIENT_OUTDATED.format(min=3, n=1) and out == ""
    assert not locks.is_locked(os.path.join(settings.config_dir(), "locks"), locks.WATCH)


def test_old_hub_warns_and_run_still_launches(linked, run, tmp_path):
    linked.ping = OLD_HUB
    marker = tmp_path / "launched"
    code, _, err = run("run", GAME, "--", sys.executable, "-c", f"open({str(marker)!r}, 'w').close()")
    assert code == 0 and texts.ERR_HUB_OLD in err and marker.exists()


def test_client_protocol_is_the_integer_documented():
    from checkpoint_client import PROTOCOL

    assert PROTOCOL == 1 and isinstance(PROTOCOL, int) and not isinstance(PROTOCOL, bool)


# ---------------------------------------------------------------- update (Linux: pipx)
import hashlib  # noqa: E402
import io  # noqa: E402
import urllib.error  # noqa: E402

from checkpoint_client.install import pipx as pipx_mod  # noqa: E402
from checkpoint_client.install import systemd  # noqa: E402

NEW_WHEEL = "checkpoint_client-1.2.0-py3-none-any.whl"
NEW_BODY = b"wheel nuevo"
NEW_SHA = hashlib.sha256(NEW_BODY).hexdigest()
REL = "https://github.com/mcondepoGH/checkpoint/releases/download/v1.4.0/"


class Net:
    """Sustituye al opener https de descargas y registra lo pedido."""

    def __init__(self, files):
        self.files, self.urls = files, []

    def open(self, req, timeout=None):
        self.urls.append(req.full_url)
        item = self.files[req.full_url]
        if isinstance(item, Exception):
            raise item
        return io.BytesIO(item)


class Env:
    def __init__(self):
        self.pipx_calls, self.restarts, self.asked = [], [], []
        self.pipx_error = None
        self.restart_result = True
        self.restart_error = None
        self.installed_files = None


@pytest.fixture
def upd(fakegithub, home, monkeypatch):
    """Escenario feliz: Release con wheel 1.2.0 + .sha256, cliente 1.0.0 con pipx, unidad activa, usuario dice «s»."""
    fakegithub.response = (200, __import__("conftest").release(sha256=True), {})
    e = Env()
    e.net = Net({REL + NEW_WHEEL: NEW_BODY, REL + NEW_WHEEL + ".sha256": f"{NEW_SHA}  {NEW_WHEEL}\n".encode()})
    monkeypatch.setattr(update, "_DOWNLOADER", e.net)
    monkeypatch.setattr(cli, "__version__", "1.0.0")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(pipx_mod, "is_pipx_install", lambda *a, **k: True)

    def fake_install(wheel, **k):
        e.pipx_calls.append(wheel)
        e.installed_files = Path(wheel).read_bytes()  # el wheel existe y es el verificado
        if e.pipx_error:
            raise pipx_mod.PipxError(e.pipx_error)

    def fake_restart(*a, **k):
        e.restarts.append(1)
        if e.restart_error:
            raise systemd.InstallError(e.restart_error)
        return e.restart_result

    monkeypatch.setattr(pipx_mod, "install_wheel", fake_install)
    monkeypatch.setattr(systemd, "restart", fake_restart)

    def fake_input(prompt=""):
        e.asked.append(prompt)
        return e.answer

    e.answer = "s"
    monkeypatch.setattr("builtins.input", fake_input)
    return e


def test_update_has_the_approved_help(run, capsys):
    cli.main(["--help"])
    assert "update" in capsys.readouterr().out
    cli.main(["update", "--help"])
    assert texts.HELP_UPDATE_YES in capsys.readouterr().out


def test_update_confirms_with_s_downloads_verifies_installs_and_restarts(upd, fakegithub, run):
    code, out, err = run("update")
    assert code == 0 and err == ""
    assert upd.asked == [texts.UPDATE_ASK]
    assert upd.pipx_calls and upd.pipx_calls[0].endswith(NEW_WHEEL) and upd.installed_files == NEW_BODY
    assert upd.restarts == [1]
    lines = out.splitlines()
    assert texts.UPDATE_AVAILABLE.format(v="1.2.0", c="1.0.0") in lines
    assert texts.UPDATE_DONE.format(v="1.2.0") in lines and texts.UPDATE_RESTARTED in lines
    assert not Path(upd.pipx_calls[0]).exists()  # el temporal se borra


@pytest.mark.parametrize("answer", ["", "n", "N", "no", "x", "quizá"])
def test_update_anything_but_yes_cancels_and_changes_nothing(upd, run, answer):
    upd.answer = answer
    code, out, err = run("update")
    assert code == 0 and texts.UPDATE_CANCELLED in out
    assert upd.pipx_calls == [] and upd.restarts == [] and upd.net.urls == []


@pytest.mark.parametrize("answer", ["s", "S", "sí", "si", "y", "yes", " s "])
def test_update_accepts_the_yes_answers(upd, run, answer):
    upd.answer = answer
    assert run("update")[0] == 0 and len(upd.pipx_calls) == 1


def test_update_closed_stdin_cancels(upd, run, monkeypatch):
    def eof(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    code, out, _ = run("update")
    assert code == 0 and texts.UPDATE_CANCELLED in out and upd.pipx_calls == []


def test_update_yes_does_not_ask(upd, run):
    code, out, err = run("update", "--yes")
    assert code == 0 and upd.asked == [] and len(upd.pipx_calls) == 1


def test_update_without_new_version_says_so_and_exits_0(upd, run, monkeypatch):
    monkeypatch.setattr(cli, "__version__", "1.2.0")
    code, out, err = run("update")
    assert code == 0 and out.strip() == texts.UPDATE_UP_TO_DATE.format(v="1.2.0")
    assert upd.asked == [] and upd.pipx_calls == [] and upd.net.urls == []


def test_update_ignores_a_prerelease(upd, fakegithub, run):
    fakegithub.response = (200, __import__("conftest").release(prerelease=True, sha256=True), {})
    code, out, _ = run("update", "--yes")
    assert code == 0 and texts.UPDATE_UP_TO_DATE.format(v="1.0.0") in out and upd.pipx_calls == []


def test_update_always_queries_fresh_not_the_cache(upd, fakegithub, run):
    run("check-update")  # llena la caché
    run("update", "--yes")
    assert len(fakegithub.requests) == 2


def test_update_does_not_touch_config_or_link(upd, linked, run):
    before = {n: (Path(settings.config_dir()) / n).read_bytes() for n in os.listdir(settings.config_dir())}
    run("update", "--yes")
    after = {n: (Path(settings.config_dir()) / n).read_bytes() for n in before}
    assert after == before and linked.requests == []


def test_update_missing_sha256_installs_nothing(upd, fakegithub, run):
    fakegithub.response = (200, __import__("conftest").release(sha256=False), {})
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_NO_SHA256
    assert upd.pipx_calls == [] and upd.restarts == [] and upd.net.urls == []


def test_update_sha256_mismatch_installs_nothing(upd, run):
    upd.net.files[REL + NEW_WHEEL + ".sha256"] = f"{'0' * 64}  {NEW_WHEEL}\n".encode()
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_SHA_MISMATCH
    assert upd.pipx_calls == [] and upd.restarts == []


def test_update_non_https_wheel_is_not_an_update_and_is_never_downloaded(upd, fakegithub, run):
    rel = __import__("conftest").release(sha256=True)
    for a in rel["assets"]:
        if a["name"] == NEW_WHEEL:
            a["browser_download_url"] = "http://evil/" + NEW_WHEEL
    fakegithub.response = (200, rel, {})
    code, out, err = run("update", "--yes")
    assert code == 0 and texts.UPDATE_UP_TO_DATE.format(v="1.0.0") in out
    assert upd.net.urls == [] and upd.pipx_calls == []


def test_update_non_https_sha256_counts_as_missing(upd, fakegithub, run):
    rel = __import__("conftest").release(sha256=True)
    for a in rel["assets"]:
        if a["name"].endswith(".sha256"):
            a["browser_download_url"] = "http://evil/x.sha256"
    fakegithub.response = (200, rel, {})
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_NO_SHA256 and upd.net.urls == []


def test_update_download_network_error(upd, run):
    upd.net.files[REL + NEW_WHEEL] = urllib.error.URLError("sin red")
    code, out, err = run("update", "--yes")
    assert code == 1 and out.count("\n") >= 1
    assert err.strip() == texts.UPDATE_DOWNLOAD_FAILED.format(reason=texts.UPDATE_REASONS["network"])
    assert upd.pipx_calls == [] and upd.restarts == []


def test_update_query_error_exits_1(upd, fakegithub, run):
    fakegithub.response = (500, {}, {})
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_FAILED.format(reason=texts.UPDATE_REASONS["http"])
    assert upd.pipx_calls == []


def test_update_not_pipx_warns_with_the_manual_command_and_touches_nothing(upd, run, monkeypatch):
    monkeypatch.setattr(pipx_mod, "is_pipx_install", lambda *a, **k: False)
    code, out, err = run("update", "--yes")
    cmd = texts.UPDATE_COMMAND.format(url=REL + NEW_WHEEL)
    assert code == 1 and err.strip() == texts.UPDATE_NOT_PIPX.format(command=cmd)
    assert upd.asked == [] and upd.net.urls == [] and upd.pipx_calls == [] and upd.restarts == []


def test_update_pipx_failure_reports_exits_1_and_does_not_restart(upd, run):
    upd.pipx_error = "boom"
    code, out, err = run("update", "--yes")
    cmd = texts.UPDATE_COMMAND.format(url=REL + NEW_WHEEL)
    assert code == 1 and err.strip() == texts.UPDATE_PIPX_FAILED.format(reason="boom", command=cmd)
    assert cmd in err
    assert upd.restarts == [] and texts.UPDATE_DONE.format(v="1.2.0") not in out


def test_update_without_unit_does_not_say_restarted(upd, run):
    upd.restart_result = False
    code, out, err = run("update", "--yes")
    assert code == 0 and texts.UPDATE_DONE.format(v="1.2.0") in out and texts.UPDATE_RESTARTED not in out


def test_update_restart_failure_is_reported_after_installing(upd, run):
    upd.restart_error = "Job failed"
    code, out, err = run("update", "--yes")
    assert code == 1 and len(upd.pipx_calls) == 1
    assert err.strip() == texts.UPDATE_RESTART_FAILED.format(reason="Job failed")
    assert texts.UPDATE_DONE.format(v="1.2.0") in out


def test_update_on_other_os_is_unsupported(upd, run, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    code, out, err = run("update", "--yes")
    assert code == 1 and err.strip() == texts.UPDATE_UNSUPPORTED_OS


# ---------------------------------------------------------------- status avisa de versión nueva
@pytest.fixture
def check_stub(monkeypatch):
    calls = []

    def stub(result):
        def fake(cfg, current, **kw):
            calls.append((cfg, current))
            if isinstance(result, Exception):
                raise result
            return {"current": current, "latest": None, "wheel_url": None, "reason": None, **result}

        monkeypatch.setattr(update, "check", fake)
        return calls

    return stub


def test_status_announces_a_new_version_as_the_last_line(linked, run, check_stub):
    calls = check_stub({"state": "available", "latest": "9.9.9"})
    code, out, err = run("status")
    assert code == 0 and err == "" and len(calls) == 1
    last = out.splitlines()[-1]
    assert last == texts.UPDATE_NOTICE.format(v="9.9.9", c=cli.__version__)
    assert "checkpoint-client update" in last


@pytest.mark.parametrize("res", [{"state": "up_to_date"}, {"state": "error", "reason": "network"}, RuntimeError("x")])
def test_status_says_nothing_when_up_to_date_or_the_check_fails(linked, run, check_stub, res):
    check_stub(res)
    code, out, err = run("status")
    assert code == 0 and err == ""
    assert texts.UPDATE_HINT not in out and "versión nueva" not in out
    assert out.splitlines()[-1].startswith(texts.STATUS_KEYS["version"])


def test_status_without_network_keeps_its_exit_code(linked, run):
    """Sin `check_stub`: la consulta real va al puerto cerrado del autouse y `status` sale igual."""
    code, out, err = run("status")
    assert code == 0 and err == "" and texts.UPDATE_HINT not in out


def test_status_new_version_does_not_change_the_exit_code_when_unreachable(linked, run, check_stub):
    check_stub({"state": "available", "latest": "9.9.9"})
    linked.ping = (500, {}, {})
    code, out, _ = run("status")
    assert code == 1 and out.splitlines()[-1].endswith(texts.UPDATE_HINT)


def test_status_uses_the_cache_and_a_fresh_install_is_unlinked_safe(home, run, check_stub):
    check_stub({"state": "available", "latest": "9.9.9"})
    code, out, _ = run("status")  # sin vincular: sigue avisando y el código es el de siempre
    assert code == 1 and out.splitlines()[-1].endswith(texts.UPDATE_HINT)


# ---------------------------------------------------------------- link --pause-on-error (instalador de Windows)
def test_link_pause_on_error_waits_enter_with_tty(home, run, monkeypatch):
    asked = tty(monkeypatch, True)
    code, _, err = run("link", "http://127.0.0.1:1", "--pause-on-error")
    assert code == 1 and err != "" and asked == [texts.PRESS_ENTER_TO_CLOSE]


def test_link_pause_on_error_ctrl_c_also_pauses(fakehub, home, run, monkeypatch):
    asked = tty(monkeypatch, True)

    def boom(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(hub, "pair", boom)
    assert run("link", fakehub.url, "--pause-on-error")[0] == 1
    assert asked == [texts.PRESS_ENTER_TO_CLOSE]


def test_link_pause_on_error_no_tty_does_not_wait(home, run, monkeypatch):
    asked = tty(monkeypatch, False)
    assert run("link", "http://127.0.0.1:1", "--pause-on-error")[0] == 1
    assert asked == []


def test_link_error_without_option_does_not_wait(home, run, monkeypatch):
    asked = tty(monkeypatch, True)
    assert run("link", "http://127.0.0.1:1")[0] == 1
    assert asked == []


def test_link_pause_on_error_success_does_not_wait(fakehub, home, run, monkeypatch):
    asked = tty(monkeypatch, True)
    fakehub.script = [ACCEPTED]
    assert run("link", fakehub.url, "--no-install", "--pause-on-error")[0] == 0
    assert asked == []  # ni la pausa ni «¿Instalar el arranque automático?»
