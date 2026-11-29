"""checkpoint-client.spec (PyInstaller, Windows) no se puede ejecutar en Linux: aquí solo se comprueba lo estático."""

import ast
from pathlib import Path

SPEC_PATH = Path(__file__).resolve().parents[2] / "packaging" / "windows" / "checkpoint-client.spec"
SPEC = SPEC_PATH.read_text(encoding="utf-8")


def test_spec_is_valid_python():
    ast.parse(SPEC)


def test_spec_is_onedir_console_named_checkpoint_client_without_upx():
    assert 'name="checkpoint-client"' in SPEC
    assert "exclude_binaries=True" in SPEC and "COLLECT(" in SPEC  # onedir
    assert "console=True" in SPEC
    assert "upx=False" in SPEC
    assert "codesign_identity" not in SPEC  # sin firma en v1


def test_spec_entry_point_exists_and_hidden_imports_cover_keyring_and_psutil():
    assert '"checkpoint_client", "__main__.py"' in SPEC
    assert (SPEC_PATH.parents[2] / "checkpoint-client" / "src" / "checkpoint_client" / "__main__.py").is_file()
    for needed in ("keyring.backends.Windows", "win32ctypes.pywin32.win32cred", "psutil"):
        assert needed in SPEC
