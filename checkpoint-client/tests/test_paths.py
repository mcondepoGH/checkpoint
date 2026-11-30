"""Validación de rutas Linux: la ruta y el manifiesto que da el hub son DATOS NO CONFIABLES."""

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


@pytest.mark.parametrize(
    "raw",
    [
        None, "", 5, "relativa/ruta", "~/saves", "/home/u/../etc", "/a\0b",  # no válidas
        "/", "/home", "/etc", "/etc/ssh", "/usr/share/x", "/boot", "/dev/shm", "/proc/1", "/sys/x", "/bin", "/lib64/x",
        "/tmp", "/var", "/opt", "/run", "/mnt", "/media", "/srv", "/root",
    ],
)  # fmt: skip
def test_forbidden_or_malformed_paths(h, raw):
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(raw, h)


def test_home_and_its_parents_are_forbidden(h):
    for p in (h, h.parent, "/home/otrousuario"):
        with pytest.raises(paths.PathNotAllowed):
            paths.validate_game_path(str(p), h)


@pytest.mark.parametrize("sub", [".config", ".local", ".local/share", ".cache", ".var", ".var/app", ".steam"])
def test_home_system_folders_cannot_be_a_game_folder(h, sub):
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / sub), h)


def test_folders_inside_home_system_dirs_are_allowed(h):
    # Los guardados reales viven ahí: Proton, Flatpak, XDG...
    for sub in (".local/share/Celeste/Saves", ".config/unity3d/Studio/Game", ".steam/steam/steamapps/compatdata/1/pfx"):
        assert paths.validate_game_path(str(h / sub), h) == h / sub


def test_normal_game_folder_is_ok_even_if_missing(h):
    assert paths.validate_game_path(str(h / "Games" / "saves"), h) == h / "Games" / "saves"
    assert paths.validate_game_path(str(h / "Games/./saves//x"), h) == h / "Games" / "saves" / "x"


def test_mnt_children_are_ok_but_not_system_trees(tmp_path, h):
    assert paths.validate_game_path("/mnt/disco/saves", h) == Path("/mnt/disco/saves")
    assert paths.validate_game_path("/media/u/USB/saves", h) == Path("/media/u/USB/saves")


def test_symlinked_game_folder_rejected(h, tmp_path):
    real = h / "real"
    real.mkdir()
    (h / "enlace").symlink_to(real)
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / "enlace"), h)


def test_symlinked_parent_into_forbidden_tree_rejected(h):
    (h / "jugo").symlink_to("/etc")
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / "jugo" / "ssh"), h)


def test_protected_dirs_cannot_be_or_contain_a_game(h):
    cfg = h / ".config" / "checkpoint-client"
    cfg.mkdir(parents=True)
    for p in (cfg, cfg / "sub", h / ".config"):
        with pytest.raises(paths.PathNotAllowed):
            paths.validate_game_path(str(p), h, protected=[cfg])


# ---- rutas relativas del manifiesto
@pytest.mark.parametrize("rel", ["a.sav", "a/b/c.sav", "con espacio/ñ.dat", "a\\b.sav"])
def test_validate_rel_ok(rel):
    assert paths.validate_rel(rel) == rel.replace("\\", "/")


@pytest.mark.parametrize(
    "rel", ["", None, "/abs", "../x", "a/../b", "a//b", "./a", "a/./b", "a\0b", "x" * 1025, "a/" + "y" * 256]
)
def test_validate_rel_rejects(rel):
    with pytest.raises(paths.BadManifest):
        paths.validate_rel(rel)


def _e(path, size=1, sha="a" * 64, mtime=1):
    return {"path": path, "sha256": sha, "size": size, "mtime": mtime}


def test_parse_hub_manifest_normalizes():
    out = paths.parse_hub_manifest([_e("a.sav", sha="A" * 64, mtime=2.7)], 10, 100)
    assert out == [{"path": "a.sav", "sha256": "a" * 64, "size": 1, "mtime": 2}]


@pytest.mark.parametrize(
    "raw",
    [
        None, [], "x", [5], [_e("a", sha="zz")], [_e("a", size=-1)], [_e("a", size=101)], [_e("a", size=True)],
        [_e("a", mtime=-1)], [_e("a"), _e("a")], [_e("a"), _e("a/b")], [_e("../a")],
    ],
)  # fmt: skip
def test_parse_hub_manifest_rejects(raw):
    with pytest.raises(paths.BadManifest):
        paths.parse_hub_manifest(raw, 10, 100)


def test_parse_hub_manifest_limits_file_count():
    with pytest.raises(paths.BadManifest):
        paths.parse_hub_manifest([_e(f"f{i}") for i in range(3)], 2, 100)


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
    assert paths.validate_rel("a\\b/c") == "a/b/c"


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
