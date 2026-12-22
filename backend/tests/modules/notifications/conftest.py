import pytest
import pywebpush

from app.core import settings
from push_helpers import Pushes


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    return tmp_path / "data"


@pytest.fixture
def pushes(data_dir, monkeypatch):
    p = Pushes()
    monkeypatch.setattr(pywebpush, "webpush", p)
    return p
