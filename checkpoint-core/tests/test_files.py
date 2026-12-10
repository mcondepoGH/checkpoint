"""Borrado sin seguir enlaces y sha256 + tamaño de un fichero."""

import hashlib

from checkpoint_core import files
from checkpoint_core import manifest as lm


def test_remove_file_dir_and_link_without_following(tmp_path):
    f = tmp_path / "f"
    f.write_bytes(b"x")
    d = tmp_path / "d"
    (d / "sub").mkdir(parents=True)
    (d / "sub" / "g").write_bytes(b"y")
    target = tmp_path / "keep"
    target.mkdir()
    (target / "dentro").write_bytes(b"z")
    link = tmp_path / "link"
    link.symlink_to(target)
    for p in (f, d, link):
        files.remove_path(str(p))
        assert not p.exists() and not p.is_symlink()
    assert (target / "dentro").read_bytes() == b"z"  # el enlace a carpeta no se sigue


def test_sha_size(tmp_path):
    data = b"a" * (lm.BLOCK + 7)
    p = tmp_path / "big"
    p.write_bytes(data)
    assert files.sha_size(str(p)) == (hashlib.sha256(data).hexdigest(), len(data))
    e = tmp_path / "empty"
    e.write_bytes(b"")
    assert files.sha_size(str(e)) == (hashlib.sha256(b"").hexdigest(), 0)
