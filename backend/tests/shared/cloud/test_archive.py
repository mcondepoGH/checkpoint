"""Zip de una copia: ida y vuelta exacta y extracción segura de lo que llegue de la nube."""

import errno
import hashlib
import json
import os
import shutil
import stat
import sys
import zipfile

import pytest

from app.shared.cloud import archive
from app.shared.sync.fingerprint import fingerprint

sin_symlinks = pytest.mark.skipif(sys.platform == "win32", reason="symlinks en Windows exigen privilegios")
FILES = {"a.sav": b"uno", "carpeta/ñandú 日本 é.dat": b"dos" * 1000, "carpeta/vacío": b"", "z/z/z": b"\0\xff"}


@pytest.fixture
def src(tmp_path):
    root = tmp_path / "src"
    for i, (rel, content) in enumerate(FILES.items()):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)
        os.utime(p, ns=(0, 1_700_000_000_123_456_700 + i))
    return root


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_ida_y_vuelta_con_nombres_unicode_y_fechas_exactas(src, tmp_path):
    digest = archive.pack(src, tmp_path / "s.zip")
    assert digest == fingerprint(src).hash  # la misma huella que usa la sincronización
    archive.extract(tmp_path / "s.zip", tmp_path / "out")
    assert tree(tmp_path / "out") == FILES
    for rel in FILES:
        assert (tmp_path / "out" / rel).stat().st_mtime_ns == (src / rel).stat().st_mtime_ns
    assert fingerprint(tmp_path / "out").hash == digest


def test_manifiesto_con_fecha_exacta_y_hash_por_fichero(src, tmp_path):
    digest = archive.pack(src, tmp_path / "s.zip")
    with zipfile.ZipFile(tmp_path / "s.zip") as z:
        manifest = json.loads(z.read("manifest.json"))
        assert set(z.namelist()) == {"manifest.json", *(f"files/{r}" for r in FILES)}
    assert manifest["format"] == 1 and manifest["hash"] == digest
    one = next(f for f in manifest["files"] if f["path"] == "a.sav")
    assert one["size"] == 3 and len(one["sha256"]) == 64
    assert one["mtime_ns"] == (src / "a.sav").stat().st_mtime_ns


def test_ficheros_y_zip_de_mas_de_4_gib_usan_zip64(src, tmp_path, monkeypatch):
    monkeypatch.setattr(zipfile, "ZIP64_LIMIT", 100)
    archive.pack(src, tmp_path / "s.zip")
    assert b"PK\x06\x06" in (tmp_path / "s.zip").read_bytes()  # registro final de zip64
    archive.extract(tmp_path / "s.zip", tmp_path / "out")
    assert tree(tmp_path / "out") == FILES


def test_fechas_fuera_del_rango_de_zip(src, tmp_path):
    os.utime(src / "a.sav", ns=(0, 0))  # 1970: zip empieza en 1980
    archive.pack(src, tmp_path / "s.zip")
    archive.extract(tmp_path / "s.zip", tmp_path / "out")
    assert (tmp_path / "out/a.sav").stat().st_mtime_ns == 0


@pytest.mark.parametrize("ns", [-5_000_000_000, 9_000_000_000_000_000_000])
def test_fechas_que_no_admite_cualquier_sistema_se_acotan(src, tmp_path, monkeypatch, ns):
    """El sistema de ficheros de la prueba puede no guardarlas: se falsean al leerlas."""
    real = archive._files

    class Stat:
        st_size, st_mtime_ns, st_mtime = 3, ns, ns / 1e9

    monkeypatch.setattr(archive, "_files", lambda root: ((r, p, Stat if r == "a.sav" else s) for r, p, s in real(root)))
    archive.pack(src, tmp_path / "s.zip")
    monkeypatch.undo()
    archive.extract(tmp_path / "s.zip", tmp_path / "out")
    assert (tmp_path / "out/a.sav").stat().st_mtime_ns == (0 if ns < 0 else archive._MAX_MTIME)
    assert tree(tmp_path / "out") == FILES


@pytest.mark.parametrize("ns", [10**27, -(10**27), -1, archive._MAX_MTIME + 1])
def test_fecha_del_manifiesto_fuera_de_rango(tmp_path, ns):
    rejected(make(tmp_path, [("files/a", b"x")], [entry("a", mtime_ns=ns)]), tmp_path)


def test_no_comprime_lo_que_luego_no_se_podria_extraer(src, tmp_path, monkeypatch):
    assert archive._MAX_MANIFEST == 16 << 20
    archive.pack(src, tmp_path / "s.zip")
    with zipfile.ZipFile(tmp_path / "s.zip") as z:
        size = z.getinfo("manifest.json").file_size
    monkeypatch.setattr(archive, "_MAX_MANIFEST", size)  # en bytes, no en letras
    archive.pack(src, tmp_path / "justo.zip")
    archive.extract(tmp_path / "justo.zip", tmp_path / "out")
    monkeypatch.setattr(archive, "_MAX_MANIFEST", size - 1)
    with pytest.raises(archive.ArchiveError):
        archive.pack(src, tmp_path / "s2.zip")


