"""Comprobación de versión nueva: Release de GitHub, wheel del cliente, caché y tolerancia a fallos (sin red real)."""

import json
import os
import stat
import sys
from pathlib import Path

import pytest
from conftest import release

from checkpoint_client import update

CUR = "1.0.0"
WHEEL = "checkpoint_client-1.2.0-py3-none-any.whl"


# ---------------------------------------------------------------- nombre del wheel y elección
@pytest.mark.parametrize(
    ("name", "version"),
    [
        ("checkpoint_client-1.2.0-py3-none-any.whl", "1.2.0"),
        ("checkpoint_client-10.20.30-py3-none-any.whl", "10.20.30"),
        ("checkpoint_client-1.2.0-py3-none-linux_x86_64.whl", "1.2.0"),
        ("checkpoint_client-1.2-py3-none-any.whl", None),  # no es X.Y.Z
        ("checkpoint_client-1.2.0rc1-py3-none-any.whl", None),  # pre-release PEP 440: canal estable, se ignora
        ("checkpoint_client-01.2.0-py3-none-any.whl", None),
        ("otro_paquete-1.2.0-py3-none-any.whl", None),
        ("checkpoint_client-1.2.0.tar.gz", None),
        ("checkpoint_client-1.2.0.whl", None),
        ("../checkpoint_client-1.2.0-py3-none-any.whl", None),
        (None, None),
        (5, None),
    ],
)
def test_parse_wheel_version(name, version):
    assert update.parse_wheel_version(name) == version


def test_pick_wheel_uses_the_asset_of_the_release():
    assert update.pick_wheel(release()) == (
        "1.2.0",
        "https://github.com/mcondepoGH/checkpoint/releases/download/v1.4.0/" + WHEEL,
    )


def test_pick_wheel_none_when_the_release_has_no_wheel():
    assert update.pick_wheel(release(wheels=())) is None


def test_pick_wheel_takes_the_highest_when_there_are_several():
    rel = release(wheels=("checkpoint_client-1.2.0-py3-none-any.whl", "checkpoint_client-1.10.0-py3-none-any.whl"))
    assert update.pick_wheel(rel)[0] == "1.10.0"


@pytest.mark.parametrize("bad", [None, [], "x", {}, {"assets": None}, {"assets": "x"}, {"assets": [None, 3, {}]}])
def test_pick_wheel_tolerates_garbage(bad):
    assert update.pick_wheel(bad) is None


def test_pick_wheel_ignores_a_download_url_that_is_not_https():
    rel = {"assets": [{"name": WHEEL, "browser_download_url": "http://evil.example/" + WHEEL}]}
    assert update.pick_wheel(rel) is None
    assert update.pick_wheel({"assets": [{"name": WHEEL, "browser_download_url": "file:///etc/passwd"}]}) is None
    assert update.pick_wheel({"assets": [{"name": WHEEL}]}) is None


def test_pick_wheel_ignores_a_prerelease_or_draft_release():
    assert update.pick_wheel(release(prerelease=True)) is None
    assert update.pick_wheel({**release(), "draft": True}) is None


# ---------------------------------------------------------------- check con un fetch inyectado
class Fetch:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result if result is not None else release(), error, []

    def __call__(self, url, timeout):
        self.calls.append((url, timeout))
        if self.error:
            raise update.UpdateError(self.error)
        return self.result


def now():
    return 1_000_000.0


def test_new_version_available_gives_the_wheel_url(settings_dir):
    r = update.check(settings_dir, CUR, fetch=Fetch(), clock=now)
    assert r["state"] == "available" and r["latest"] == "1.2.0" and r["current"] == CUR
    assert r["wheel_url"].endswith("/" + WHEEL) and r["reason"] is None


def test_same_version_is_up_to_date(settings_dir):
    r = update.check(settings_dir, "1.2.0", fetch=Fetch(), clock=now)
    assert r["state"] == "up_to_date" and r["latest"] == "1.2.0"


def test_installed_newer_than_release_is_up_to_date(settings_dir):
    assert update.check(settings_dir, "1.3.0", fetch=Fetch(), clock=now)["state"] == "up_to_date"


