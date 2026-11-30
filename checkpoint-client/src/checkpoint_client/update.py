"""Versión nueva del cliente: aviso (`check`, solo lectura) y descarga verificada para `update`.

- Fuente: la última Release estable del repositorio en GitHub (API pública `releases/latest`, sin autenticación, sin
  token y sin enviar nunca la clave `ckd_`). `releases/latest` ya excluye borradores y pre-releases: solo hay canal estable.
- La versión del cliente sale de los assets de esa Release: `checkpoint_client-X.Y.Z-*.whl` (el wheel que sube el
  workflow de Release). Si la Release NO trae ningún wheel del cliente (por ejemplo una Release solo del hub), el
  resultado es «sin versión nueva»: se dice «al día» y no se avisa de nada. Un wheel con versión PEP 440 de
  pre-release (`1.0.0rc1`) tampoco cuenta (canal estable).
- Caché de la última respuesta correcta en el directorio de configuración (`update_cache.json`, 0600): 6 h como máximo.
  Un fallo no se cachea. Se compara siempre con la versión instalada en el momento, no al guardar.
- Tolerante a fallos: tiempo máximo corto, respuesta limitada y cualquier error se devuelve como `state: error` con un
  `reason` (nunca una traza). Solo biblioteca estándar; sin shell.

- `update`: `find_latest` hace una consulta fresca (sin caché) y `download_verified` baja el wheel y su `.sha256`
  (solo https, con tope de tamaño) y comprueba el SHA-256: sin `.sha256` o con otro hash no deja ningún fichero. Quién
  instala el wheel verificado es cada plataforma (`install/pipx.py` en Linux).

Para probar sin red real, `CHECKPOINT_CLIENT_RELEASES_URL` sustituye la URL de la API (la caché es por URL).
"""

import hashlib
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

from checkpoint_core.version import is_newer, parse_semver

from . import __version__, settings

REPO = "mcondepoGH/checkpoint"  # el mismo que usa el hub (`backend/app/core/updates.py`)
RELEASES_ENV = "CHECKPOINT_CLIENT_RELEASES_URL"
CACHE_FILE = "update_cache.json"
CACHE_TTL = 6 * 3600  # s de validez de una consulta correcta (como el hub)
TIMEOUT = 5.0  # s por consulta
MAX_BODY = 1_000_000  # bytes máximos de respuesta
MAX_WHEEL = 50_000_000  # bytes máximos del wheel descargado
MAX_SETUP = 400_000_000  # bytes máximos del Setup de Windows descargado (el real pesa unas decenas de MB)
MAX_SHA = 4096  # bytes máximos del .sha256
CHUNK = 64 * 1024
_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
_WHEEL = re.compile(r"^checkpoint_client-(\d+\.\d+\.\d+)-[^/\\\s]+\.whl$")
# Setup del hub en la misma Release (`Checkpoint-Setup-<versión del HUB>.exe`, como `pick_installer` del backend).
_SETUP = re.compile(r"^Checkpoint-Setup-(\d+\.\d+\.\d+)\.exe$")


def releases_url() -> str:
    return os.environ.get(RELEASES_ENV) or f"https://api.github.com/repos/{REPO}/releases/latest"


class UpdateError(Exception):
    """`reason`: rate_limited | timeout | network | http | invalid (consulta y descarga) y, solo al descargar,
    not_https | too_large | no_sha256 | sha_mismatch."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------- consulta
class _HttpsRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            return None  # una redirección a http (o a otro esquema) se trata como error de la API
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_HttpsRedirects)
_DOWNLOADER = _OPENER  # el de las descargas (los tests lo sustituyen sin tocar la consulta)


def fetch_latest(url: str, timeout: float = TIMEOUT) -> Dict[str, Any]:
    """`GET <url>` público y sin credenciales; devuelve la Release (dict) o lanza UpdateError."""
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"checkpoint-client/{__version__}"},
    )
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            raw = r.read(MAX_BODY + 1)
    except urllib.error.HTTPError as e:
        raise UpdateError("rate_limited" if e.code in (403, 429) else "http") from None
    except (socket.timeout, TimeoutError):
        raise UpdateError("timeout") from None
    except urllib.error.URLError as e:
        raise UpdateError("timeout" if isinstance(e.reason, (socket.timeout, TimeoutError)) else "network") from None
    except OSError:
        raise UpdateError("network") from None
    if len(raw) > MAX_BODY:
        raise UpdateError("invalid")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise UpdateError("invalid") from None
    if not isinstance(data, dict):
        raise UpdateError("invalid")
    return data


# ---------------------------------------------------------------- wheel de la Release
def parse_wheel_version(name: Any) -> Optional[str]:
    """`checkpoint_client-X.Y.Z-py3-none-any.whl` -> `X.Y.Z` (semver válido); si no, None."""
    if not isinstance(name, str):
        return None
    m = _WHEEL.match(name)
    return m.group(1) if m and parse_semver(m.group(1)) else None


def pick_wheel(release: Any) -> Optional[Tuple[str, str]]:
    """(versión, url de descarga https) del wheel más alto de una Release estable; None si no hay ninguno."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    assets = release.get("assets")
    best: Optional[Tuple[str, str]] = None
    for a in assets if isinstance(assets, list) else []:
        if not isinstance(a, dict):
            continue
        v, url = parse_wheel_version(a.get("name")), a.get("browser_download_url")
        if v is None or not (isinstance(url, str) and url.startswith("https://")):
            continue
        if best is None or is_newer(v, best[0]):
            best = (v, url)
    return best


