"""list_versions solo hace stat: no abre ni hashea el contenido de los ficheros."""

import hashlib
import os

from app.shared.sync import fingerprint as fp_mod
from app.shared.sync.versions import _fmt, list_versions


def _make(tmp_path):
    v = tmp_path / "versions" / "g" / "2024-01-01_000000"
    (v / "hub" / "sub" / "deep").mkdir(parents=True)
    (v / "empty").mkdir()
    a = v / "hub" / "a.sav"
    b = v / "hub" / "sub" / "deep" / "b.sav"
    a.write_bytes(b"aaa")
    b.write_bytes(b"bbb")
    os.utime(a, (100, 100))
    os.utime(b, (500, 500))
    (v / "hub" / "link").symlink_to(a)
    return v


def test_list_versions_sin_leer_contenido(tmp_path, monkeypatch):
    _make(tmp_path)

    def boom(*a, **k):
        raise AssertionError("no debe leer el contenido")

    monkeypatch.setattr(hashlib, "sha256", boom)
    monkeypatch.setattr(fp_mod, "open", boom, raising=False)
    monkeypatch.setattr("builtins.open", boom)
    res = list_versions(tmp_path, "g")
    srcs = {s["source"]: s for s in res[0]["sources"]}
    assert srcs["hub"]["files"] == 2
    assert srcs["hub"]["mtime"] == _fmt(500)
    assert srcs["empty"]["files"] == 0
    assert srcs["empty"]["mtime"] == _fmt(0)