def test_release_without_wheel_means_no_new_version(settings_dir):
    r = update.check(settings_dir, CUR, fetch=Fetch(release(wheels=())), clock=now)
    assert r["state"] == "up_to_date" and r["latest"] is None and r["wheel_url"] is None


def test_prerelease_release_is_ignored_on_the_stable_channel(settings_dir):
    assert update.check(settings_dir, CUR, fetch=Fetch(release(prerelease=True)), clock=now)["state"] == "up_to_date"


def test_unreadable_installed_version_never_offers_anything(settings_dir):
    assert update.check(settings_dir, "basura", fetch=Fetch(), clock=now)["state"] == "up_to_date"


@pytest.mark.parametrize("code", ["rate_limited", "network", "timeout", "invalid", "http"])
def test_fetch_failures_are_reported_and_not_cached(settings_dir, code):
    r = update.check(settings_dir, CUR, fetch=Fetch(error=code), clock=now)
    assert r["state"] == "error" and r["reason"] == code and r["latest"] is None
    assert not os.path.exists(os.path.join(settings_dir, update.CACHE_FILE))


# ---------------------------------------------------------------- caché
def test_second_check_inside_the_ttl_does_not_ask_again(settings_dir):
    f = Fetch()
    update.check(settings_dir, CUR, fetch=f, clock=now)
    r = update.check(settings_dir, CUR, fetch=f, clock=lambda: now() + update.CACHE_TTL - 1)
    assert len(f.calls) == 1 and r["state"] == "available" and r["latest"] == "1.2.0"


def test_cache_expires_after_the_ttl(settings_dir):
    f = Fetch()
    update.check(settings_dir, CUR, fetch=f, clock=now)
    update.check(settings_dir, CUR, fetch=f, clock=lambda: now() + update.CACHE_TTL + 1)
    assert len(f.calls) == 2


def test_cache_ttl_is_at_most_six_hours():
    assert 0 < update.CACHE_TTL <= 6 * 3600


def test_cache_keeps_a_no_wheel_answer_too(settings_dir):
    f = Fetch(release(wheels=()))
    update.check(settings_dir, CUR, fetch=f, clock=now)
    update.check(settings_dir, CUR, fetch=f, clock=now)
    assert len(f.calls) == 1


def test_cache_is_judged_against_the_installed_version_each_time(settings_dir):
    f = Fetch()
    assert update.check(settings_dir, CUR, fetch=f, clock=now)["state"] == "available"
    assert update.check(settings_dir, "1.2.0", fetch=f, clock=now)["state"] == "up_to_date"  # ya actualizado
    assert len(f.calls) == 1


def test_cache_from_another_source_is_not_used(settings_dir):
    f = Fetch()
    update.check(settings_dir, CUR, fetch=f, clock=now, url="https://a.example/releases/latest")
    update.check(settings_dir, CUR, fetch=f, clock=now, url="https://b.example/releases/latest")
    assert len(f.calls) == 2


@pytest.mark.parametrize(
    "content",
    [
        "no es json",
        "[]",
        '{"source": 1}',
        json.dumps({"checked_at": "ayer"}),
        json.dumps({"checked_at": 1e9, "latest": 5}),
    ],
)
def test_garbage_cache_is_ignored(settings_dir, content):
    Path(settings_dir).mkdir(parents=True)
    (Path(settings_dir) / update.CACHE_FILE).write_text(content, encoding="utf-8")
    f = Fetch()
    assert update.check(settings_dir, CUR, fetch=f, clock=now)["state"] == "available"
    assert len(f.calls) == 1


def test_cache_from_the_future_is_ignored(settings_dir):
    f = Fetch()
    update.check(settings_dir, CUR, fetch=f, clock=lambda: now() + 10_000)
    update.check(settings_dir, CUR, fetch=f, clock=now)  # el reloj retrocedió: no se fía de la caché
    assert len(f.calls) == 2


