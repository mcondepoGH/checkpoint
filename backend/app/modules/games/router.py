"""API externa de juegos (API key, `GET /api/games`): lista de juegos y su último estado, para dispositivos sin SSH.
Se publica en el Swagger (tag `docs.GAMES_TAG`); documentación en `docs.py`. No choca con
`/api/games/{game}/hook-status` (sesión, `routers/sync.py`): otra ruta."""

import logging

from fastapi import APIRouter, Depends

from app.services.context import AppContext
from app.shared.sync.status import read_statuses
from app.modules.games import docs
from app.shared.api.docs.common import R401, R429
from app.shared.api.deps import Principal, get_ctx, hook_any

api_log = logging.getLogger(
    "checkpoint.api"
)  # DEBUG: una línea por petición /api y detalle por endpoint (sin secretos)

router = APIRouter(tags=[docs.GAMES_TAG], responses={401: R401, 429: R429})

STATUS_FIELDS = ("result", "code", "started", "finished")  # lista cerrada: sin mensaje, params, log ni conflicto


def device_path(g, device: str):
    """Ruta del save de `g` en `device` (tal cual la guarda el modelo: recortada y con `/`), o None si no hay. Nunca
    expone el diccionario `paths` ni las rutas de otros dispositivos."""
    v = g.paths.get(device)
    return v if isinstance(v, str) and v else None


@router.get(docs.GAMES_PATH, **docs.GAMES)
def list_games(p: Principal = Depends(hook_any), ctx: AppContext = Depends(get_ctx)):
    """[{id, name, enabled, steam_appid: int | null, status: {result, code, started, finished} | null}]. Con key de usuario, todos los juegos
    de la config, con `steam_appid` general y, si lo hay, `steam_appids` (appid por dispositivo); con key de
    dispositivo, solo los que tienen ese dispositivo en su lista, `steam_appid` es el EFECTIVO en ESE dispositivo (el
    suyo de `steam_appids` y, si no, el general; sin exponer los de otros dispositivos) y cada uno añade `path`: la
    ruta del save en ESE dispositivo (cadena) o null, y `process`: el proceso del juego (cadena) o null si no
    tiene. Con key de usuario no hay campo `path` ni `process`."""
    cfg = ctx.cfg()
    statuses = read_statuses(cfg.games)
    out = []
    for gid, g in cfg.games.items():
        if p.device is not None and p.device not in g.devices:
            continue
        item = {
            "id": gid,
            "name": g.name,
            "enabled": g.enabled,
            "steam_appid": g.effective_appid(p.device) if p.device is not None else g.steam_appid,
            "status": {k: st[k] for k in STATUS_FIELDS if k in st} if (st := statuses.get(gid)) else None,
        }
        if p.device is not None:
            item["path"] = device_path(g, p.device)
            item["process"] = g.process or None  # nombre del proceso del juego (el vigilante de un cliente sin SSH)
        elif g.steam_appids:  # solo con key de usuario, y solo si hay algo
            item["steam_appids"] = dict(g.steam_appids)
        out.append(item)
    api_log.debug("games (key): %d juegos dispositivo=%s", len(out), p.device)
    return out
