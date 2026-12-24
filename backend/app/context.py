"""Estado compartido de la app (una instancia por `create_app`): sesión, config, ejecuciones, scheduler, hook y
comprobador de actualizaciones. Los routers lo reciben con `Depends(get_ctx)` (ver `shared/api/deps.py`); no hay globales."""

from typing import Callable, Optional

from app.shared.cloud.worker import CloudWorker
from app.shared.config.models import Config, describe
from app.shared.config.store import ConfigStore
from app.core import updates
from app.core.errors import ApiError
from app.core import settings
from app.shared.sync.engine import purge_logs
from app.shared.sync.scheduler import Scheduler
from app.modules.cloud.recovery import Recovery
from app.modules.games.service import resolve_game_id
from app.modules.orphans import service as orphans
from app.modules.hook.service import HookService
from app.modules.pairing.service import PairingService
from app.shared.sync.runs import RunRegistry, game_busy
from app.modules.updates.service import SelfUpdater, sync_running
from app.modules.steam.service import SteamService


class AppContext:
    def __init__(self, auth):
        self.auth = auth
        self.store = ConfigStore()
        self.runs = RunRegistry()
        self.scheduler = Scheduler(self.auto_cfg, self.runs.active)
        self.checker = updates.UpdateChecker()
        self.updater = SelfUpdater(self.checker, busy=lambda: sync_running(self.scheduler, self.runs))
        self.hooks = HookService(self.scheduler, self.runs, self.auto_cfg)
        self.scheduler.maintenance.append(self.hooks.purge_staging)  # purga horaria del staging de subidas HTTP
        self.pairing = PairingService(
            self.store, self.cfg, auth.user, auth.clock
        )  # solicitudes de vinculación (memoria)
        self.scheduler.maintenance.append(self.pairing.purge)  # caducadas
        self.steam = SteamService(
            self.store, auth.clock, lambda g: game_busy(self.scheduler, self.runs, g)
        )  # sugerencias de appid de Steam (memoria) y descartes (disco)
        self.scheduler.maintenance.append(self.steam.purge)  # sugerencias caducadas y descartes huérfanos
        self.scheduler.maintenance.append(self.purge_trash)  # papelera de datos sin dispositivo ni juego: lo caducado
        self.scheduler.maintenance.append(lambda: purge_logs(settings.DATA_DIR))  # registros de sync de más de 30 días
        self.cloud = CloudWorker(self.auto_cfg)  # subida de las copias a la nube (hilo propio, solo si está activada)
        self.recovery = Recovery(self.auto_cfg)  # baja de la nube lo que falte, cuando se pide

    def purge_trash(self) -> int:
        return orphans.purge_expired()

    @property
    def watcher(self):
        return self.hooks.watcher

    def _config(self, error: Callable[[Optional[dict]], Exception]) -> Config:
        snap = (
            self.store.snapshot()
        )  # recarga si el fichero cambió; cada ejecución conserva la Config con la que empezó
        if snap.error:
            raise error(snap.error)
        return snap.cfg

    def cfg(self) -> Config:
        """Config vigente para las peticiones: si el fichero es inválido, 500 `err.main.config_file_invalid`."""
        return self._config(lambda cause: ApiError(500, "err.main.config_file_invalid", cause=cause))

    def auto_cfg(self) -> Config:
        """Config para las tareas en segundo plano (scheduler, vigilante): si es inválida, RuntimeError."""
        return self._config(lambda cause: RuntimeError(f"config.yaml inválido: {describe(cause)}"))

    def game_id(self, ref: str) -> str:
        """Id del juego a partir de la ruta (id o nombre). 404 si no existe, 409 si es ambiguo."""
        return resolve_game_id(self.cfg(), ref)
