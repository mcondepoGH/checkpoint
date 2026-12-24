"""Ajustes de «Copias en la nube» en `cloud.json`, junto a `CONFIG_PATH`: fuera de config.yaml (que se ve en la web) y
de config-backups. 0600, escritura atómica. Las claves van cifradas con el secreto del hub (`shared/users/apikey`).

Un fichero dañado o ilegible es un error (`SettingsError`): nunca se sobrescribe, para no perder el id del hub."""

import hashlib
import json
import os
import secrets
import tempfile
import threading
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Optional

from app.core import settings as core
from app.shared.users import apikey

FILE = "cloud.json"
ON_DELETE = ("delete", "keep")
_KEYS = ("access_key", "secret_key")
_lock = threading.RLock()


class SettingsError(Exception):
    """El fichero existe y no se puede leer o no es válido (o el secreto del hub no sirve)."""


@dataclass(frozen=True)
class CloudSettings:
    hub_id: str
    enabled: bool = False
    endpoint: str = ""
    region: str = ""
    bucket: str = ""
    on_delete: str = "delete"
    access_key: Optional[str] = field(default=None, repr=False)  # en claro solo en memoria
    secret_key: Optional[str] = field(default=None, repr=False)
    # Texto cifrado que no descifra (secreto cambiado o token dañado): se conserva tal cual al escribir
    sealed: dict = field(default_factory=dict, repr=False)

    @property
    def configured(self) -> bool:
        return bool(self.endpoint and self.bucket and self.access_key and self.secret_key)

    @property
    def target(self) -> str:
        """Identifica el destino (servicio, contenedor e id del hub) sin decir cuál es."""
        return hashlib.sha256("\0".join((self.endpoint, self.bucket, self.hub_id)).encode()).hexdigest()


def path() -> Path:
    return core.CONFIG_PATH.parent / FILE


def _subject(name: str) -> str:
    return f"cloud/{name}"


def _parse(data) -> CloudSettings:
    if not isinstance(data, dict) or not isinstance(data.get("hub_id"), str) or not data["hub_id"]:
        raise ValueError("falta hub_id")
    values = {}
    sealed = {}
    defaults = asdict(CloudSettings(hub_id=""))
    del defaults["sealed"]
    for name, default in defaults.items():
        value = data.get(name, default)
        expected = str if name in _KEYS else type(default)
        if value is not None and not isinstance(value, expected):
            raise ValueError(f"tipo de {name}")
        values[name] = default if value is None else value
    if values["on_delete"] not in ON_DELETE:
        raise ValueError("on_delete")
    for name in _KEYS:
        if values[name] is not None:
            plain = apikey.decrypt(values[name].encode(), apikey.hub_secret(), _subject(name))
            if plain is None:
                sealed[name] = values[name]
            values[name] = None if plain is None else plain.decode("ascii")
    return CloudSettings(**values, sealed=sealed)


def _write(s: CloudSettings) -> None:
    data = asdict(s)
    sealed = data.pop("sealed")
    for name in _KEYS:
        if data[name] is not None:
            data[name] = apikey.encrypt(data[name].encode("ascii"), apikey.hub_secret(), _subject(name)).decode()
        else:
            data[name] = sealed.get(name)
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".cloud-", suffix=".tmp")  # mkstemp crea con 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def is_enabled() -> bool:
    """¿Está activada? Solo lee el fichero: no lo crea ni descifra nada, y si no se puede leer responde que no."""
    try:
        with _lock:
            return json.loads(path().read_text(encoding="utf-8"))["enabled"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def load() -> CloudSettings:
    """Ajustes vigentes; la primera vez crea el fichero con los valores por defecto y el id del hub."""
    with _lock:
        try:
            try:
                raw = path().read_text(encoding="utf-8")
            except FileNotFoundError:
                s = CloudSettings(hub_id=secrets.token_hex(16))
                _write(s)
                return s
            return _parse(json.loads(raw))
        except (OSError, ValueError, RuntimeError) as e:
            raise SettingsError(type(e).__name__) from None


def update(**changes) -> CloudSettings:
    """Cambia solo los campos dados sobre lo que hay en disco (lectura y escritura bajo el mismo lock)."""
    with _lock:
        current = load()
        s = replace(current, **changes)
        try:
            _write(s)
        except (OSError, RuntimeError) as e:
            raise SettingsError(type(e).__name__) from None
        return s