def pick_assets(release: Any) -> Optional[Tuple[str, str, Optional[str]]]:
    """(versión, url del wheel, url de su `<wheel>.sha256` o None) del wheel más alto de una Release estable."""
    picked = pick_wheel(release)
    if picked is None:
        return None
    version, url = picked
    name = url.rsplit("/", 1)[-1]
    sha_url: Optional[str] = None
    for a in release["assets"]:
        u = a.get("browser_download_url") if isinstance(a, dict) else None
        if (
            isinstance(a, dict)
            and a.get("name") == name + ".sha256"
            and isinstance(u, str)
            and u.startswith("https://")
        ):
            sha_url = u
            break
    return version, url, sha_url


def _https_asset(release: Dict[str, Any], name: str) -> Optional[str]:
    for a in release.get("assets") or []:
        u = a.get("browser_download_url") if isinstance(a, dict) else None
        if isinstance(a, dict) and a.get("name") == name and isinstance(u, str) and u.startswith("https://"):
            return u
    return None


def pick_setup(release: Any) -> Optional[Tuple[str, str, Optional[str]]]:
    """(versión del hub, url https del Setup, url https de su `.sha256` o None) del `Checkpoint-Setup-X.Y.Z.exe` más
    alto de una Release estable; nombre estricto. La versión es la del HUB, no la del cliente."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    assets = release.get("assets")
    best: Optional[Tuple[str, str]] = None
    for a in assets if isinstance(assets, list) else []:
        m = _SETUP.match(a.get("name")) if isinstance(a, dict) and isinstance(a.get("name"), str) else None
        url = a.get("browser_download_url") if m else None
        if not (m and parse_semver(m.group(1)) and isinstance(url, str) and url.startswith("https://")):
            continue
        if best is None or is_newer(m.group(1), best[0]):
            best = (m.group(1), url)
    if best is None:
        return None
    return best[0], best[1], _https_asset(release, f"Checkpoint-Setup-{best[0]}.exe.sha256")


# ---------------------------------------------------------------- caché
def _read_cache(cfg: str, source: str, now: float) -> Optional[Dict[str, Any]]:
    c = settings.load_settings(cfg, CACHE_FILE)
    t, latest, url = c.get("checked_at"), c.get("latest"), c.get("wheel_url")
    if c.get("source") != source or isinstance(t, bool) or not isinstance(t, (int, float)):
        return None
    if not 0 <= now - t < CACHE_TTL:  # caducada, o el reloj retrocedió
        return None
    if latest is not None and not (parse_semver(latest) and isinstance(url, str)):
        return None
    return {"latest": latest, "wheel_url": url if latest else None}


def _write_cache(cfg: str, source: str, now: float, latest: Optional[str], url: Optional[str]) -> None:
    try:
        settings.save_settings(
            cfg, {"source": source, "checked_at": now, "latest": latest, "wheel_url": url}, CACHE_FILE
        )
    except OSError:
        pass  # sin caché se consulta cada vez: no es un error para el usuario


# ---------------------------------------------------------------- comprobación
def check(
    cfg: str,
    current: str,
    *,
    fetch: Optional[Callable[[str, float], Dict[str, Any]]] = None,
    clock: Callable[[], float] = time.time,
    url: Optional[str] = None,
) -> Dict[str, Any]:
    """`{state, current, latest, wheel_url, reason}`. `state`: `available` (hay un wheel estrictamente mayor),
    `up_to_date` (incluye «la Release no trae wheel») o `error` (con `reason`, ver UpdateError)."""
    source = url or releases_url()
    out: Dict[str, Any] = {"state": "up_to_date", "current": current, "latest": None, "wheel_url": None, "reason": None}
    now = clock()
    found = _read_cache(cfg, source, now)
    if found is None:
        try:
            wheel = pick_wheel((fetch or fetch_latest)(source, TIMEOUT))
        except UpdateError as e:
            out.update(state="error", reason=e.reason)
            return out
        found = {"latest": wheel[0] if wheel else None, "wheel_url": wheel[1] if wheel else None}
        _write_cache(cfg, source, now, found["latest"], found["wheel_url"])
    out.update(latest=found["latest"], wheel_url=found["wheel_url"])
    if found["latest"] and is_newer(found["latest"], current):
        out["state"] = "available"
    return out


def find_latest(
    current: str,
    *,
    fetch: Optional[Callable[[str, float], Dict[str, Any]]] = None,
    url: Optional[str] = None,
) -> Dict[str, Any]:
    """Como `check` pero SIEMPRE con consulta fresca (sin leer ni escribir la caché) y con `sha_url`:
    `{state, current, latest, wheel_url, sha_url, setup_url, setup_sha_url, reason}` (los `setup_*` son el Setup de
    Windows de la misma Release, o None)."""
    out: Dict[str, Any] = {
        "state": "up_to_date",
        "current": current,
        "latest": None,
        "wheel_url": None,
        "sha_url": None,
        "setup_url": None,
        "setup_sha_url": None,
        "reason": None,
    }
    try:
        release = (fetch or fetch_latest)(url or releases_url(), TIMEOUT)
        found = pick_assets(release)
        setup = pick_setup(release)
    except UpdateError as e:
        out.update(state="error", reason=e.reason)
        return out
    if found:
        out.update(latest=found[0], wheel_url=found[1], sha_url=found[2])
        if setup:
            out.update(setup_url=setup[1], setup_sha_url=setup[2])
        if is_newer(found[0], current):
            out["state"] = "available"
    return out


# ---------------------------------------------------------------- descarga verificada
def parse_sha256(text: str, name: str) -> Optional[str]:
    """Hash (minúsculas) de un `.sha256` de `sha256sum`/`Get-FileHash`: «<hex>  <nombre>» o solo el hex. Si trae un
    nombre y no es el del wheel, None."""
    for line in (text or "").splitlines():
        parts = line.strip().split(None, 1)
        if not parts or not _HEX64.match(parts[0]):
            continue
        if len(parts) == 2 and parts[1].lstrip("*").strip() != name:
            continue
        return parts[0].lower()
    return None


def _open(opener: Any, url: str):
    req = urllib.request.Request(url, headers={"User-Agent": f"checkpoint-client/{__version__}"})
    return opener.open(req, timeout=TIMEOUT)


def _guard(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except UpdateError:
        raise
    except urllib.error.HTTPError as e:
        raise UpdateError("rate_limited" if e.code in (403, 429) else "http") from None
    except (socket.timeout, TimeoutError):
        raise UpdateError("timeout") from None
    except urllib.error.URLError as e:
        raise UpdateError("timeout" if isinstance(e.reason, (socket.timeout, TimeoutError)) else "network") from None
    except OSError:
        raise UpdateError("network") from None


def download_verified(
    wheel_url: str, sha_url: Optional[str], dest_dir: str, *, opener: Any = None, kind: str = "wheel"
) -> str:
    """Baja el wheel (o, con `kind="setup"`, el Setup de Windows) a `dest_dir` y devuelve su ruta SOLO si su SHA-256 coincide con el del `.sha256`. Lanza
    UpdateError (`no_sha256`, `not_https`, `sha_mismatch`, `too_large`, `invalid` o de red); nunca deja el fichero."""
    if not sha_url:
        raise UpdateError("no_sha256")
    if not (wheel_url.lower().startswith("https://") and sha_url.lower().startswith("https://")):
        raise UpdateError("not_https")
    name = urllib.parse.unquote(urllib.parse.urlsplit(wheel_url).path.rsplit("/", 1)[-1])
    ok = _SETUP.match(name) if kind == "setup" else parse_wheel_version(name)
    if not ok:
        raise UpdateError("invalid")
    limit = MAX_SETUP if kind == "setup" else MAX_WHEEL
    op = opener or _DOWNLOADER

    def read_sha() -> str:
        with _open(op, sha_url) as r:
            return r.read(MAX_SHA).decode("utf-8", "replace")

    expected = parse_sha256(_guard(read_sha), name)
    if expected is None:
        raise UpdateError("no_sha256")
    dest = os.path.join(dest_dir, name)

    def download() -> str:
        h, total = hashlib.sha256(), 0
        with _open(op, wheel_url) as r, open(dest, "wb") as out:
            while True:
                chunk = r.read(CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    raise UpdateError("too_large")
                h.update(chunk)
                out.write(chunk)
        return h.hexdigest()

    try:
        got = _guard(download)
        if got != expected:
            raise UpdateError("sha_mismatch")
    except BaseException:
        try:
            os.unlink(dest)
        except OSError:
            pass
        raise
    return dest