def test_cache_file_is_private_and_holds_no_secret(settings_dir):
    update.check(settings_dir, CUR, fetch=Fetch(), clock=now)
    p = Path(settings_dir) / update.CACHE_FILE
    if sys.platform != "win32":  # los modos POSIX no existen en Windows
        assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert "ckd_" not in p.read_text(encoding="utf-8")


def test_unwritable_config_dir_does_not_break_the_check(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    r = update.check(str(blocker / "cfg"), CUR, fetch=Fetch(), clock=now)
    assert r["state"] == "available"


# ---------------------------------------------------------------- fetch real contra la API falsa
def test_fetch_asks_the_public_api_without_credentials(fakegithub):
    body = update.fetch_latest(fakegithub.url, 2)
    assert body["tag_name"] == "v1.4.0"
    req = fakegithub.requests[0]
    assert req["path"].endswith("/releases/latest")
    assert "authorization" not in req["headers"] and "cookie" not in req["headers"]
    assert req["headers"]["user-agent"].startswith("checkpoint-client/")
    assert "json" in req["headers"]["accept"]


@pytest.mark.parametrize(
    ("status", "headers", "reason"),
    [
        (403, {"X-RateLimit-Remaining": "0"}, "rate_limited"),
        (403, {}, "rate_limited"),
        (429, {"Retry-After": "60"}, "rate_limited"),
        (404, {}, "http"),
        (500, {}, "http"),
        (302, {"Location": "http://evil.example/x"}, "http"),
    ],
)
def test_fetch_http_errors(fakegithub, status, headers, reason):
    fakegithub.response = (status, {"message": "x"}, headers)
    with pytest.raises(update.UpdateError) as e:
        update.fetch_latest(fakegithub.url, 2)
    assert e.value.reason == reason


@pytest.mark.parametrize("body", [b"<html>", b"", b"[]", b'"x"', b"\xff\xfe"])
def test_fetch_invalid_json_or_shape(fakegithub, body):
    fakegithub.response = (200, body, {})
    with pytest.raises(update.UpdateError) as e:
        update.fetch_latest(fakegithub.url, 2)
    assert e.value.reason == "invalid"


def test_fetch_oversized_body_is_invalid(fakegithub):
    fakegithub.response = (200, b'{"x": "' + b"a" * (update.MAX_BODY + 10) + b'"}', {})
    with pytest.raises(update.UpdateError) as e:
        update.fetch_latest(fakegithub.url, 2)
    assert e.value.reason == "invalid"


def test_fetch_timeout(fakegithub):
    fakegithub.delay = 1.0
    with pytest.raises(update.UpdateError) as e:
        update.fetch_latest(fakegithub.url, 0.2)
    assert e.value.reason == "timeout"


def test_fetch_connection_refused():
    with pytest.raises(update.UpdateError) as e:
        update.fetch_latest("http://127.0.0.1:1/releases/latest", 1)
    # Windows reintenta la conexión a un puerto cerrado (~2 s): con 1 s de plazo vence antes de recibir el rechazo
    assert e.value.reason in (("network", "timeout") if sys.platform == "win32" else ("network",))


def test_check_end_to_end_against_the_fake_api(fakegithub, settings_dir):
    r = update.check(settings_dir, CUR)
    assert r["state"] == "available" and len(fakegithub.requests) == 1
    update.check(settings_dir, CUR)
    assert len(fakegithub.requests) == 1  # caché


def test_default_url_is_the_public_repo_without_override(monkeypatch):
    monkeypatch.delenv("CHECKPOINT_CLIENT_RELEASES_URL", raising=False)
    assert update.releases_url() == "https://api.github.com/repos/mcondepoGH/checkpoint/releases/latest"


def test_module_has_no_shell_tokens_nor_access_to_the_device_key():
    import ast

    src = Path(update.__file__).read_text(encoding="utf-8")
    for bad in ("subprocess", "os.system", "GITHUB_TOKEN", "Authorization"):
        assert bad not in src
    imported = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom) for a in n.names}
    assert not imported & {"hub", "hubclient", "keystore"}  # el módulo no puede ni leer la clave


