import json

import pytest
from fastapi.testclient import TestClient

from app.core import settings, updates
from app.shared.api.auth import Auth
from app.main import create_app

from test_api import PW, login


@pytest.fixture(autouse=True)
def _plataforma_windows(monkeypatch):
    """Los tests de esta pieza asumen el asset de Windows (el de Linux tiene sus propios tests al final)."""
    monkeypatch.setattr(updates, "platform_name", lambda: "windows")


def rel(tag, **kw):
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "body": f"notas {tag}",
        "html_url": f"https://github.com/o/r/releases/tag/{tag}",
        **kw,
    }


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(updates, "installed_version", lambda: "0.4.2")
    t = [1_000_000.0]
    calls = []

    def make(releases=None, exc=None):
        def fetch(repo):
            calls.append(repo)
            if exc:
                raise exc
            return releases

        return updates.UpdateChecker(fetch=fetch, clock=lambda: t[0])

    return make, t, calls


def test_stable_channel_ignores_prereleases_and_drafts(env):
    make, _, _ = env
    c = make(
        [rel("v0.9.0", prerelease=True), rel("v0.8.0", draft=True), rel("v0.5.0"), rel("v0.4.9"), rel("v0.5.0-rc1")]
    )
    s = c.state()
    assert s["ultima"] == "0.5.0" and s["hay_actualizacion"] is True and s["actual"] == "0.4.2"
    assert s["notas"] == "notas v0.5.0" and s["url"].endswith("/v0.5.0") and s["comprobado_en"]
    assert s["error"] is None


def test_no_update_when_same_or_older(env):
    make, _, _ = env
    assert make([rel("v0.4.2")]).state()["hay_actualizacion"] is False
    assert make([rel("v0.1.0")]).state()["hay_actualizacion"] is False


def test_unknown_installed_version_never_offers_update(env, monkeypatch):
    make, _, _ = env
    monkeypatch.setattr(updates, "installed_version", lambda: "desconocida")
    s = make([rel("v9.0.0")]).state()
    assert s["hay_actualizacion"] is False and s["actual"] == "desconocida"


def test_cache_memory_and_disk(env, monkeypatch):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    c.state()
    c.state()
    assert len(calls) == 1
    # otra instancia (reinicio) usa la caché en disco
    c2 = make([rel("v0.6.0")])
    assert c2.state()["ultima"] == "0.5.0" and len(calls) == 1
    # caduca a las 6 h
    t[0] += 6 * 3600 + 1
    assert c2.state()["ultima"] == "0.6.0" and len(calls) == 2


def test_cache_ttl(env, monkeypatch):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    c.state()
    t[0] += updates.CACHE_TTL - 10
    c.state()
    assert len(calls) == 1
    t[0] += 20
    c.state()
    assert len(calls) == 2


def test_network_error_is_silent_and_keeps_old_data(env):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    c.state()
    t[0] += 7 * 3600
    c2 = make(exc=OSError("sin red"))
    s = c2.state()
    assert s["hay_actualizacion"] is True and s["ultima"] == "0.5.0"  # conserva lo último conocido
    # primer arranque sin red (sin caché): sin ultima, sin excepción
    (settings.DATA_DIR / updates.CACHE_FILE).unlink()
    s = updates.UpdateChecker(fetch=lambda r: (_ for _ in ()).throw(ValueError("x")), clock=lambda: t[0]).state()
    assert s["ultima"] is None and s["hay_actualizacion"] is False


def test_failure_not_retried_immediately(tmp_path, env):
    make, t, calls = env
    c = make(exc=OSError("x"))
    c.state()
    c.state()
    assert len(calls) == 1
    t[0] += updates.RETRY_AFTER + 1
    c.state()
    assert len(calls) == 2


def test_error_detalle_ssl(env, caplog):
    import ssl
    import urllib.error

    make, t, calls = env
    exc = urllib.error.URLError(ssl.SSLCertVerificationError("CERTIFICATE_VERIFY_FAILED: unable to get local issuer"))
    with caplog.at_level("WARNING", logger="checkpoint.updates"):
        s = make(exc=exc).state()
    assert s["error"] == "no se pudo comprobar"
    assert s["error_detalle"].startswith("URLError: ")
    assert "CERTIFICATE_VERIFY_FAILED" in s["error_detalle"]
    recs = [r for r in caplog.records if r.name == "checkpoint.updates"]
    assert len(recs) == 1 and recs[0].levelname == "WARNING"
    assert "CERTIFICATE_VERIFY_FAILED" in recs[0].getMessage()


