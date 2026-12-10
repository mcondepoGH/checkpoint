"""La sync del plugin valida rutas y manifiesto con `checkpoint_core` (sin copias) y conserva la protección de Steam."""

import os
from pathlib import Path

import checkpoint_sync as se

GAME = "g1"


def put(root: Path, rel: str, data: bytes):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def tree(root: Path):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


# ---- la sync (punto de entrada) usa la validación de checkpoint_core más la protección de Steam del plugin.
# Sin hub real (no se omite): el cliente es un doble que solo dice qué ruta tiene el juego y siempre pide subir.
class _FakeClient:
    def __init__(self, path):
        self.path, self.calls = path, []

    def get_games(self):
        return [{"id": GAME, "enabled": True, "path": self.path, "steam_appid": 1}]

    def fingerprint(self, game, manifest, with_manifest=False):
        self.calls.append("fingerprint")
        return {"action": "upload", "hub": {"hash": None}}

    def upload_file(self, *a):
        self.calls.append("upload_file")

    def commit(self, *a):
        self.calls.append("commit")
        return {"outcome": "ok"}


def test_sync_entry_point_rejects_system_and_steam_root_folders_but_allows_a_subfolder(tmp_path):
    home = tmp_path / "home"
    flatpak = home / ".var/app/com.valvesoftware.Steam"  # contiene una raíz de Steam que find_steam_roots reconoce
    (flatpak / ".local/share/Steam/steamapps").mkdir(parents=True)
    put(flatpak, "x.sav", b"1")
    put(flatpak, "sub/s.sav", b"2")
    before = tree(home)
    eng = se.SyncEngine("http://hub.invalid", "cpk_x", home=home)
    for bad in ("/usr", str(flatpak)):
        eng.client = _FakeClient(bad)
        for res in (eng.sync_game(GAME), eng.check_game(GAME)):
            assert res["state"] == "error" and res["code"] == "path_forbidden", (bad, res)
        assert eng.client.calls == [] and tree(home) == before
    eng.client = _FakeClient(str(flatpak / "sub"))
    assert eng.sync_game(GAME)["state"] == "uploaded"
    assert eng.client.calls == ["fingerprint", "upload_file", "commit"]


def test_path_validation_has_no_local_copies_it_comes_from_core():
    import checkpoint_core.files as cf
    import checkpoint_core.manifest as cm
    import checkpoint_core.paths as cp

    assert se.PathNotAllowed is cp.PathNotAllowed and se.BadManifest is cm.BadManifest
    assert se.validate_rel is cp.validate_rel and se.parse_hub_manifest is cm.parse_hub_manifest
    assert se._remove is cf.remove_path and se._sha_size is cf.sha_size and se.under is cp.under
