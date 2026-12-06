"""`create_app` engancha los avisos al historial una sola vez, aunque se creen varias apps."""

from app.main import create_app
from app.modules.notifications import service
from app.shared.api.auth import Auth
from app.shared.users import history


def test_notify_listener_registered_once():
    assert service.notify_entry not in history._listeners
    create_app(Auth("admin", "pw-de-prueba-123", 1, rounds=4))
    create_app(Auth("admin", "pw-de-prueba-123", 1, rounds=4))
    assert history._listeners.count(service.notify_entry) == 1
