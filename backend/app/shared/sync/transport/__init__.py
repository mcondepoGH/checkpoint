"""Transportes de acceso a dispositivos (SSH POSIX, SSH Windows, «Este equipo»)."""

from app.core.runtime import running_in_docker
from app.shared.config.models import Device
from app.shared.sync.transport.base import Transport, TransportError
from app.shared.sync.transport.local import LocalDeviceTransport, local_folder_status, local_path
from app.shared.sync.transport.posix import PosixTransport
from app.shared.sync.transport.windows import WindowsTransport

__all__ = [
    "Transport",
    "TransportError",
    "PosixTransport",
    "WindowsTransport",
    "LocalDeviceTransport",
    "get_transport",
    "local_folder_status",
    "local_path",
]


def get_transport(dev: Device) -> Transport:
    if dev.http:  # el hub nunca lo contacta: es el dispositivo quien llama a /api/hook
        raise TransportError("err.transport.push_only")
    if dev.local:
        if running_in_docker():
            raise TransportError("err.config.local_docker")
        return LocalDeviceTransport(dev)
    return WindowsTransport(dev) if dev.os == "windows" else PosixTransport(dev)
