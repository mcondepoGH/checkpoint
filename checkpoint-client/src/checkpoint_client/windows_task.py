"""Tarea Programada de Windows que arranca `checkpoint-client watch` al iniciar sesión (equivalente de `install/systemd`).

La tarea solo lleva el comando (ruta absoluta, sin shell): ni claves ni direcciones del hub; el vigilante lee su
vinculación de la configuración del usuario como siempre. Se crea sin privilegios de administrador (`/RL LIMITED`, sin
`/RU` ni `/RP`: queda a nombre del usuario actual) y sin ventana (`pythonw.exe` si existe). Los comandos de `schtasks`
pasan por un ejecutor inyectable (`runner`) para probarlos sin Windows.

Instalar es idempotente: `/F` sustituye la tarea si ya existía. Desinstalar la borra si existe; no toca la vinculación
ni los datos. El módulo no comprueba el sistema operativo: eso lo hace el CLI.
"""

import os
import subprocess
import sys
from typing import Callable, List, Optional

TASK_NAME = "Checkpoint-Client"
TIMEOUT_S = 30


class Unavailable(Exception):
    """No hay `schtasks` utilizable en esta sesión."""


class InstallError(Exception):
    """No se pudo crear o quitar la tarea; `reason` es la causa en una línea."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


Runner = Callable[[List[str]], "subprocess.CompletedProcess[str]"]


def run_command(argv: List[str]) -> "subprocess.CompletedProcess[str]":
    """Ejecuta un comando SIN shell con la salida capturada. `schtasks` escribe en la página de códigos OEM de la
    consola, no en UTF-8: en Windows se decodifica como `oem` y lo ilegible se sustituye."""
    encoding = "oem" if sys.platform == "win32" else "utf-8"
    return subprocess.run(
        argv, capture_output=True, text=True, encoding=encoding, errors="replace", timeout=TIMEOUT_S, check=False
    )


def exec_command(python: Optional[str] = None) -> List[str]:
    """Comando del vigilante con la ruta absoluta del intérprete donde está instalado el cliente. Se prefiere
    `pythonw.exe` (sin ventana de consola) si está junto al intérprete. Congelado con PyInstaller (sin `python`
    explícito) el intérprete es el propio `checkpoint-client.exe`: se lanza directo, sin `-m`."""
    if python is None and getattr(sys, "frozen", False):
        return [os.path.abspath(sys.executable), "watch"]
    py = os.path.abspath(python or sys.executable)
    pythonw = os.path.join(os.path.dirname(py), "pythonw.exe")
    return [pythonw if os.path.isfile(pythonw) else py, "-m", "checkpoint_client", "watch"]


def task_command(command: List[str]) -> str:
    """El valor de `/TR`: cada argumento entre comillas dobles, con la sintaxis de línea de comandos de Windows
    (la misma que usa `subprocess` al lanzar un ejecutable). Rechaza lo que no cabe en una ruta o argumento válido."""
    for arg in command:
        if not arg or any(c in arg for c in ('"', "\n", "\r", "\x00")):
            raise InstallError("ruta o argumento no válido para la tarea")
    return " ".join(f'"{a}"' for a in command)


def create_args(command: List[str]) -> List[str]:
    return [
        "schtasks",
        "/Create",
        "/TN",
        TASK_NAME,
        "/SC",
        "ONLOGON",
        "/TR",
        task_command(command),
        "/RL",
        "LIMITED",
        "/IT",
        "/F",
    ]


def query_args() -> List[str]:
    return ["schtasks", "/Query", "/TN", TASK_NAME]


def delete_args() -> List[str]:
    return ["schtasks", "/Delete", "/TN", TASK_NAME, "/F"]


def _reason(res: "subprocess.CompletedProcess[str]") -> str:
    for text in (res.stderr, res.stdout):
        for line in (text or "").splitlines():
            if line.strip():
                return line.strip()
    return f"schtasks terminó con código {res.returncode}"


def _run(runner: Runner, argv: List[str]) -> "subprocess.CompletedProcess[str]":
    try:
        return runner(argv)
    except FileNotFoundError:
        raise Unavailable() from None
    except subprocess.SubprocessError as e:
        raise InstallError(type(e).__name__) from None
    except OSError as e:
        raise InstallError(e.strerror or type(e).__name__) from None


def install(runner: Runner = None, exec_command: Optional[List[str]] = None) -> None:  # type: ignore[assignment]
    runner = runner or run_command
    command = exec_command if exec_command is not None else globals()["exec_command"]()
    res = _run(runner, create_args(command))
    if res.returncode != 0:
        raise InstallError(_reason(res))


def uninstall(runner: Runner = None) -> None:  # type: ignore[assignment]
    runner = runner or run_command
    if _run(runner, query_args()).returncode != 0:  # no existe: nada que quitar
        return
    res = _run(runner, delete_args())
    if res.returncode != 0:
        raise InstallError(_reason(res))
