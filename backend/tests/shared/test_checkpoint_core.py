"""checkpoint_core (paquete común con el plugin y el cliente) debe estar instalado junto al hub."""

from checkpoint_core.gameproc import is_game_env


def test_checkpoint_core_disponible():
    assert is_game_env({"SteamAppId": "10"}, 10, None) is True