def test_error_detalle_rate_limited(env):
    import email.message
    import urllib.error

    make, t, calls = env
    h = email.message.Message()
    h["X-RateLimit-Remaining"] = "0"
    exc = urllib.error.HTTPError("https://api.github.com/x", 403, "rate limit exceeded", h, None)
    c = make(exc=exc)
    s = c.state()
    assert s["error_detalle"] == "HTTP 403 (rate limit)"
    assert c._cache["rate_limited"] is True
    # 403 sin cabecera de límite: no es rate limit
    t[0] += updates.RETRY_AFTER + 1
    c2 = make(exc=urllib.error.HTTPError("https://x", 403, "Forbidden", email.message.Message(), None))
    s2 = c2.state()
    assert s2["error_detalle"].startswith("HTTP 403") and "rate limit" not in s2["error_detalle"]
    assert c2._cache["rate_limited"] is False


def test_error_detalle_truncated(env):
    make, t, calls = env
    s = make(exc=OSError("x" * 1000)).state()
    assert len(s["error_detalle"]) <= 300


def test_error_detalle_cleared_on_success(env):
    make, t, calls = env
    c = make(exc=OSError("sin red"))
    assert c.state()["error_detalle"] == "OSError: sin red"
    t[0] += updates.RETRY_AFTER + 1
    c._fetch = lambda repo: [rel("v0.5.0")]
    s = c.state()
    assert s["error"] is None and s["error_detalle"] is None
    assert "error_detalle" not in c._cache


def test_error_detalle_old_cache_without_field(env):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    c.state()
    cache = json.loads((settings.DATA_DIR / updates.CACHE_FILE).read_text(encoding="utf-8"))
    cache["ok"] = False
    cache.pop("error_detalle", None)
    (settings.DATA_DIR / updates.CACHE_FILE).write_text(json.dumps(cache), encoding="utf-8")
    s = make([rel("v0.5.0")]).state()
    assert s["error"] == "no se pudo comprobar" and s["error_detalle"] is None


def test_error_detalle_not_applicable(env, monkeypatch):
    make, t, calls = env
    monkeypatch.setattr(updates, "applicable", lambda: False)
    assert make([]).state()["error_detalle"] is None


def test_disabled_makes_no_request(env):
    make, _, calls = env
    c = make([rel("v0.5.0")])
    c.set_enabled(False)
    s = c.state(refresh=True)
    assert calls == [] and s["habilitado"] is False and s["hay_actualizacion"] is False
    assert make([rel("v0.5.0")]).state()["habilitado"] is False  # persistido
    c.set_enabled(True)
    assert c.state()["habilitado"] is True and len(calls) == 1


def test_refresh_rate_limited(env):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    assert c.state(refresh=True).get("limitado") is None and len(calls) == 1
    t[0] += 10
    assert c.state(refresh=True)["limitado"] is True and len(calls) == 1  # dos forzados seguidos
    t[0] += updates.MIN_REFRESH
    s = c.state(refresh=True)
    assert len(calls) == 2 and not s.get("limitado")


def test_automatic_fetch_does_not_limit_manual_refresh(env):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    c.state()  # automático
    t[0] += 10
    s = c.state(refresh=True)
    assert not s.get("limitado") and len(calls) == 2
    t[0] += 10
    assert c.state()["ultima"] == "0.5.0"  # automático dentro de TTL: sin red
    assert c.state(refresh=True)["limitado"] is True and len(calls) == 2


def test_automatic_fetch_keeps_forced_at(env):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    c.state(refresh=True)
    t[0] += 30
    c.state(refresh=True)  # limitado, no toca la caché
    t[0] += updates.CACHE_TTL
    c.state()  # automático por TTL: no mueve forced_at
    assert len(calls) == 2
    assert c.state(refresh=True).get("limitado") is None and len(calls) == 3


