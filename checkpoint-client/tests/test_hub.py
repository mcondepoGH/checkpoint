import json

import pytest
from conftest import KEY

from checkpoint_client import hub

PENDING = (200, {"status": "pending", "expires_in": 500}, {})
ACCEPTED = (200, {"status": "accepted", "key": KEY, "device": "pc-ab12"}, {})


# ---- nombre del equipo
def test_default_device_name_is_valid_and_bounded(monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: "mi-portatil")
    assert hub.default_device_name() == "mi-portatil"
    monkeypatch.setattr("socket.gethostname", lambda: "x" * 100)
    assert hub.default_device_name() == "x" * 64
    monkeypatch.setattr("socket.gethostname", lambda: "")
    assert hub.default_device_name() == hub.DEVICE_NAME


# ---- sistema operativo enviado al vincular
@pytest.mark.parametrize("plat,expected", [("win32", "windows"), ("linux", "linux"), ("darwin", "linux")])
def test_pairing_os_follows_platform(monkeypatch, plat, expected):
    monkeypatch.setattr("sys.platform", plat)
    assert hub.pairing_os() == expected


def test_create_pairing_sends_windows_os_on_windows(fakehub, monkeypatch):
    monkeypatch.setattr("sys.platform", "win32")
    hub.create_pairing(fakehub.url, "pc")
    assert json.loads(fakehub.requests[-1][3]) == {"name": "pc", "os": "windows", "agent": "client"}


# ---- HTTP
def test_request_json_does_not_follow_redirects(fakehub):
    fakehub.redirect_to = "http://127.0.0.1:9/robado"
    r = hub.create_pairing(fakehub.url, "pc")
    assert r.status == 307
    assert len(fakehub.requests) == 1


def test_request_json_network_error_has_no_url():
    with pytest.raises(hub.HubNetworkError) as e:
        hub.request_json("GET", "http://127.0.0.1:1/api/x")
    assert "127.0.0.1" not in str(e.value)


def test_poll_pairing_uses_long_timeout_and_others_the_default(monkeypatch):
    seen = []

    class Opener:
        def open(self, req, timeout=None):
            seen.append(timeout)
            raise OSError("x")

    monkeypatch.setattr(hub, "_OPENER", Opener())
    for call in (lambda: hub.poll_pairing("http://h", "id", "s"), lambda: hub.create_pairing("http://h", "pc")):
        with pytest.raises(hub.HubNetworkError):
            call()
    assert seen == [hub.POLL_TIMEOUT_S, hub.TIMEOUT_S] and hub.POLL_TIMEOUT_S == 30.0 and hub.TIMEOUT_S == 10.0


# ---- vinculación
def pair(fakehub, **kw):
    codes = []
    out = hub.pair(fakehub.url, "pc", on_code=codes.append, sleep=lambda s: None, poll_s=0, **kw)
    return out, codes


def test_pair_accepted_returns_device_and_key(fakehub):
    fakehub.script = [PENDING, ACCEPTED]
    (device, key), codes = pair(fakehub)
    assert (device, key) == ("pc-ab12", KEY)
    assert codes == ["123456"]
    method, path, headers, body = fakehub.requests[0]
    assert (method, path) == ("POST", "/api/pairing/requests")
    assert json.loads(body) == {"name": "pc", "os": hub.pairing_os(), "agent": "client"}  # el SO real del runner
    # El secreto viaja solo en la cabecera al consultar
    assert fakehub.requests[1][2]["X-Pairing-Secret"] == "SECRET-xyz"


@pytest.mark.parametrize(
    ("script", "code"),
    [
        ([(200, {"status": "rejected"}, {})], "rejected"),
        ([(404, {"detail": {"code": "x"}}, {})], "expired"),
        ([(200, {"status": "accepted", "key": "ck_mala", "device": "d"}, {})], "bad_response"),
        ([(200, {"status": "raro"}, {})], "bad_response"),
        ([(400, {"detail": {"code": "x"}}, {})], "hub_error"),
    ],
)
def test_pair_failures(fakehub, script, code):
    fakehub.script = script
    with pytest.raises(hub.PairingError) as e:
        pair(fakehub)
    assert e.value.code == code


def test_pair_expires_by_clock(fakehub):
    fakehub.create = (201, {"id": "r", "code": "111111", "secret": "S", "expires_in": 10}, {})
    fakehub.script = [(200, {"status": "pending"}, {})]
    t = [0.0]

    def sleep(s):
        t[0] += 6

    with pytest.raises(hub.PairingError) as e:
        hub.pair(fakehub.url, "pc", sleep=sleep, clock=lambda: t[0], poll_s=1)
    assert e.value.code == "expired"


