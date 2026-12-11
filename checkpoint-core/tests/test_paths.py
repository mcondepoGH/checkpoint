"""Validación de rutas (POSIX): la ruta de la carpeta del juego y el manifiesto del hub son DATOS NO CONFIABLES."""

import sys
from pathlib import Path

import pytest

from checkpoint_core import paths
from checkpoint_core.manifest import BadManifest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="validador POSIX")


@pytest.fixture
def h(tmp_path):
    """Directorio personal falso."""
    home = tmp_path / "home"
    home.mkdir()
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


@pytest.mark.parametrize(
    "sub", [".config", ".local", ".local/share", ".cache", ".var", ".var/app", ".steam", "homebrew"]
)
def test_home_system_folders_cannot_be_a_game_folder(h, sub):
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / sub), h)


def test_folders_inside_home_system_dirs_are_allowed(h):
    for sub in (
        ".local/share/Celeste/Saves",
        ".config/unity3d/Studio/Game",
        ".steam/steam/steamapps/compatdata/1/pfx",
        "homebrew/data/Juego",
    ):
        assert paths.validate_game_path(str(h / sub), h) == h / sub


def test_normal_game_folder_is_ok_even_if_missing(h):
    assert paths.validate_game_path(str(h / "Games" / "saves"), h) == h / "Games" / "saves"
    assert paths.validate_game_path(str(h / "Games/./saves//x"), h) == h / "Games" / "saves" / "x"


def test_mnt_children_are_ok(h):
    assert paths.validate_game_path("/mnt/disco/saves", h) == Path("/mnt/disco/saves")
    assert paths.validate_game_path("/media/u/USB/saves", h) == Path("/media/u/USB/saves")
    assert paths.validate_game_path("/run/media/mmcblk0p1/steamapps/compatdata/5/x", h) == Path(
        "/run/media/mmcblk0p1/steamapps/compatdata/5/x"
    )


def test_odd_but_legit_names(h):
    p = str(h / "ñandú ácido's & co: 1/save")
    assert str(paths.validate_game_path(p, h)) == p


def test_symlinked_game_folder_rejected(h):
    real = h / "real"
    real.mkdir()
    (h / "enlace").symlink_to(real)
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / "enlace"), h)


def test_symlink_to_home_rejected(h):
    (h / "link_to_home").symlink_to(h)
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / "link_to_home"), h)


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


def test_keep_around_itself_and_parents_rejected_children_ok(h, tmp_path):
    lib = tmp_path / "sd" / "SteamLibrary"
    for bad in (lib, lib.parent):
        with pytest.raises(paths.PathNotAllowed):
            paths.validate_game_path(str(bad), h, keep_around=[lib])
    sub = lib / "steamapps" / "compatdata" / "5" / "pfx"
    assert paths.validate_game_path(str(sub), h, keep_around=[lib]) == sub
    assert paths.validate_game_path(str(lib), h) == lib  # sin keep_around, se acepta


def test_keep_around_checked_against_real_path(h, tmp_path):
    lib = tmp_path / "sd" / "SteamLibrary"
    lib.mkdir(parents=True)
    (h / "acceso").symlink_to(tmp_path / "sd")
    with pytest.raises(paths.PathNotAllowed):  # el padre real de `lib` vía un enlace en un ancestro
        paths.validate_game_path(str(h / "acceso" / "SteamLibrary"), h, keep_around=[lib])
    with pytest.raises(paths.PathNotAllowed):  # keep_around dado como enlace: se compara su ruta real
        paths.validate_game_path(str(lib), h, keep_around=[h / "acceso" / "SteamLibrary"])
    ok = paths.validate_game_path(str(h / "acceso" / "SteamLibrary" / "x"), h, keep_around=[lib])
    assert ok == lib / "x"


def test_under():
    assert paths.under("/a/b", "/a") and paths.under("/a", "/a") and paths.under("/a/b", "/a/")
    assert not paths.under("/ab", "/a")


# ---- rutas relativas del manifiesto
@pytest.mark.parametrize("rel", ["a.sav", "a/b/c.sav", "con espacio/ñ.dat", "a\\b.sav"])
def test_validate_rel_ok(rel):
    assert paths.validate_rel(rel) == rel.replace("\\", "/")


@pytest.mark.parametrize(
    "rel", ["", None, "/abs", "../x", "a/../b", "a//b", "./a", "a/./b", "a\0b", "x" * 1025, "a/" + "y" * 256]
)
def test_validate_rel_rejects(rel):
    with pytest.raises(BadManifest):
        paths.validate_rel(rel)


