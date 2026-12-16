"""Tiempos del vigilante de cierre guardables en la config: guardado > variable de entorno > valor de fábrica."""

import pytest

from app.core import settings
from app.shared.config.models import Config
from app.shared.sync.watcher import effective_watch, watch_defaults
from test_hook_close import cl, hist, hopen, mk, wait_for, watches, write_config  # noqa: F401 (fixtures)
from test_hook_opened import PW

FIELDS = {
    "watch_poll": ("poll", "HOOK_POLL", 5, 300),
    "watch_settle": ("settle", "HOOK_SETTLE", 0, 300),
    "watch_first_seen": ("first_seen", "HOOK_FIRST_SEEN", 60, 1800),
    "watch_misses": ("misses", "HOOK_MISSES", 1, 10),
}


@pytest.mark.parametrize("field", FIELDS)
def test_precedence_saved_over_env_over_factory(field, monkeypatch):
    key, attr, lo, _ = FIELDS[field]
    monkeypatch.setattr(settings, attr, 42)  # «variable de entorno»
    assert watch_defaults()[key] == 42
    assert effective_watch(Config())[key] == 42  # sin guardado: env
    assert effective_watch(Config(**{field: lo}))[key] == lo  # guardado gana
    assert watch_defaults()[key] == 42  # los defectos no incluyen lo guardado


def test_pydantic_range_limits():
    for field, (_, _, lo, hi) in FIELDS.items():
        Config(**{field: lo})
        Config(**{field: hi})
        for bad in (lo - 1, hi + 1, 1.5, "7"):
            with pytest.raises(Exception):
                Config(**{field: bad})


def _put(c, **extra):
    c.post("/api/login", json={"user": "admin", "password": PW})
    snap = c.get("/api/config").json()
    cfg = {**snap["config"], **extra}
    return c.put("/api/config", json={"config": cfg, "base_version": snap["version"]})


@pytest.mark.parametrize("field", FIELDS)
def test_put_range_errors_per_field(cl, field):
    _, _, lo, hi = FIELDS[field]
    for bad in (lo - 1, hi + 1):
        r = _put(cl, **{field: bad})
        assert r.status_code == 422, (field, bad)
        err = r.json()["errors"][field]
        assert err["code"] == "err.config.watch_range" and err["params"] == {"min": lo, "max": hi}
    assert _put(cl, **{field: lo}).status_code == 200
    assert _put(cl, **{field: hi}).status_code == 200


def test_get_config_exposes_watch_defaults(cl, monkeypatch):
    monkeypatch.setattr(settings, "HOOK_POLL", 30.0)
    cl.post("/api/login", json={"user": "admin", "password": PW})
    body = cl.get("/api/config").json()
    assert body["watch_defaults"]["poll"] == 30.0
    assert set(body["watch_defaults"]) == {"poll", "settle", "first_seen", "misses"}


def test_arm_receives_saved_effective_times(cl, monkeypatch):
    seen = []
    real = cl.app.state.watcher.arm
    monkeypatch.setattr(cl.app.state.watcher, "arm", lambda g, d, times=None: (seen.append(times), real(g, d, times)))
    assert _put(cl, watch_poll=7, watch_settle=3, watch_first_seen=90).status_code == 200
    assert hopen(cl).status_code == 200
    assert seen == [(7, 3, 90, settings.HOOK_MISSES)]


def test_never_seen_uses_effective_first_seen(cl):
    assert _put(cl, watch_poll=5, watch_settle=0, watch_first_seen=60).status_code == 200
    hopen(cl)
    cl.sim.ticking = True
    assert wait_for(lambda: watches(cl).json() == [])
    h = hist("hook_closed")
    assert h[0]["code"] == "err.hook.never_seen" and h[0]["params"] == {"seconds": 60}
    assert cl.sim.t == 60.0


def test_config_change_does_not_alter_running_watch(cl):
    hopen(cl)
    before = watches(cl).json()[0]["poll"]
    assert _put(cl, watch_poll=200).status_code == 200
    assert watches(cl).json()[0]["poll"] == before