@sin_symlinks
def test_los_enlaces_no_se_siguen_ni_se_guardan(src, tmp_path):
    outside = tmp_path / "fuera"
    outside.mkdir()
    (outside / "secreto").write_text("no", encoding="utf-8")
    (src / "enlace").symlink_to(outside / "secreto")
    (src / "dir").symlink_to(outside)
    archive.pack(src, tmp_path / "s.zip")
    archive.copy_tree(src, tmp_path / "copia")
    archive.extract(tmp_path / "s.zip", tmp_path / "out")
    assert tree(tmp_path / "out") == FILES == tree(tmp_path / "copia")


@pytest.mark.skipif(sys.platform == "win32", reason="nombres imposibles en Windows")
def test_nombres_validos_solo_en_posix_ida_y_vuelta(src, tmp_path):
    names = {"a\\b": b"barra", "a/b": b"carpeta", "C:x": b"unidad", "C:/d.sav": b"otra", "..\\x": b"puntos"}
    for rel, body in names.items():
        (src / rel).parent.mkdir(exist_ok=True)
        (src / rel).write_bytes(body)
    digest = archive.pack(src, tmp_path / "s.zip")
    archive.extract(tmp_path / "s.zip", tmp_path / "out")
    assert tree(tmp_path / "out") == {**FILES, **names}
    assert digest == fingerprint(src).hash == fingerprint(tmp_path / "out").hash


def test_huella_barata_cambia_con_el_contenido_y_es_none_sin_ficheros(src, tmp_path):
    before = archive.signature(src)
    assert before == archive.signature(src)
    (src / "a.sav").write_bytes(b"otro texto")
    assert archive.signature(src) != before
    (tmp_path / "vacia/sub").mkdir(parents=True)
    assert archive.signature(tmp_path / "vacia") is None and archive.signature(tmp_path / "no") is None


def test_copiar_conserva_contenido_y_fechas(src, tmp_path):
    archive.copy_tree(src, tmp_path / "copia")
    assert tree(tmp_path / "copia") == FILES
    assert archive.signature(tmp_path / "copia") == archive.signature(src)


class Interrupted(Exception):
    pass


def test_la_copia_se_puede_interrumpir_en_cada_trozo_y_en_cada_fichero(tmp_path):
    root = tmp_path / "src"
    root.mkdir()
    (root / "grande").write_bytes(b"x" * (3 << 20))
    calls = []

    def check():
        calls.append((tmp_path / "copia/grande").stat().st_size if (tmp_path / "copia/grande").exists() else 0)
        if len(calls) == 4:
            raise Interrupted

    with pytest.raises(Interrupted):
        archive.copy_tree(root, tmp_path / "copia", check)
    assert calls[-1] < 3 << 20  # a mitad del fichero

    def stop():
        raise Interrupted

    for walk in (archive.total_size, archive.signature):
        with pytest.raises(Interrupted):
            walk(root, stop)


# --- extracción de zips que no hemos hecho nosotros ---


def entry(path, content=b"x", **changes):
    return {"path": path, "size": len(content), "sha256": hashlib.sha256(content).hexdigest(), "mtime_ns": 1, **changes}


def make(tmp_path, members, files):
    """Zip a mano: `members` [(nombre o ZipInfo, contenido)] y el manifiesto con `files`."""
    p = tmp_path / "malo.zip"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in members:
            z.writestr(name, content)
        z.writestr("manifest.json", json.dumps({"format": 1, "hash": "", "files": files}))
    return p