@pytest.mark.parametrize(
    ("create", "code", "wait"),
    [
        ((429, {"detail": {"code": "x"}}, {"Retry-After": "7"}), "rate_limited", 7),
        ((503, {"detail": {"code": "x"}}, {"Retry-After": "3"}), "busy", 3),
        ((400, {"detail": {"code": "err.pairing.name_invalid"}}, {}), "name_invalid", 0),
        ((201, {"id": "r"}, {}), "bad_response", 0),
        ((500, None, {}), "hub_error", 0),
    ],
)
def test_pair_create_errors(fakehub, create, code, wait):
    fakehub.create = create
    with pytest.raises(hub.PairingError) as e:
        pair(fakehub)
    assert (e.value.code, e.value.wait_s) == (code, wait)


def test_pair_connection_error():
    with pytest.raises(hub.PairingError) as e:
        hub.pair("http://127.0.0.1:1", "pc", sleep=lambda s: None)
    assert e.value.code == "connection"


def test_pair_retries_network_hiccup_while_polling(fakehub, monkeypatch):
    fakehub.script = [ACCEPTED]
    real = hub.poll_pairing
    calls = []

    def flaky(*a):
        calls.append(1)
        if len(calls) == 1:
            raise hub.HubNetworkError("URLError")
        return real(*a)

    monkeypatch.setattr(hub, "poll_pairing", flaky)
    (device, _), _ = pair(fakehub)
    assert device == "pc-ab12" and len(calls) == 2


# ---- conexión
def test_check_connection_ok_with_compat(fakehub):
    res, data = hub.check_connection(fakehub.url, KEY, client_protocol=1)
    assert res == "ok" and data["device"] == "pc-ab12" and data["compat"] == "ok"
    assert fakehub.requests[0][2]["Authorization"] == f"Bearer {KEY}"


def test_check_connection_outdated_client(fakehub):
    fakehub.ping = (200, {"ok": True, "device": "d", "protocol": 3, "min_plugin_protocol": 2}, {})
    res, data = hub.check_connection(fakehub.url, KEY, client_protocol=1)
    assert res == "ok" and data["compat"] == "plugin_outdated" and data["min_plugin_protocol"] == 2


def test_check_connection_old_hub_without_protocol(fakehub):
    fakehub.ping = (200, {"ok": True, "device": "d"}, {})
    assert hub.check_connection(fakehub.url, KEY, client_protocol=1)[1]["compat"] == "hub_old"


@pytest.mark.parametrize(
    ("ping", "res"),
    [
        ((401, {}, {}), "unauthorized"),
        ((429, {}, {"Retry-After": "5"}), "rate_limited"),
        ((500, None, {}), "hub_error"),
    ],
)
def test_check_connection_errors(fakehub, ping, res):
    fakehub.ping = ping
    assert hub.check_connection(fakehub.url, KEY, client_protocol=1)[0] == res


def test_check_connection_unreachable_and_not_linked():
    assert hub.check_connection("http://127.0.0.1:1", KEY, client_protocol=1)[0] == "connection"
    assert hub.check_connection("", None, client_protocol=1)[0] == "not_linked"


# ---- canje de token
def test_redeem_token_sends_header_and_body_and_returns_device_name_and_key(fakehub):
    assert hub.redeem_token(fakehub.url, "tok-123") == ("pc-tok", "PC tok", KEY)
    method, path, headers, body = fakehub.requests[0]
    assert (method, path) == ("POST", "/api/pairing/redeem")
    assert headers["X-Pairing-Token"] == "tok-123"
    assert json.loads(body) == {"os": hub.pairing_os(), "agent": "client"}


def test_redeem_token_old_hub_without_name_uses_the_id(fakehub):
    fakehub.redeem = (200, {"device": "pc-tok", "key": KEY}, {})
    assert hub.redeem_token(fakehub.url, "tok") == ("pc-tok", "pc-tok", KEY)


@pytest.mark.parametrize(
    ("redeem", "code", "wait"),
    [
        ((404, {"detail": {"code": "err.pairing.request_unknown"}}, {}), "token_invalid", 0),
        ((429, {"detail": {"code": "x"}}, {"Retry-After": "9"}), "rate_limited", 9),
        ((409, {"detail": {"code": "err.pairing.device_not_http"}}, {}), "hub_error", 0),
        ((422, {"detail": {"code": "x"}}, {}), "hub_error", 0),
        ((500, None, {}), "hub_error", 0),
        ((200, {"device": "pc"}, {}), "bad_response", 0),
        ((200, {"device": "pc", "key": "no-es-clave"}, {}), "bad_response", 0),
    ],
)
def test_redeem_token_errors(fakehub, redeem, code, wait):
    fakehub.redeem = redeem
    with pytest.raises(hub.PairingError) as e:
        hub.redeem_token(fakehub.url, "tok")
    assert (e.value.code, e.value.wait_s) == (code, wait)


def test_redeem_token_connection_error():
    with pytest.raises(hub.PairingError) as e:
        hub.redeem_token("http://127.0.0.1:1", "tok")
    assert e.value.code == "connection"
