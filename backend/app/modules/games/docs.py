"""Documentación OpenAPI de `GET /api/games` (API key): tag, ruta pública y descripción de la operación. Solo describe."""

from app.shared.api.docs.common import ok
from app.shared.api.docs.models import GameItem

GAMES_TAG = "Juegos (API key)"
GAMES_PATH = "/api/games"  # ruta pública exacta; `/api/games/{game}/...` sigue siendo interna (sesión)

GAMES_TAG_DESCRIPTION = (
    "Ruta `GET /api/games`: lista de juegos y su estado, con la API key de usuario (todos los juegos) o de "
    "dispositivo (solo los suyos, y cada uno con la ruta del guardado en ese dispositivo)."
)

GAMES = dict(
    summary="Listar los juegos y su estado",
    description="Con la key de **usuario**, todos los juegos de la configuración; con la de **dispositivo**, solo los "
    "que tienen ese dispositivo en su lista. Con el resultado de su última sincronización, para consultarlo "
    "desde un dispositivo sin SSH. `steam_appid` es el id de Steam del juego (entero) o `null` si no tiene: con key de dispositivo, el efectivo en ese dispositivo (su `steam_appids` y, si no, el general, sin exponer los de otros dispositivos); con key de usuario, el general y, si el juego lo tiene, `steam_appids` (`{dispositivo: appid}`). `status` es `null` si el juego aún no se ha sincronizado. Solo lectura: no "
    "sincroniza nada y no devuelve dispositivos ni ajustes. Con clave de dispositivo incluye la ruta del guardado en ese "
    "dispositivo (`path`: cadena, o `null` si no tiene ruta) y solo la de ese dispositivo; con la de usuario no hay `path`.",
    responses={
        200: ok(
            list[GameItem],
            "Lista de juegos (puede estar vacía).",
            (
                "games",
                "Un juego con appid de Steam y sincronizado, y otro sin appid ni sincronizar",
                [
                    {
                        "id": "g1",
                        "name": "Mi Juego",
                        "enabled": True,
                        "steam_appid": 1245620,
                        "status": {
                            "result": "ok",
                            "code": "err.sync.done",
                            "started": "2026-01-15T18:30:12",
                            "finished": "2026-01-15T18:30:14",
                        },
                    },
                    {"id": "g2", "name": "Otro Juego", "enabled": True, "steam_appid": None, "status": None},
                ],
            ),
            (
                "device",
                "Con key de dispositivo (`ckd_`): cada juego lleva `path` y `process`, con valor y sin él",
                [
                    {
                        "id": "g1",
                        "name": "Mi Juego",
                        "enabled": True,
                        "steam_appid": 1245620,
                        "status": None,
                        "path": "/home/deck/.local/share/Mi Juego/saves",
                        "process": "MiJuego.exe",
                    },
                    {
                        "id": "g2",
                        "name": "Otro Juego",
                        "enabled": True,
                        "steam_appid": None,
                        "status": None,
                        "path": None,
                        "process": None,
                    },
                ],
            ),
            (
                "user_per_device",
                "Con key de usuario: un atajo con appid por dispositivo lleva `steam_appids`",
                [
                    {
                        "id": "dq7",
                        "name": "Dragon Quest VII",
                        "enabled": True,
                        "steam_appid": 2389644016,
                        "steam_appids": {"omarchy-1a2b3c4d": 3928137182},
                        "status": None,
                    },
                ],
            ),
            ("empty", "Sin juegos configurados", []),
        )
    },
)
