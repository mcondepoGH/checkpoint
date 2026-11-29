# -*- mode: python ; coding: utf-8 -*-
# Spec de PyInstaller (onedir) del cliente de sincronización (checkpoint-client) para Windows. Se ejecuta DESDE la
# raíz del repositorio, igual que checkpoint.spec:
#   pyinstaller --noconfirm --distpath packaging/windows/dist --workpath packaging/windows/build packaging/windows/checkpoint-client.spec
# Resultado: packaging/windows/dist/checkpoint-client/checkpoint-client.exe (+ _internal/), segundo ejecutable del
# instalador. Es un CLI: lleva consola; la Tarea Programada lo lanza como `checkpoint-client.exe watch`
# (windows_task.exec_command). Sin UPX y sin firma.
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(SPECPATH + "/../..")
CLIENT_SRC = os.path.join(ROOT, "checkpoint-client", "src")
CORE_SRC = os.path.join(ROOT, "checkpoint-core", "src")
ENTRY = os.path.join(CLIENT_SRC, "checkpoint_client", "__main__.py")
for required in (ENTRY, os.path.join(CORE_SRC, "checkpoint_core", "__init__.py")):
    if not os.path.isfile(required):
        sys.exit(f"checkpoint-client.spec: falta {required}")

# Los paquetes propios se listan aunque el análisis los vea (cli.py importa install/ y windows_task en perezoso).
# keyring elige su backend por entry points en tiempo de ejecución: PyInstaller no los ve, así que se fuerza el
# backend del Credential Manager (WinVaultKeyring) y pywin32-ctypes, que es en lo que se apoya.
hidden = (
    ["checkpoint_client", "checkpoint_client.install", "checkpoint_client.windows_task", "checkpoint_core"]
    + collect_submodules("checkpoint_client")
    + collect_submodules("checkpoint_core")
    + [
        "keyring.backends.Windows",
        "keyring.backends.fail",
        "keyring.backends.null",
        "win32ctypes.core",
        "win32ctypes.pywin32.pywintypes",
        "win32ctypes.pywin32.win32cred",
        "psutil",
    ]
)

a = Analysis(
    [ENTRY],
    pathex=[CLIENT_SRC, CORE_SRC],
    binaries=[],
    datas=[],
    hiddenimports=hidden,
    excludes=["pytest", "tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="checkpoint-client",
    console=True,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="checkpoint-client", upx=False)