def test_manual_refresh_not_limited_after_failure(env):
    make, t, calls = env
    c = make(exc=OSError("x"))
    s = c.state(refresh=True)
    assert s["error"] == "no se pudo comprobar" and not s.get("limitado")
    t[0] += 5
    s = c.state(refresh=True)
    assert not s.get("limitado") and len(calls) == 2


def test_channel_change_then_manual_refresh_not_limited(env):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    c.state(refresh=True)
    t[0] += 5
    c.set_channel("beta")
    c.state()  # lo que hace PUT /api/updates: fetch nuevo
    t[0] += 5
    s = c.state(refresh=True)
    assert not s.get("limitado") and len(calls) == 3


def test_old_cache_without_forced_at(env):
    make, t, calls = env
    c = make([rel("v0.5.0")])
    c.state()
    cache = json.loads((settings.DATA_DIR / updates.CACHE_FILE).read_text(encoding="utf-8"))
    cache.pop("forced_at", None)
    (settings.DATA_DIR / updates.CACHE_FILE).write_text(json.dumps(cache), encoding="utf-8")
    c2 = make([rel("v0.5.0")])
    t[0] += 5
    s = c2.state(refresh=True)
    assert not s.get("limitado") and s["ultima"] == "0.5.0" and len(calls) == 2


def test_url_and_notes_sanitised(env):
    make, _, _ = env
    s = make([rel("v0.5.0", html_url="javascript:alert(1)", body="x" * 20000)]).state()
    assert s["url"] is None and len(s["notas"]) <= updates.NOTES_MAX


def test_fetch_https_only_and_parses(monkeypatch):
    seen = {}

    class R:
        def __init__(self, data):
            self.data = data

        def read(self, n=-1):
            return self.data[:n] if n >= 0 else self.data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Opener:
        def open(self, req, timeout=None):
            seen["url"], seen["timeout"] = req.full_url, timeout
            return R(json.dumps([rel("v1.0.0")]).encode())

    monkeypatch.setattr(updates, "_opener", lambda: Opener())
    out = updates.fetch_releases("o/r")
    assert seen["url"].startswith("https://api.github.com/repos/o/r/releases") and seen["timeout"] <= 10
    assert out[0]["tag_name"] == "v1.0.0"


def test_fetch_rejects_non_list(monkeypatch):
    class R:
        def read(self, n=-1):
            return b'{"message":"rate limit"}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(updates, "_opener", lambda: type("O", (), {"open": lambda s, r, timeout=None: R()})())
    with pytest.raises(ValueError):
        updates.fetch_releases("o/r")


def test_redirect_to_http_refused():
    h = updates._HttpsOnly()
    import urllib.request

    with pytest.raises(Exception):
        h.redirect_request(urllib.request.Request("https://api.github.com/x"), None, 302, "x", {}, "http://evil/x")


def test_installed_version_file(tmp_path, monkeypatch):
    f = tmp_path / "VERSION"
    monkeypatch.setattr(updates, "_version_files", lambda: [f])
    f.write_text("v1.2.3\n", encoding="utf-8")
    assert updates.installed_version() == "1.2.3"
    f.write_text("dev\n", encoding="utf-8")
    assert updates.installed_version() == "desconocida"
    monkeypatch.setattr(updates, "_version_files", lambda: [tmp_path / "nada"])
    assert updates.installed_version() == "desconocida"


def test_repo_version_file_matches_semver():
    v = updates.installed_version()
    assert updates.parse_semver(v) is not None and updates.format_semver(v) == v  # admite pre-release (1.0.0-rc.1)


# ---- endpoints ----
@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CONFIG_PATH", tmp_path / "config" / "config.yaml")
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(settings, "STATIC_DIR", tmp_path / "static")
    monkeypatch.setattr(updates, "installed_version", lambda: "0.4.2")
    calls = []
    monkeypatch.setattr(updates, "fetch_releases", lambda repo: calls.append(repo) or [rel("v0.5.0")])
    t = [1000.0]
    c = TestClient(create_app(Auth("admin", PW, 1, clock=lambda: t[0], rounds=4)))
    c.calls = calls
    return c


