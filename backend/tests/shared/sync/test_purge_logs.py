"""Poda de los registros de sincronización (`data_dir/logs/<juego>/*.log`)."""

import os
import time

from app.shared.sync.engine import purge_logs

DIA = 86400


def _log(d, name, dias):
    p = d / name
    p.write_text("x", encoding="utf-8")
    t = time.time() - dias * DIA
    os.utime(p, (t, t))
    return p


def test_borra_viejos_y_deja_recientes(tmp_path):
    juego = tmp_path / "logs" / "g1"
    juego.mkdir(parents=True)
    viejo = _log(juego, "a.log", 31)
    nuevo = _log(juego, "b.log", 1)
    otro = _log(juego, "c.txt", 40)
    assert purge_logs(tmp_path) == 1
    assert not viejo.exists() and nuevo.exists() and otro.exists()


def test_sin_carpeta_logs(tmp_path):
    assert purge_logs(tmp_path) == 0


def test_no_sigue_symlinks(tmp_path):
    juego = tmp_path / "logs" / "g1"
    juego.mkdir(parents=True)
    fuera = _log(tmp_path, "fuera.log", 40)
    enlace = juego / "l.log"
    enlace.symlink_to(fuera)
    assert purge_logs(tmp_path) == 0
    assert fuera.exists() and enlace.is_symlink()
