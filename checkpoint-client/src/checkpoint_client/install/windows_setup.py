"""Lanzar el Setup nuevo del cliente (Windows) desacoplado del proceso `update`. Sin shell: lista de argumentos.

`update` corre desde `{app}\\checkpoint-client.exe` y el instalador mata ese proceso antes de copiar ficheros, así que el
Setup se lanza en un proceso aparte (sin consola ni tuberías heredadas, en su propio grupo) y `update` sale enseguida.
El Setup descargado NO se borra al salir: el instalador aún tiene que arrancar desde él. Queda en una carpeta
`checkpoint-client-update-*` del directorio temporal del usuario (Windows la limpia con el resto de lo temporal).
"""

import subprocess
from typing import Any, Callable, List

# Instala «Solo cliente» sin ventanas ni reinicio; el instalador cierra el cliente, relanza la tarea y no toca la
# configuración ni la vinculación (`packaging/windows/installer.iss`).
SETUP_ARGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MODE=client"]
DETACHED = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW


class SetupError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def command(setup: str) -> List[str]:
    return [setup, *SETUP_ARGS]


def launch(setup: str, popen: Callable[..., Any] = None) -> None:  # type: ignore[assignment]
    """Arranca el Setup verificado y vuelve sin esperar. Lanza SetupError si Windows no puede ejecutarlo."""
    run = popen or subprocess.Popen
    try:
        run(
            command(setup),
            creationflags=DETACHED,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, ValueError) as e:
        raise SetupError(getattr(e, "strerror", None) or str(e) or type(e).__name__) from None