def test_endpoints_require_session(api):
    assert api.get("/api/updates").status_code == 401
    assert api.put("/api/updates", json={"enabled": False}).status_code == 401
    assert api.calls == []


def test_endpoints(api):
    login(api)
    s = api.get("/api/updates").json()
    assert (
        s["hay_actualizacion"] is True and s["ultima"] == "0.5.0" and s["habilitado"] is True and s["actual"] == "0.4.2"
    )
    r = api.put("/api/updates", json={"enabled": False})
    assert r.status_code == 200 and r.json()["habilitado"] is False
    n = len(api.calls)
    assert api.get("/api/updates?refresh=1").json()["hay_actualizacion"] is False
    assert len(api.calls) == n
    assert api.put("/api/updates", json={"enabled": "si"}).status_code == 422


# ---- canal de pruebas (beta) ----
def test_semver_prerelease_order():
    k = updates.parse_semver
    order = [
        "0.5.0-alpha",
        "0.5.0-alpha.1",
        "0.5.0-alpha.beta",
        "0.5.0-beta",
        "0.5.0-beta.2",
        "0.5.0-beta.11",
        "0.5.0-rc.1",
        "0.5.0-rc.2",
        "0.5.0",
        "0.5.1-rc.1",
        "0.5.1",
        "0.10.0",
    ]
    keys = [k(v) for v in order]
    assert all(x is not None for x in keys)
    assert keys == sorted(keys) and len(set(keys)) == len(keys)
    assert k("0.5.0-rc.1") < k("0.5.0") and k("0.5.0-rc.2") > k("0.5.0-rc.1")
    assert k("0.5.0-rc.10") > k("0.5.0-rc.9")  # numéricos como número
    assert k("0.5.0-1") < k("0.5.0-a")  # numérico < alfanumérico
    assert k("v0.5.0+build7") == k("0.5.0")  # la build se ignora
    for bad in ("0.5.0-", "0.5.0-rc..1", "0.5.0-01", "x", "", None, "1.2.3.4", "0.5.0-rc_1"):
        assert k(bad) is None
    assert updates.format_semver("v0.5.0-rc.1+b") == "0.5.0-rc.1" and updates.format_semver("1.2") == "1.2.0"


def test_pick_latest_channels():
    rels = [
        rel("v0.5.0-rc.2", prerelease=True),
        rel("v0.5.0-rc.1", prerelease=True),
        rel("v0.4.9"),
        rel("v0.9.0", draft=True),
        rel("v0.6.0-beta.1", prerelease=True),
    ]
    assert updates.pick_latest(rels)["version"] == "0.4.9"
    assert updates.pick_latest(rels, "stable")["version"] == "0.4.9"
    b = updates.pick_latest(rels, "beta")
    assert b["version"] == "0.6.0-beta.1" and b["prerelease"] is True
    # la estable 0.5.0 gana a sus propios rc; borradores nunca
    b = updates.pick_latest(rels + [rel("v0.5.0")], "beta")
    assert b["version"] == "0.6.0-beta.1"
    b = updates.pick_latest([rel("v0.5.0"), rel("v0.5.0-rc.2", prerelease=True)], "beta")
    assert b["version"] == "0.5.0" and b["prerelease"] is False
    assert updates.pick_latest([rel("v0.9.0", draft=True)], "beta") is None
    # sufijo en el tag aunque GitHub no la marque como pre-release: no es estable
    assert updates.pick_latest([rel("v0.7.0-rc.1")], "stable") is None
    assert updates.pick_latest([rel("v0.7.0-rc.1")], "beta")["prerelease"] is True
    # desconocido -> stable
    assert updates.pick_latest(rels, "raro")["version"] == "0.4.9"


def test_beta_state_offers_prerelease(env):
    make, _, _ = env
    c = make([rel("v0.5.0-rc.1", prerelease=True), rel("v0.4.2")])
    assert c.state()["hay_actualizacion"] is False and c.state()["canal"] == "stable"
    c.set_channel("beta")
    s = c.state()
    assert (
        s["canal"] == "beta"
        and s["ultima"] == "0.5.0-rc.1"
        and s["prerelease"] is True
        and s["hay_actualizacion"] is True
    )


