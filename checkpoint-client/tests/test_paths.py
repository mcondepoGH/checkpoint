"""Validación de rutas de Windows y selector de plataforma. Las reglas de Linux y del manifiesto del hub se prueban
en `checkpoint-core/tests` (fuente única)."""

import os
import sys
from pathlib import Path

import pytest

from checkpoint_client import paths


@pytest.fixture
def h(home):
    """Directorio personal falso. Los tests que lo usan son del validador POSIX (`/home/...`, enlaces, `/etc`): en
    Windows no tienen sentido (sus rutas son `C:\\...`, que se prueban más abajo) y se saltan."""
    if sys.platform == "win32":
        pytest.skip("validador POSIX: en Windows se prueba el de Windows")
    return home


# --- Rutas Windows (puro texto: corren en cualquier SO) ---

WHOME = "C:\\Users\\Ana"


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("D:/Juegos/Hades", "D:/Juegos/Hades"),
        ("d:\\Juegos\\Hades", "D:/Juegos/Hades"),
        ("C:/Users/Ana/Saved Games/Hades", "C:/Users/Ana/Saved Games/Hades"),
        ("C:\\Users\\Ana\\Documents\\My Games\\X", "C:/Users/Ana/Documents/My Games/X"),
        ("C:/Users/Ana/AppData/Local/Juego", "C:/Users/Ana/AppData/Local/Juego"),
        ("C:/Users/Ana/AppData/Roaming/Juego/", "C:/Users/Ana/AppData/Roaming/Juego"),
        ("E://Juegos//./Hades/", "E:/Juegos/Hades"),
        ("C:/Users/Otro/Juego", "C:/Users/Otro/Juego"),
        ("D:/SteamLibrary/steamapps/common/X", "D:/SteamLibrary/steamapps/common/X"),
        ("C:/Windows.old2/x", "C:/Windows.old2/x"),
    ],
)
def test_windows_valid_paths_are_normalized(raw, expected):
    assert paths.validate_windows_game_path(raw, WHOME) == expected


@pytest.mark.parametrize(
    "raw",
    [
        None, "", 5, b"C:/x", "C:", "C:/", "C:\\", "C:juego", "C:x/y", "relativa/ruta", "\\juego", "/juego",
        "~/saves", "1:/x", "CC:/x", "C:/a\0b", "C:/a\nb", "C:/" + "a/" * 600,  # no absolutas o malformadas
        "//servidor/recurso/x", "\\\\servidor\\recurso\\x", "\\\\?\\C:\\x", "\\\\.\\C:\\x", "//?/C:/x",  # UNC y prefijos
        "C:/x/../y", "C:\\x\\..\\y", "C:/..", "C:/x/..", "C:/x/%2e%2e/y" + "/..",  # traversal
        "C:/a<b", "C:/a>b", 'C:/a"b', "C:/a|b", "C:/a?b", "C:/a*b", "C:/x/a:b", "C:/x/f.txt:ads",  # caracteres y ADS
        "C:/x/con", "C:/x/NUL.txt", "C:/x/com1", "C:/x/LPT9", "C:/x/aux", "C:/x/prn",  # nombres reservados
        "C:/x/fin.", "C:/x/fin ", "C:/x /y",  # punto o espacio final
    ],
)  # fmt: skip
def test_windows_malformed_paths_are_rejected(raw):
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_windows_game_path(raw, WHOME)


@pytest.mark.parametrize(
    "raw",
    [
        "C:/Windows", "c:\\windows\\system32", "D:/Windows/x", "C:/Program Files", "C:/Program Files/Juego",
        "C:/Program Files (x86)", "C:/ProgramData", "C:/ProgramData/x", "C:/Users", "C:/Users/Ana", "C:/Users/Ana/",
        "C:/$Recycle.Bin/x", "C:/System Volume Information", "C:/Recovery", "C:/Boot",
        "C:/Users/Ana/AppData", "C:/Users/Ana/AppData/Local", "C:/Users/Ana/AppData/Roaming",
        "C:/Users/Ana/AppData/LocalLow", "C:/USERS/ANA/APPDATA/LOCAL",  # sin distinguir mayúsculas
    ],
)  # fmt: skip
def test_windows_protected_paths_are_forbidden(raw):
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_windows_game_path(raw, WHOME)


@pytest.mark.parametrize(
    "raw",
    [
        "C:\\Users\\Ana\\Documents", "C:\\Users\\Ana\\Desktop", "C:\\Users\\Ana\\Downloads",
        "C:\\Users\\Ana\\Music", "C:\\Users\\Ana\\Pictures", "C:\\Users\\Ana\\Videos",
        "C:\\Users\\Ana\\Saved Games", "C:\\USERS\\ANA\\DOCUMENTS", "c:/users/ana/saved games/",
    ],
)  # fmt: skip
def test_windows_personal_folders_are_forbidden(raw):
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_windows_game_path(raw, WHOME)


@pytest.mark.parametrize("raw", ["C:\\Users\\Ana\\Saved Games\\Juego", "C:\\Users\\Ana\\Documents\\My Games\\X"])
def test_windows_personal_folder_subfolders_are_allowed(raw):
    assert paths.validate_windows_game_path(raw, WHOME) == raw.replace("\\", "/")