XDG_EN = ["Documents", "Desktop", "Downloads", "Music", "Pictures", "Videos", "Templates", "Public"]


@pytest.mark.parametrize("sub", XDG_EN)
def test_xdg_personal_folders_cannot_be_a_game_folder(h, sub):
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / sub), h)


def test_folders_inside_xdg_personal_folders_are_allowed(h):
    p = h / "Documents" / "My Games" / "X"
    assert paths.validate_game_path(str(p), h) == p


def _user_dirs(h, text):
    (h / ".config").mkdir(exist_ok=True)
    (h / ".config" / "user-dirs.dirs").write_text(text, encoding="utf-8")


def test_localized_xdg_dir_from_user_dirs_is_protected(h):
    _user_dirs(h, '# comentario\nXDG_DOCUMENTS_DIR="$HOME/Documentos"\nXDG_MUSIC_DIR="$HOME/Música"\n')
    for bad in ("Documentos", "Música"):
        with pytest.raises(paths.PathNotAllowed):
            paths.validate_game_path(str(h / bad), h)
    assert paths.validate_game_path(str(h / "Documentos" / "Juego"), h) == h / "Documentos" / "Juego"


def test_user_dirs_absolute_path_inside_home(h):
    _user_dirs(h, f'XDG_DOWNLOAD_DIR="{h}/Descargas"\n')
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / "Descargas"), h)


def test_user_dirs_missing_or_garbage_is_tolerated(h):
    assert paths.validate_game_path(str(h / "Games" / "X"), h) == h / "Games" / "X"
    _user_dirs(h, "basura\n=\nXDG_=\n\x00\xff no es una línea\nXDG_DOCUMENTS_DIR=sin comillas\n")
    assert paths.validate_game_path(str(h / "Games" / "X"), h) == h / "Games" / "X"


def test_user_dirs_unreadable_is_tolerated(h):
    (h / ".config").mkdir()
    (h / ".config" / "user-dirs.dirs").mkdir()  # leerlo da error
    assert paths.validate_game_path(str(h / "Games" / "X"), h) == h / "Games" / "X"


def test_user_dirs_disabled_entry_does_not_block_home_contents(h):
    _user_dirs(h, 'XDG_DESKTOP_DIR="$HOME/"\nXDG_PUBLICSHARE_DIR="$HOME"\n')
    assert paths.validate_game_path(str(h / "Games" / "X"), h) == h / "Games" / "X"


def test_user_dirs_entry_outside_home_is_ignored(h):
    _user_dirs(h, 'XDG_DOCUMENTS_DIR="/srv/x"\nXDG_MUSIC_DIR="/etc/y"\n')
    assert paths.validate_game_path("/srv/x", h) == Path("/srv/x")  # fuera del home: user-dirs no la protege
    assert paths.validate_game_path(str(h / "Games" / "X"), h) == h / "Games" / "X"


def test_user_dirs_homex_prefix_is_not_home(h):
    _user_dirs(h, 'XDG_DOCUMENTS_DIR="$HOMEX/y"\n')
    assert paths._xdg_user_dirs(str(h)) == []
    assert paths.validate_game_path(str(h / "X" / "y"), h) == h / "X" / "y"


def test_user_dirs_dotdot_inside_is_normalized(h):
    _user_dirs(h, 'XDG_DOCUMENTS_DIR="$HOME/a/../Documentos"\n')
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / "Documentos"), h)


def test_user_dirs_dotdot_escaping_home_is_ignored(h):
    _user_dirs(h, 'XDG_DOCUMENTS_DIR="$HOME/../x"\n')
    assert paths._xdg_user_dirs(str(h)) == []


def test_user_dirs_invalid_bytes_do_not_break(h):
    (h / ".config").mkdir()
    (h / ".config" / "user-dirs.dirs").write_bytes(b'\xff\xfe\nXDG_MUSIC_DIR="$HOME/M\xc3\xbasica"\n')
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(h / "Música"), h)


@pytest.mark.parametrize("via_user_dirs", [False, True])
def test_symlinked_personal_folder_protects_its_target(h, tmp_path, via_user_dirs):
    name = "Docs2" if via_user_dirs else "Documents"
    target = tmp_path / "other" / "Docs"
    target.mkdir(parents=True)
    (h / name).symlink_to(target)
    if via_user_dirs:
        _user_dirs(h, f'XDG_DOCUMENTS_DIR="$HOME/{name}"\n')
    with pytest.raises(paths.PathNotAllowed):
        paths.validate_game_path(str(target), h)
    assert paths.validate_game_path(str(target / "Juego"), h) == target / "Juego"