def rejected(zip_path, tmp_path):
    with pytest.raises(archive.ArchiveError):
        archive.extract(zip_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()  # nada a medias


@pytest.mark.parametrize(
    "name",
    ["../fuera", "a/../../fuera", "/abs", "a//b", "./a", "a/.", "", "a/", "a\0b", "a\\b\0", "..", "."],
)
def test_rutas_peligrosas(tmp_path, name):
    info = zipfile.ZipInfo("files/x")
    info.filename = f"files/{name}"
    rejected(make(tmp_path, [(info, b"x")], [entry(name)]), tmp_path)
    assert not (tmp_path / "fuera").exists()


@pytest.mark.parametrize("name", ["C:/x", "c:x", "a\\b", "..\\fuera", "\\\\srv\\x", "nul", "a.", "a/con.txt", "a?"])
def test_nombres_que_windows_no_admite_se_rechazan_al_extraer_alli(tmp_path, monkeypatch, name):
    monkeypatch.setattr(archive, "_WINDOWS", True)
    info = zipfile.ZipInfo("files/x")
    info.filename = f"files/{name}"
    rejected(make(tmp_path, [(info, b"x")], [entry(name)]), tmp_path)


def test_enlace_simbolico_dentro_del_zip(tmp_path):
    info = zipfile.ZipInfo("files/enlace")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    rejected(make(tmp_path, [(info, b"/etc/passwd")], [entry("enlace", b"/etc/passwd")]), tmp_path)


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_duplicados(tmp_path):
    rejected(make(tmp_path, [("files/a", b"x"), ("files/a", b"x")], [entry("a")]), tmp_path)
    rejected(make(tmp_path, [("files/a", b"x")], [entry("a"), entry("a")]), tmp_path)


def test_fichero_que_a_la_vez_es_carpeta(tmp_path):
    rejected(make(tmp_path, [("files/a", b"x"), ("files/a/b", b"x")], [entry("a"), entry("a/b")]), tmp_path)


def test_manifiesto_y_contenido_deben_coincidir(tmp_path):
    rejected(make(tmp_path, [("files/a", b"x"), ("files/b", b"x")], [entry("a")]), tmp_path)
    rejected(make(tmp_path, [("files/a", b"x")], [entry("a"), entry("b")]), tmp_path)
    rejected(make(tmp_path, [("files/a", b"x"), ("suelto", b"x")], [entry("a")]), tmp_path)
    rejected(make(tmp_path, [("files/a", b"x")], [entry("a", sha256="0" * 64)]), tmp_path)
    rejected(make(tmp_path, [("files/a", b"x")], [entry("a", size=5)]), tmp_path)


@pytest.mark.parametrize(
    "files",
    [None, {}, [1], [{}], [entry("a", size="1")], [entry("a", size=-1)], [entry("a", mtime_ns=None)], [entry(5)]],
)
def test_manifiesto_no_valido(tmp_path, files):
    rejected(make(tmp_path, [("files/a", b"x")], files), tmp_path)


def test_formato_desconocido_o_sin_manifiesto(tmp_path):
    p = tmp_path / "s.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("files/a", "x")
    rejected(p, tmp_path)
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("files/a", "x")
        z.writestr("manifest.json", json.dumps({"format": 2, "files": [entry("a")]}))
    rejected(p, tmp_path)


def test_bomba_zip_que_declara_menos_de_lo_que_trae(tmp_path):
    p = make(tmp_path, [("files/a", b"\0" * 5_000_000)], [entry("a", b"\0" * 10)])
    raw = p.read_bytes().replace((5_000_000).to_bytes(4, "little"), (10).to_bytes(4, "little"))
    p.write_bytes(raw)
    rejected(p, tmp_path)


def test_sin_espacio_para_lo_declarado(src, tmp_path, monkeypatch):
    archive.pack(src, tmp_path / "s.zip")
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(archive.shutil, "disk_usage", lambda p: usage._replace(free=100))
    rejected(tmp_path / "s.zip", tmp_path)
    monkeypatch.setattr(archive.shutil, "disk_usage", lambda p: usage._replace(free=10_000))
    with pytest.raises(archive.NoSpaceError):  # se distingue de un zip dañado
        archive.extract(tmp_path / "s.zip", tmp_path / "x", margin=9_000)
    archive.extract(tmp_path / "s.zip", tmp_path / "x")


def test_el_disco_se_llena_al_extraer(src, tmp_path, monkeypatch):
    archive.pack(src, tmp_path / "s.zip")

    def full(*_args):
        raise OSError(errno.ENOSPC, "lleno")

    monkeypatch.setattr(archive, "_write", full)
    with pytest.raises(archive.NoSpaceError):
        archive.extract(tmp_path / "s.zip", tmp_path / "x")
    assert not (tmp_path / "x").exists()


def test_huella_de_una_carpeta_sin_comprimirla(src, tmp_path):
    assert archive.digest(src) == archive.pack(src, tmp_path / "s.zip")
    (tmp_path / "vacia").mkdir()
    assert archive.digest(tmp_path / "vacia") == ""

    def stop():
        raise InterruptedError

    with pytest.raises(InterruptedError):
        archive.digest(src, stop)


def test_zip_danado(src, tmp_path):
    p = tmp_path / "s.zip"
    archive.pack(src, p)
    raw = bytearray(p.read_bytes())
    cut = tmp_path / "cortado.zip"
    cut.write_bytes(raw[: len(raw) // 2])
    rejected(cut, tmp_path)
    raw[45:60] = b"\xaa" * 15  # dentro del primer fichero comprimido
    p.write_bytes(raw)
    rejected(p, tmp_path)
    cut.write_bytes(b"esto no es un zip")
    rejected(cut, tmp_path)


def test_no_extrae_sobre_una_carpeta_que_ya_existe(src, tmp_path):
    archive.pack(src, tmp_path / "s.zip")
    (tmp_path / "out").mkdir()
    (tmp_path / "out/mio").write_text("x", encoding="utf-8")
    with pytest.raises(archive.ArchiveError):
        archive.extract(tmp_path / "s.zip", tmp_path / "out")
    assert tree(tmp_path / "out") == {"mio": b"x"}