def test_channel_change_invalidates_cache(env):
    make, t, calls = env
    c = make([rel("v0.5.0-rc.1", prerelease=True), rel("v0.4.5")])
    assert c.state()["ultima"] == "0.4.5" and len(calls) == 1
    c.set_channel("beta")
    assert c.state()["ultima"] == "0.5.0-rc.1" and len(calls) == 2  # sin esperar al TTL
    c.set_channel("stable")
    assert c.state()["ultima"] == "0.4.5" and len(calls) == 3
    # tras un fallo de red en el cambio no se arrastra el resultado del otro canal
    c.set_channel("beta")
    c2 = make(exc=OSError("x"))
    t[0] += 1
    c2._cache = None
    assert c2.state()["ultima"] is None


def test_cache_without_channel_is_not_reused(env):
    make, _, calls = env
    make([rel("v0.5.0")]).state()
    p = settings.DATA_DIR / updates.CACHE_FILE
    d = json.loads(p.read_text(encoding="utf-8"))
    d.pop("channel")
    p.write_text(json.dumps(d), encoding="utf-8")
    c2 = make([rel("v0.6.0")])
    assert c2.state()["ultima"] == "0.6.0" and len(calls) == 2


def test_no_downgrade(env, monkeypatch):
    make0, _, _ = env

    def make(rels):
        (settings.DATA_DIR / updates.CACHE_FILE).unlink(missing_ok=True)  # cada caso parte sin caché
        return make0(rels)

    monkeypatch.setattr(updates, "installed_version", lambda: "0.5.0-rc.1")
    # en una pre-release y canal estable: la estable menor no se ofrece
    assert make([rel("v0.4.9")]).state()["hay_actualizacion"] is False
    # la estable mayor sí
    assert make([rel("v0.5.0")]).state()["hay_actualizacion"] is True
    # beta: el siguiente rc sí, el mismo no, el anterior no
    c = make([rel("v0.5.0-rc.2", prerelease=True)])
    c.set_channel("beta")
    assert c.state()["hay_actualizacion"] is True
    c = make([rel("v0.5.0-rc.1", prerelease=True)])
    c.set_channel("beta")
    assert c.state()["hay_actualizacion"] is False
    c = make(
        [
            rel(
                "v0.4.0",
            ),
            rel("v0.5.0-beta.3", prerelease=True),
        ]
    )
    c.set_channel("beta")
    assert c.state()["hay_actualizacion"] is False
    # estable instalada 0.5.0 no baja a una pre-release menor
    monkeypatch.setattr(updates, "installed_version", lambda: "0.5.0")
    c = make([rel("v0.5.0-rc.9", prerelease=True)])
    c.set_channel("beta")
    assert c.state()["hay_actualizacion"] is False


def test_installed_version_accepts_prerelease(tmp_path, monkeypatch):
    f = tmp_path / "VERSION"
    f.write_text("v0.5.0-rc.1\n", encoding="utf-8")
    monkeypatch.setattr(updates, "_version_files", lambda: [f])
    assert updates.installed_version() == "0.5.0-rc.1"


def test_channel_persist_and_validation(env):
    make, _, _ = env
    c = make([rel("v0.5.0")])
    assert c.channel() == "stable" and c.enabled() is True  # valores por defecto
    c.set_channel("beta")
    assert make([]).channel() == "beta"
    c.set_channel("stable")
    assert json.loads((settings.DATA_DIR / updates.SETTINGS_FILE).read_text(encoding="utf-8")) == {"channel": "stable"}
    with pytest.raises(ValueError):
        c.set_channel("nightly")
    (settings.DATA_DIR / updates.SETTINGS_FILE).write_text('{"channel": 7}', encoding="utf-8")
    assert make([]).channel() == "stable"  # fichero corrupto -> stable


def test_enabled_and_channel_do_not_clobber_each_other(env):
    make, _, _ = env
    c = make([rel("v0.5.0")])
    c.set_channel("beta")
    c.set_enabled(False)
    c2 = make([])
    assert c2.channel() == "beta" and c2.enabled() is False
    c2.set_channel("stable")
    assert c2.enabled() is False


