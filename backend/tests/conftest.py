import pytest


@pytest.fixture(autouse=True)
def _runtime_native_por_defecto(monkeypatch):
    """Los tests no dependen de si la máquina es un contenedor (/.dockerenv): por defecto, modo nativo.
    Los que prueban Docker lo fijan con monkeypatch.setenv("CHECKPOINT_RUNTIME", "docker")."""
    monkeypatch.setenv("CHECKPOINT_RUNTIME", "native")


@pytest.fixture(autouse=True)
def _history_listeners_aislados():
    """Los listeners de `history` son estado de módulo (`create_app` registra el de avisos): cada test parte de cero."""
    from app.shared.users import history

    saved = list(history._listeners)
    history.clear_listeners()
    yield
    history.clear_listeners()
    for cb in saved:
        history.add_listener(cb)
