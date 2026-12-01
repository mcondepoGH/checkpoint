"""Fechas UTC compartidas: reloj y formatos ISO usados por el motor de sincronización."""

from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime]) -> Optional[str]:
    """ISO 8601 en UTC con `+00:00` (segundos); `None` si no hay fecha."""
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds") if dt else None


def iso_z(dt: datetime) -> str:
    """ISO 8601 en UTC con sufijo `Z` (segundos)."""
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