def test_endpoints_channel(api, monkeypatch):
    monkeypatch.setattr(updates, "fetch_releases", lambda repo: [rel("v0.5.0"), rel("v0.6.0-rc.1", prerelease=True)])
    login(api)
    s = api.get("/api/updates").json()
    assert s["canal"] == "stable" and s["prerelease"] is False and s["ultima"] == "0.5.0"
    r = api.put("/api/updates", json={"channel": "beta"})  # parcial: no toca «enabled»
    assert r.status_code == 200
    j = r.json()
    assert j["canal"] == "beta" and j["habilitado"] is True and j["ultima"] == "0.6.0-rc.1" and j["prerelease"] is True
    r = api.put("/api/updates", json={"enabled": False})  # parcial: no toca «channel»
    assert r.json()["canal"] == "beta" and r.json()["habilitado"] is False
    r = api.put("/api/updates", json={"enabled": True, "channel": "stable"})
    assert r.json()["canal"] == "stable" and r.json()["habilitado"] is True and r.json()["prerelease"] is False


def test_put_validation_is_atomic(api):
    login(api)
    for body in (
        {"channel": "nightly"},
        {"channel": 3},
        {"channel": None},
        {},
        {"enabled": "si", "channel": "beta"},
        {"enabled": False, "channel": "x"},
    ):
        r = api.put("/api/updates", json=body)
        assert r.status_code == 422, body
    s = api.get("/api/updates").json()
    assert s["canal"] == "stable" and s["habilitado"] is True  # nada se aplicó a medias


# ---- solo instalación nativa (en Docker, inactiva) ----
def _boom(*a, **k):
    raise AssertionError("no debe haber red")


def test_native_is_applicable(env):
    make, _, calls = env
    s = make([rel("v0.5.0")]).state()
    assert s["aplicable"] is True and s["hay_actualizacion"] is True and len(calls) == 1


def test_docker_no_network_no_cache(env, monkeypatch, tmp_path):
    make, _, calls = env
    monkeypatch.setenv("CHECKPOINT_RUNTIME", "docker")
    monkeypatch.setattr(updates, "fetch_releases", _boom)
    c = make([rel("v0.5.0")])
    for refresh in (False, True):
        s = c.state(refresh=refresh)
        assert s["aplicable"] is False and s["error"] is None and s["hay_actualizacion"] is False
        assert s["habilitado"] is False and s["ultima"] is None and s["comprobado_en"] is None
    assert calls == [] and list(tmp_path.iterdir()) == []  # ni red ni caché escrita


def test_endpoints_docker(api, monkeypatch):
    monkeypatch.setenv("CHECKPOINT_RUNTIME", "docker")
    monkeypatch.setattr(updates, "fetch_releases", _boom)
    login(api)
    s = api.get("/api/updates").json()
    assert s["aplicable"] is False and s["error"] is None
    assert api.get("/api/updates?refresh=1").json()["aplicable"] is False
    r = api.put("/api/updates", json={"enabled": True})
    assert r.status_code == 409 and r.json()["aplicable"] is False
    assert api.put("/api/updates", json={"channel": "beta"}).status_code == 409
    assert s["actual"] == "0.4.2"  # la versión instalada sigue disponible
    assert api.calls == [] and not (settings.DATA_DIR / "updates.json").exists()


def test_endpoints_native_has_aplicable(api):
    login(api)
    assert api.get("/api/updates").json()["aplicable"] is True
    assert api.put("/api/updates", json={"channel": "beta"}).status_code == 200


# ---- canal implícito: una prerelease instalada sigue el canal beta salvo elección guardada ----
def _rc(monkeypatch, installed="2.5.0-rc.1"):
    monkeypatch.setattr(updates, "installed_version", lambda: installed)


def test_prerelease_instalada_sin_ajuste_usa_beta(env, monkeypatch):
    make, _, _ = env
    _rc(monkeypatch)
    assert not (settings.DATA_DIR / updates.SETTINGS_FILE).exists()
    s = make([rel("v2.5.0-rc.2", prerelease=True)]).state()
    assert s["canal"] == "beta" and s["ultima"] == "2.5.0-rc.2" and s["hay_actualizacion"] is True


