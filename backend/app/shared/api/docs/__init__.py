"""Swagger/OpenAPI de la API externa (la de la API key): `install` monta los endpoints de la documentación y `common`
y `models` reúnen lo compartido. La documentación de cada operación vive en el `docs.py` de su módulo
(`modules/hook`, `modules/games`, `modules/pairing`, `modules/steam`); `main.py` reúne sus tags."""

from app.shared.api.docs.common import (
    R401,
    R401_SESSION,
    R403_ORIGIN,
    R429,
    SECURITY_PAIRING,
    SECURITY_SESSION,
)
from app.shared.api.docs.install import (
    ASSETS,
    ASSETS_DIR,
    ASSETS_URL,
    DESCRIPTION,
    DOCS_URL,
    KEY_KINDS,
    OPENAPI_URL,
    SECURITY,
    TITLE,
    install,
    iter_api_routes,
    patch_schema,
)

__all__ = [
    "ASSETS",
    "ASSETS_DIR",
    "ASSETS_URL",
    "DESCRIPTION",
    "DOCS_URL",
    "KEY_KINDS",
    "OPENAPI_URL",
    "R401",
    "R401_SESSION",
    "R403_ORIGIN",
    "R429",
    "SECURITY",
    "SECURITY_PAIRING",
    "SECURITY_SESSION",
    "TITLE",
    "install",
    "iter_api_routes",
    "patch_schema",
]