# ================================================================ update (descarga verificada)
import hashlib  # noqa: E402
import io  # noqa: E402
import urllib.error  # noqa: E402

BASE = "https://github.com/mcondepoGH/checkpoint/releases/download/v1.4.0/"
WHEEL_URL = BASE + WHEEL
SHA_URL = WHEEL_URL + ".sha256"
BODY = b"contenido del wheel"
DIGEST = hashlib.sha256(BODY).hexdigest()


class FakeOpener:
    """Sustituye al opener https: `files` = {url: bytes | Exception}. Guarda las URL pedidas."""

    def __init__(self, files):
        self.files = files
        self.urls = []

    def open(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        self.urls.append(url)
        item = self.files[url]
        if isinstance(item, Exception):
            raise item
        return io.BytesIO(item)


def good_files(**over):
    files = {WHEEL_URL: BODY, SHA_URL: f"{DIGEST}  {WHEEL}\n".encode()}
    files.update(over)
    return files


# ---------------------------------------------------------------- assets (wheel + sha256)
def test_pick_assets_returns_the_sha256_url_of_the_same_wheel():
    assert update.pick_assets(release(sha256=True)) == ("1.2.0", WHEEL_URL, SHA_URL)


def test_pick_assets_without_sha256_has_none():
    assert update.pick_assets(release()) == ("1.2.0", WHEEL_URL, None)


def test_pick_assets_ignores_the_sha256_of_another_file_and_non_https():
    rel = release()
    rel["assets"].append({"name": "otro.whl.sha256", "browser_download_url": BASE + "otro.whl.sha256"})
    rel["assets"].append({"name": WHEEL + ".sha256", "browser_download_url": "http://x/" + WHEEL + ".sha256"})
    assert update.pick_assets(rel) == ("1.2.0", WHEEL_URL, None)


def test_pick_assets_none_for_prerelease_or_no_wheel():
    assert update.pick_assets(release(prerelease=True, sha256=True)) is None
    assert update.pick_assets(release(wheels=(), sha256=True)) is None


# ---------------------------------------------------------------- parse_sha256
@pytest.mark.parametrize(
    "text",
    [f"{DIGEST}  {WHEEL}\n", f"{DIGEST} *{WHEEL}\n", f"{DIGEST}\n", f"\n{DIGEST.upper()}  {WHEEL}"],
)
def test_parse_sha256_accepts_sha256sum_formats(text):
    assert update.parse_sha256(text, WHEEL) == DIGEST


@pytest.mark.parametrize("text", ["", "nada", "abc  " + WHEEL, f"{DIGEST}  otro.whl\n", f"{DIGEST[:-1]}  {WHEEL}"])
def test_parse_sha256_rejects_bad_or_foreign_lines(text):
    assert update.parse_sha256(text, WHEEL) is None


# ---------------------------------------------------------------- find_latest (consulta fresca)
def test_find_latest_available_with_sha_url(settings_dir):
    r = update.find_latest(CUR, fetch=lambda u, t: release(sha256=True), url="https://x/api")
    assert r["state"] == "available" and r["latest"] == "1.2.0"
    assert r["wheel_url"] == WHEEL_URL and r["sha_url"] == SHA_URL and r["reason"] is None


def test_find_latest_same_or_older_version_is_up_to_date():
    for cur in ("1.2.0", "1.3.0"):
        r = update.find_latest(cur, fetch=lambda u, t: release(sha256=True), url="https://x/api")
        assert r["state"] == "up_to_date" and r["latest"] == "1.2.0"


def test_find_latest_ignores_prerelease_and_missing_wheel():
    assert (
        update.find_latest(CUR, fetch=lambda u, t: release(prerelease=True), url="https://x")["state"] == "up_to_date"
    )
    assert update.find_latest(CUR, fetch=lambda u, t: release(wheels=()), url="https://x")["latest"] is None


def test_find_latest_never_uses_or_writes_the_cache(home):
    calls = []

    def fetch(u, t):
        calls.append(u)
        return release(sha256=True)

    update.find_latest(CUR, fetch=fetch, url="https://x/api")
    update.find_latest(CUR, fetch=fetch, url="https://x/api")
    assert len(calls) == 2
    assert not (home / ".config" / "checkpoint-client" / update.CACHE_FILE).exists()


def test_find_latest_network_error():
    def fetch(u, t):
        raise update.UpdateError("network")

    r = update.find_latest(CUR, fetch=fetch, url="https://x")
    assert r["state"] == "error" and r["reason"] == "network"


# ---------------------------------------------------------------- download_verified
def test_download_verified_returns_the_local_wheel(tmp_path):
    op = FakeOpener(good_files())
    path = update.download_verified(WHEEL_URL, SHA_URL, str(tmp_path), opener=op)
    assert path == str(tmp_path / WHEEL) and Path(path).read_bytes() == BODY
    assert op.urls == [SHA_URL, WHEEL_URL]


def test_download_verified_wrong_hash_deletes_the_file(tmp_path):
    op = FakeOpener(good_files(**{SHA_URL: f"{'0' * 64}  {WHEEL}\n".encode()}))
    with pytest.raises(update.UpdateError) as e:
        update.download_verified(WHEEL_URL, SHA_URL, str(tmp_path), opener=op)
    assert e.value.reason == "sha_mismatch" and not (tmp_path / WHEEL).exists()


def test_download_verified_missing_sha_url_downloads_nothing(tmp_path):
    op = FakeOpener(good_files())
    with pytest.raises(update.UpdateError) as e:
        update.download_verified(WHEEL_URL, None, str(tmp_path), opener=op)
    assert e.value.reason == "no_sha256" and op.urls == [] and list(tmp_path.iterdir()) == []


def test_download_verified_unparsable_sha_file_is_missing_sha(tmp_path):
    op = FakeOpener(good_files(**{SHA_URL: b"basura"}))
    with pytest.raises(update.UpdateError) as e:
        update.download_verified(WHEEL_URL, SHA_URL, str(tmp_path), opener=op)
    assert e.value.reason == "no_sha256" and not (tmp_path / WHEEL).exists()


@pytest.mark.parametrize(
    ("wheel_url", "sha_url"),
    [("http://x/" + WHEEL, SHA_URL), (WHEEL_URL, "http://x/" + WHEEL + ".sha256"), ("ftp://x/" + WHEEL, SHA_URL)],
)
def test_download_verified_refuses_non_https(tmp_path, wheel_url, sha_url):
    op = FakeOpener(good_files())
    with pytest.raises(update.UpdateError) as e:
        update.download_verified(wheel_url, sha_url, str(tmp_path), opener=op)
    assert e.value.reason == "not_https" and op.urls == []


def test_download_verified_bad_wheel_name_is_invalid(tmp_path):
    with pytest.raises(update.UpdateError) as e:
        update.download_verified(BASE + "evil.whl", SHA_URL, str(tmp_path), opener=FakeOpener({}))
    assert e.value.reason == "invalid"


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (urllib.error.URLError("sin red"), "network"),
        (urllib.error.HTTPError(WHEEL_URL, 404, "x", {}, None), "http"),
        (TimeoutError(), "timeout"),
        (OSError("roto"), "network"),
    ],
)
def test_download_verified_network_errors(tmp_path, error, reason):
    op = FakeOpener(good_files(**{WHEEL_URL: error}))
    with pytest.raises(update.UpdateError) as e:
        update.download_verified(WHEEL_URL, SHA_URL, str(tmp_path), opener=op)
    assert e.value.reason == reason and not (tmp_path / WHEEL).exists()


def test_download_verified_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "MAX_WHEEL", 5)
    with pytest.raises(update.UpdateError) as e:
        update.download_verified(WHEEL_URL, SHA_URL, str(tmp_path), opener=FakeOpener(good_files()))
    assert e.value.reason == "too_large" and not (tmp_path / WHEEL).exists()


def test_https_only_opener_refuses_redirect_to_http():
    h = update._HttpsRedirects()
    assert h.redirect_request(None, None, 302, "x", {}, "http://evil/x") is None