def test_windows_protected_param_and_its_parents_and_children():
    prot = ["C:\\Users\\Ana\\AppData\\Roaming\\Checkpoint"]
    for bad in ("C:/Users/Ana/AppData/Roaming/Checkpoint", "C:/Users/Ana/AppData/Roaming/checkpoint/cfg"):
        with pytest.raises(paths.PathNotAllowed):
            paths.validate_windows_game_path(bad, WHOME, prot)
    ok = "C:/Users/Ana/AppData/Roaming/OtroJuego"
    assert paths.validate_windows_game_path(ok, WHOME, prot) == ok


def test_windows_home_unknown_still_protects_system():
    assert paths.validate_windows_game_path("D:/Juegos/X", None) == "D:/Juegos/X"
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_windows_game_path("C:/Windows/x", None)


def test_windows_validation_does_not_change_posix_behavior(h):
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path("C:/Juegos/X", h)  # sigue sin ser una ruta POSIX


# --- Selector de plataforma (`validate_for_platform`): en Linux se fuerza el camino de Windows con `platform` ---


@pytest.fixture
def win_fs(monkeypatch):
    """Sistema de ficheros de Windows simulado: sin enlaces y con la ruta real igual a la pedida."""
    monkeypatch.setattr(paths, "_win_realpath", lambda p: str(p).replace("/", "\\"))
    monkeypatch.setattr(paths, "_win_islink", lambda p: False)
    monkeypatch.setattr(paths, "_win_isjunction", lambda p: False)


def _win(raw, protected=(), home=WHOME):
    return paths.validate_for_platform(raw, Path(home), [Path(x) for x in protected], platform="win32")


@pytest.mark.parametrize("raw", ["D:\\Juegos\\Hades", "d:/Juegos/Hades", "C:\\Users\\Ana\\Saved Games\\X"])
def test_selector_windows_accepts_valid_paths(win_fs, raw):
    got = _win(raw)
    assert str(got).replace("\\", "/").lower() == raw.replace("\\", "/").lower()


@pytest.mark.parametrize(
    "raw",
    [
        "C:\\Windows\\System32", "c:/windows", "C:\\Program Files\\X", "C:\\Users\\Ana", "C:\\Users", "C:\\",
        "C:\\Users\\Ana\\AppData\\Local", "\\\\srv\\share\\x", "//?/C:/Juegos", "C:\\Juegos\\..\\Windows",
        "/home/ana/Games/x", "relativa\\x",
    ],
)  # fmt: skip
def test_selector_windows_rejects(win_fs, raw):
    with pytest.raises(paths.PathNotAllowed):
        _win(raw)


def test_selector_windows_rejects_protected_ignoring_case(win_fs):
    prot = ["C:\\Users\\Ana\\AppData\\Roaming\\Checkpoint"]
    for raw in (prot[0].upper(), "c:/users/ana/appdata/roaming/checkpoint/sub", "C:\\Users\\Ana\\AppData\\Roaming"):
        with pytest.raises(paths.PathNotAllowed):
            _win(raw, prot)


def test_selector_windows_rejects_links_and_junctions(win_fs, monkeypatch):
    monkeypatch.setattr(paths, "_win_islink", lambda p: True)
    with pytest.raises(paths.PathNotAllowed):
        _win("D:\\Juegos\\X")
    monkeypatch.setattr(paths, "_win_islink", lambda p: False)
    monkeypatch.setattr(paths, "_win_isjunction", lambda p: True)
    with pytest.raises(paths.PathNotAllowed):
        _win("D:\\Juegos\\X")


def test_selector_windows_revalidates_the_real_path(win_fs, monkeypatch):
    monkeypatch.setattr(paths, "_win_realpath", lambda p: "C:\\Windows\\System32")  # nombre corto / ruta resuelta
    with pytest.raises(paths.PathNotAllowed):
        _win("D:\\Juegos\\X")


def test_selector_windows_accepts_real_path_with_device_prefix(win_fs, monkeypatch):
    monkeypatch.setattr(paths, "_win_realpath", lambda p: "\\\\?\\D:\\Juegos\\X")
    assert str(_win("D:\\Juegos\\X")).replace("\\", "/") == "D:/Juegos/X"


@pytest.mark.skipif(sys.platform == "win32", reason="rutas POSIX reales: en Windows no existen")
def test_selector_posix_unchanged(tmp_path):
    ok = tmp_path / "home" / "Games" / "x"
    ok.mkdir(parents=True)
    got = paths.validate_for_platform(str(ok), tmp_path / "home", platform="linux")
    assert got == Path(os.path.realpath(ok))
    for bad in ("/etc", "D:\\Juegos\\X"):
        with pytest.raises(paths.PathNotAllowed):
            paths.validate_for_platform(bad, tmp_path / "home", platform="linux")


def test_selector_defaults_to_sys_platform(monkeypatch):
    monkeypatch.setattr(paths.sys, "platform", "win32")
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_for_platform("/etc", Path(WHOME))  # una ruta POSIX no vale en Windows
    monkeypatch.setattr(paths.sys, "platform", "linux")
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_for_platform("C:\\Juegos", Path("/home/ana"))


def test_under_for_platform():
    assert paths.under_for_platform("C:/Users/Ana/Juegos/x", "c:\\users\\ana", "win32")
    assert paths.under_for_platform("c:/users/ana", "C:/Users/Ana/", "win32")
    assert not paths.under_for_platform("C:/Users/Ana2/x", "C:/Users/Ana", "win32")
    assert not paths.under_for_platform("D:/x", "C:/Users/Ana", "win32")
    assert not paths.under_for_platform("//srv/x", "C:/Users/Ana", "win32")
    assert paths.under_for_platform("/home/a/x", "/home/a", "linux")
    assert not paths.under_for_platform("/home/ab", "/home/a", "linux")
