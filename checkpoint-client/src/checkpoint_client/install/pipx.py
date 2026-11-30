"""Instalar el wheel nuevo del cliente con pipx (Linux). Sin shell: todo es una lista de argumentos.

Solo se actualiza un cliente instalado con pipx: su entorno (`sys.prefix`) debe ser un hijo directo del directorio de
entornos de pipx (`PIPX_LOCAL_VENVS`, o `PIPX_HOME/venvs`, o `~/.local/share/pipx/venvs` y `~/.local/pipx/venvs`) y el
binario `pipx` debe estar en el PATH. Si no, no se toca nada.
"""

import os
import shutil
import subprocess
import sys
from typing import Callable, List, Mapping, Optional

Runner = Callable[..., "subprocess.CompletedProcess[str]"]
ENV_TIMEOUT_S = 15
INSTALL_TIMEOUT_S = 300
WIDE_TERMINAL = "10000"


class PipxError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def run_command(argv: List[str], timeout: float = INSTALL_TIMEOUT_S) -> "subprocess.CompletedProcess[str]":
    # pipx parte sus mensajes de error según el ancho del terminal; con un ancho enorme cada error va en una línea.
    # Los pipx recientes crean el entorno con `uv`, que se niega a reemplazar uno existente («A virtual environment
    # already exists») y hace fallar `install --force`; con esta variable lo reemplaza. Los pipx sin uv la ignoran.
    env = {**os.environ, "COLUMNS": WIDE_TERMINAL, "UV_VENV_CLEAR": "1"}
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=timeout, check=False, env=env)


def _real(path: str) -> str:
    return os.path.realpath(os.path.expanduser(path))


def venvs_dirs(env: Mapping[str, str], pipx: str, runner: Runner) -> List[str]:
    """Directorios donde pipx guarda sus entornos (los de `PIPX_*`, el que dice pipx y los de por defecto)."""
    out: List[str] = []
    if env.get("PIPX_LOCAL_VENVS"):
        out.append(env["PIPX_LOCAL_VENVS"])
    if env.get("PIPX_HOME"):
        out.append(os.path.join(env["PIPX_HOME"], "venvs"))
    try:
        res = runner([pipx, "environment", "--value", "PIPX_LOCAL_VENVS"], timeout=ENV_TIMEOUT_S)
        if res.returncode == 0 and res.stdout.strip():
            out.append(res.stdout.strip().splitlines()[0])
    except (OSError, subprocess.SubprocessError):
        pass
    out += ["~/.local/share/pipx/venvs", "~/.local/pipx/venvs"]
    return out


def find_pipx(which: Callable[[str], Optional[str]] = shutil.which) -> Optional[str]:
    return which("pipx")


def is_pipx_install(
    prefix: Optional[str] = None,
    *,
    env: Optional[Mapping[str, str]] = None,
    which: Callable[[str], Optional[str]] = shutil.which,
    runner: Runner = run_command,
) -> bool:
    """¿Este cliente vive en un entorno de pipx y pipx está en el PATH?"""
    pipx = find_pipx(which)
    if not pipx:
        return False
    me = _real(prefix if prefix is not None else sys.prefix)
    for d in venvs_dirs(os.environ if env is None else env, pipx, runner):
        if os.path.dirname(me) == _real(d):
            return True
    return False


def base_python(base: Optional[str] = None, executable: Optional[str] = None) -> str:
    """Intérprete BASE del entorno actual (el que usó pipx al crearlo). `sys._base_executable` apunta a él aunque
    `sys.executable` sea el del venv; si no existe o no es un fichero ejecutable, el destino real de `sys.executable`
    (en un venv es un enlace al intérprete base)."""
    base = base if base is not None else getattr(sys, "_base_executable", None)
    if base and os.path.isfile(base) and os.access(base, os.X_OK):
        return base
    return os.path.realpath(executable if executable is not None else sys.executable)


def error_reason(res: "subprocess.CompletedProcess[str]") -> str:
    """Motivo útil de un fallo de pipx: la primera línea que parezca un error (empieza por ERROR/Error o contiene
    «error»); si no hay, la última línea no vacía. Nunca la primera de progreso («creating virtual environment...»)."""
    lines = [ln.strip() for text in (res.stderr, res.stdout) for ln in (text or "").splitlines() if ln.strip()]
    for ln in lines:
        if ln.lower().startswith("error") or "error" in ln.lower():
            return ln
    return lines[-1] if lines else f"pipx terminó con código {res.returncode}"


def install_wheel(
    wheel: str,
    *,
    which: Callable[[str], Optional[str]] = shutil.which,
    runner: Runner = run_command,
    python: Optional[str] = None,
) -> None:
    """`pipx install --force --python <base> <wheel>`: con el MISMO Python del entorno actual, porque el de por
    defecto de pipx puede ser más antiguo que el que exige el cliente. Lanza PipxError si falla."""
    pipx = find_pipx(which)
    if not pipx:
        raise PipxError("pipx no está en el PATH")
    try:
        res = runner(
            [pipx, "install", "--force", "--python", python or base_python(), wheel], timeout=INSTALL_TIMEOUT_S
        )
    except subprocess.TimeoutExpired:
        raise PipxError("pipx tardó demasiado") from None
    except (OSError, subprocess.SubprocessError) as e:
        raise PipxError(getattr(e, "strerror", None) or type(e).__name__) from None
    if res.returncode != 0:
        raise PipxError(error_reason(res))