def test_prerelease_instalada_con_stable_explicito_sigue_stable(env, monkeypatch):
    make, _, _ = env
    _rc(monkeypatch)
    c = make([rel("v2.5.0-rc.2", prerelease=True)])
    c.set_channel("stable")
    s = c.state()
    assert s["canal"] == "stable" and s["ultima"] is None and s["hay_actualizacion"] is False


def test_prerelease_instalada_con_beta_explicito_es_beta(env, monkeypatch):
    make, _, _ = env
    _rc(monkeypatch)
    c = make([rel("v2.5.0-rc.2", prerelease=True)])
    c.set_channel("beta")
    assert c.state()["canal"] == "beta"


def test_estable_instalada_sin_ajuste_usa_stable(env, monkeypatch):
    make, _, _ = env
    _rc(monkeypatch, "2.4.1")
    s = make([rel("v2.5.0-rc.1", prerelease=True), rel("v2.4.1")]).state()
    assert s["canal"] == "stable" and s["ultima"] == "2.4.1"


def test_version_desconocida_sin_ajuste_usa_stable(env, monkeypatch):
    make, _, _ = env
    _rc(monkeypatch, "desconocida")
    assert make([rel("v2.5.0")]).channel() == "stable"


def test_prerelease_instalada_se_ofrece_la_estable(env, monkeypatch):
    make, _, _ = env
    _rc(monkeypatch)
    s = make([rel("v2.5.0"), rel("v2.5.0-rc.2", prerelease=True)]).state()
    assert s["ultima"] == "2.5.0" and s["hay_actualizacion"] is True


def test_pick_installer_rc():
    n = "Checkpoint-Setup-2.5.0-rc.2.exe"
    b = "https://github.com/o/r/releases/download/v2.5.0-rc.2/"
    assets = [
        {"name": n, "browser_download_url": b + n},
        {"name": n + ".sha256", "browser_download_url": b + n + ".sha256"},
    ]
    assert updates.pick_installer(assets, "2.5.0-rc.2") == {"name": n, "url": b + n, "sha256_url": b + n + ".sha256"}
    assert updates.pick_installer(assets[:1], "2.5.0-rc.2") is None


# ---- asset del instalador según la plataforma del hub ----
def _assets(name, base="https://github.com/o/r/releases/download/v1.2.3/", sha=True):
    out = [{"name": name, "browser_download_url": base + name}]
    if sha:
        out.append({"name": name + ".sha256", "browser_download_url": base + name + ".sha256"})
    return out


def test_pick_installer_linux_elige_el_tarball_con_su_hash():
    name = "checkpoint-1.2.3-linux.tar.gz"
    got = updates.pick_installer(_assets(name), "1.2.3", platform="linux")
    assert got["name"] == name and got["url"].endswith(name) and got["sha256_url"].endswith(name + ".sha256")


def test_pick_installer_linux_sin_sha256_no_ofrece_nada():
    assert (
        updates.pick_installer(_assets("checkpoint-1.2.3-linux.tar.gz", sha=False), "1.2.3", platform="linux") is None
    )


def test_pick_installer_cada_plataforma_ignora_el_asset_de_la_otra():
    win, lin = "Checkpoint-Setup-1.2.3.exe", "checkpoint-1.2.3-linux.tar.gz"
    both = _assets(win) + _assets(lin)
    assert updates.pick_installer(both, "1.2.3", platform="windows")["name"] == win
    assert updates.pick_installer(both, "1.2.3", platform="linux")["name"] == lin
    assert updates.pick_installer(_assets(win), "1.2.3", platform="linux") is None
    assert updates.pick_installer(_assets(lin), "1.2.3", platform="windows") is None


def test_pick_installer_macos_no_tiene_instalador():
    assert updates.pick_installer(_assets("checkpoint-1.2.3-linux.tar.gz"), "1.2.3", platform="macos") is None


def test_pick_installer_usa_la_plataforma_del_hub_por_defecto(monkeypatch):
    monkeypatch.setattr(updates, "platform_name", lambda: "linux")
    assert updates.pick_installer(_assets("checkpoint-1.2.3-linux.tar.gz"), "1.2.3")["name"].endswith("-linux.tar.gz")
