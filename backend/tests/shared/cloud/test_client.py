"""Envoltorio de `minio`: dirección, errores propios, probar, subir, listar, descargar y borrar."""

import io
import logging
import secrets
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import urllib3

from app.shared.cloud import client
from cloud_fakes import ACCESS, SECRET, ErrorPool, MotoPool, all_versions, make_bucket, start_moto


@pytest.fixture(scope="module")
def endpoint():
    server, url = start_moto()
    yield url
    server.stop()


@pytest.fixture
def pool(monkeypatch):
    p = MotoPool()
    monkeypatch.setattr(client, "new_pool", lambda: p)
    return p


def cli(endpoint, bucket, region="auto"):
    return client.CloudClient(client.Connection(endpoint, region, bucket, ACCESS, SECRET))


def code_of(fn):
    with pytest.raises(client.CloudError) as e:
        fn()
    assert ACCESS not in str(e.value) + repr(e.value.params) and SECRET not in str(e.value) + repr(e.value.params)
    return e.value.code


@pytest.mark.parametrize(
    "raw,out",
    [
        ("https://s3.example.com", "https://s3.example.com"),
        (" HTTPS://S3.Example.com/ ", "https://s3.example.com"),
        ("https://s3.example.com:443", "https://s3.example.com"),
        ("https://s3.example.com:9000", "https://s3.example.com:9000"),
    ],
)
def test_direccion_valida(raw, out):
    assert client.normalize_endpoint(raw) == out


@pytest.mark.parametrize("raw", ["http://s3.example.com", "s3.example.com", "", "ftp://x"])
def test_solo_https(raw):
    assert code_of(lambda: client.normalize_endpoint(raw)) == "err.cloud.https_only"


@pytest.mark.parametrize(
    "raw",
    [
        "https://u:p@s3.example.com",
        "https://s3.example.com/cubo",
        "https://s3.example.com?x=1",
        "https://s3.example.com#f",
        "https://s3.example.com:abc",
        "https://",
        "https://a b",
    ],
)
def test_direccion_no_valida(raw):
    assert code_of(lambda: client.normalize_endpoint(raw)) == "err.cloud.invalid_address"


def test_transporte_del_producto_verifica_tls_con_tiempos_cortos_y_sin_redirecciones():
    kw = client.new_pool().connection_pool_kw
    assert kw["cert_reqs"] == "CERT_REQUIRED" and kw["ca_certs"]
    assert kw["timeout"].connect_timeout <= 10 and kw["timeout"].read_timeout <= 60
    assert kw["retries"].total <= 2 and kw["retries"].redirect == 0
    assert kw["retries"].respect_retry_after_header is False


def test_probar_escribe_lee_y_borra_sin_dejar_restos(endpoint, pool):
    bucket = make_bucket(endpoint, versioned=True)
    cli(endpoint, bucket).probe("hub1")
    assert all_versions(endpoint, bucket) == []
    assert any(m == "PUT" and "/hub1/probe-" in u for m, u in pool.calls)


def test_probar_limpia_si_falla_a_medias(endpoint, monkeypatch):
    bucket = make_bucket(endpoint, versioned=True)
    p = ErrorPool(403, "AccessDenied", match=lambda m, u: m == "GET" and "/probe-" in u)
    monkeypatch.setattr(client, "new_pool", lambda: p)
    assert code_of(lambda: cli(endpoint, bucket).probe("hub1")) == "err.cloud.forbidden"
    assert all_versions(endpoint, bucket) == []


def test_subir_listar_descargar(endpoint, pool, tmp_path):
    c = cli(endpoint, make_bucket(endpoint), region="")
    src = tmp_path / "s.zip"
    src.write_bytes(b"datos")
    c.upload("hub/a/s.zip", src)
    c.upload("otro/s.zip", src)
    assert [(o.key, o.size) for o in c.list("hub/")] == [("hub/a/s.zip", 5)]
    c.download("hub/a/s.zip", tmp_path / "d.zip")
    assert (tmp_path / "d.zip").read_bytes() == b"datos"


def test_borrar_elimina_versiones_ocultas_solo_de_esa_clave(endpoint, pool, tmp_path):
    bucket = make_bucket(endpoint, versioned=True)
    c = cli(endpoint, bucket)
    src = tmp_path / "s"
    src.write_bytes(b"1")
    for key in ("a", "a", "ab"):
        c.upload(key, src)
    client_admin_remove = c._minio.remove_object
    client_admin_remove(bucket, "a")  # marca de borrado: también es una versión oculta
    c.delete("a")
    assert all_versions(endpoint, bucket) == ["ab"]


@pytest.mark.parametrize("status,s3code", [(501, "NotImplemented"), (405, "MethodNotAllowed")])
def test_borrar_sin_listado_de_versiones_hace_el_borrado_simple(endpoint, monkeypatch, tmp_path, status, s3code):
    bucket = make_bucket(endpoint)
    p = ErrorPool(status, s3code, match=lambda m, u: "versions=" in u)
    monkeypatch.setattr(client, "new_pool", lambda: p)
    c = cli(endpoint, bucket)
    src = tmp_path / "s"
    src.write_bytes(b"1")
    c.upload("a", src)
    c.delete("a")
    assert c.list("") == []


@pytest.mark.parametrize(
    "status,s3code,code",
    [
        (403, "InvalidAccessKeyId", "err.cloud.bad_keys"),
        (403, "SignatureDoesNotMatch", "err.cloud.bad_keys"),
        (401, "Unauthorized", "err.cloud.bad_keys"),
        (404, "NoSuchBucket", "err.cloud.no_bucket"),
        (403, "AccessDenied", "err.cloud.forbidden"),
        (507, "XMinioStorageFull", "err.cloud.no_space"),
        (403, "QuotaExceeded", "err.cloud.no_space"),
        (400, "Cosa", "err.cloud.failed"),
    ],
)
def test_errores_traducidos(monkeypatch, caplog, status, s3code, code):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(client, "new_pool", lambda: ErrorPool(status, s3code))
    with pytest.raises(client.CloudError) as e:
        cli("https://s3.example.com", "cubo").probe("h")
    assert e.value.code == code and e.value.__suppress_context__
    assert e.value.params == ({"reason": s3code} if code == "err.cloud.failed" else {})
    assert SECRET not in caplog.text


def test_contenedor_inexistente(endpoint, pool):
    assert code_of(lambda: cli(endpoint, "no-existe-este").probe("h")) == "err.cloud.no_bucket"


@pytest.mark.parametrize("bucket", ["", "A_b!", "x"])
def test_nombre_de_contenedor_no_valido(pool, bucket):
    assert code_of(lambda: cli("https://s3.example.com", bucket).probe("h")) == "err.cloud.no_bucket"


def test_servicio_inalcanzable(monkeypatch):
    monkeypatch.setattr(client, "new_pool", lambda: MotoPool(retries=False, timeout=2))
    assert code_of(lambda: cli("https://127.0.0.1:1", "cubo").probe("h")) == "err.cloud.unreachable"


class DripBody(io.BytesIO):
    """Cuerpo que llega byte a byte."""

    def read(self, *_args):
        time.sleep(0.1)
        return super().read(1)

    read1 = read


class DripPool(MotoPool):
    def urlopen(self, method, url, redirect=True, **kw):
        if method == "GET" and "/probe-" in url:
            self.calls.append((method, url))
            return urllib3.HTTPResponse(body=DripBody(b"x" * 32), status=200, preload_content=False)
        return super().urlopen(method, url, redirect=redirect, **kw)


def test_probar_tiene_plazo_total_si_el_servidor_gotea(endpoint, monkeypatch):
    bucket = make_bucket(endpoint, versioned=True)
    monkeypatch.setattr(client, "PROBE_DEADLINE", 0.5)
    monkeypatch.setattr(client, "new_pool", DripPool)
    start = time.monotonic()
    assert code_of(lambda: cli(endpoint, bucket).probe("h")) == "err.cloud.unreachable"
    assert time.monotonic() - start < 2.5
    assert all_versions(endpoint, bucket) == []


class BrokenPool(MotoPool):
    """Lanza `error` en las peticiones de `method` sobre el objeto de prueba; con `deliver`, después de enviarlas."""

    def __init__(self, method, error, deliver=False, **kw):
        super().__init__(**kw)
        self.broken, self.error, self.deliver = method, error, deliver

    def urlopen(self, method, url, redirect=True, **kw):
        if method != self.broken or "/probe-" not in url:
            return super().urlopen(method, url, redirect=redirect, **kw)
        if self.deliver:
            super().urlopen(method, url, redirect=redirect, **kw)
        else:
            self.calls.append((method, url))
        raise urllib3.exceptions.MaxRetryError(None, url, self.error)


@pytest.mark.parametrize("method", ["PUT", "GET"])
def test_probar_limpia_si_vence_la_respuesta(endpoint, monkeypatch, method):
    bucket = make_bucket(endpoint, versioned=True)
    error = urllib3.exceptions.ReadTimeoutError(None, "u", "lento")
    pool = BrokenPool(method, error, deliver=True)
    monkeypatch.setattr(client, "new_pool", lambda: pool)
    assert code_of(lambda: cli(endpoint, bucket).probe("h")) == "err.cloud.unreachable"
    assert all_versions(endpoint, bucket) == []


@pytest.mark.parametrize(
    "error",
    [
        urllib3.exceptions.NewConnectionError(None, "rechazada"),
        urllib3.exceptions.NameResolutionError("h", None, OSError()),
        urllib3.exceptions.ConnectTimeoutError(None, "lento"),
        urllib3.exceptions.SSLError("certificado"),
    ],
)
def test_probar_no_intenta_borrar_si_no_llego_a_conectar(monkeypatch, error):
    pool = BrokenPool("PUT", error)
    monkeypatch.setattr(client, "new_pool", lambda: pool)
    assert code_of(lambda: cli("https://s3.example.com", "cubo").probe("h")) == "err.cloud.unreachable"
    assert [m for m, _ in pool.calls] == ["PUT"]


@pytest.mark.parametrize(
    "match,deletes",
    [(lambda m, u: m == "DELETE", 1), (lambda m, u: "versions=" in u, 0)],
    ids=["falla-el-borrado", "sin-permiso-para-listar-versiones"],
)
def test_borrar_con_fallo_a_medias_propaga_el_error(endpoint, monkeypatch, tmp_path, match, deletes):
    bucket = make_bucket(endpoint, versioned=True)
    src = tmp_path / "s"
    src.write_bytes(b"1")
    monkeypatch.setattr(client, "new_pool", MotoPool)
    cli(endpoint, bucket).upload("a", src)
    pool = ErrorPool(403, "AccessDenied", match=match)
    monkeypatch.setattr(client, "new_pool", lambda: pool)
    assert code_of(lambda: cli(endpoint, bucket).delete("a")) == "err.cloud.forbidden"
    assert sum(m == "DELETE" for m, _ in pool.calls) == deletes
    assert all_versions(endpoint, bucket) == ["a"]


@contextmanager
def http_server(status, headers, body=b"", length=None):
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("content-length", str(len(body) if length is None else length))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"127.0.0.1:{server.server_address[1]}", hits
    finally:
        server.shutdown()
        server.server_close()


def test_una_redireccion_a_otro_host_no_genera_otra_peticion(monkeypatch):
    pool = MotoPool(**client.new_pool().connection_pool_kw)  # los reintentos y redirecciones del producto
    monkeypatch.setattr(client, "new_pool", lambda: pool)
    with http_server(200, {}) as (other, other_hits):
        with http_server(307, {"location": f"http://{other}/robado"}) as (first, first_hits):
            code_of(lambda: cli(f"https://{first}", "cubo", region="us-east-1").list(""))
    assert len(first_hits) == 1 and other_hits == []


# ---- subir con huella, consultar, copiar y limpiar versiones ocultas ----
def test_subir_devuelve_la_version_y_consultar_la_huella(endpoint, pool, tmp_path):
    bucket = make_bucket(endpoint, versioned=True)
    c = cli(endpoint, bucket)
    f = tmp_path / "a.zip"
    f.write_bytes(b"uno")
    version = c.upload("h/partida ñ.zip", f, "abc123")
    got = c.stat("h/partida ñ.zip")
    assert version and (got.size, got.digest) == (3, "abc123") and got.etag and got.modified is not None
    assert c.stat("h/otra.zip") is None
    assert [(o.key, o.size, o.modified) for o in c.list("h/")] == [("h/partida ñ.zip", 3, got.modified)]


def test_copiar_conserva_contenido_y_huella(endpoint, pool, tmp_path):
    c = cli(endpoint, make_bucket(endpoint))
    f = tmp_path / "a"
    f.write_bytes(b"datos")
    c.upload("h/ñ a.zip", f, "abc")
    c.copy("h/ñ a.zip", "h/copia.zip")
    c.download("h/copia.zip", tmp_path / "b")
    assert (tmp_path / "b").read_bytes() == b"datos" and c.stat("h/copia.zip").digest == "abc"


def test_limpiar_anteriores_solo_toca_esa_clave_y_conserva_la_nueva(endpoint, pool, tmp_path):
    bucket = make_bucket(endpoint, versioned=True)
    c = cli(endpoint, bucket)
    f = tmp_path / "a"
    for text in (b"1", b"22", b"333"):
        f.write_bytes(text)
        last = c.upload("h/g.zip", f)
        c.upload("h/g.zip.otra", f)
    c.drop_previous("h/g.zip", last)
    assert sorted(all_versions(endpoint, bucket)) == ["h/g.zip"] + ["h/g.zip.otra"] * 3
    assert c.stat("h/g.zip").size == 3


def test_limpiar_no_borra_nada_si_la_indicada_no_es_la_vigente(endpoint, pool, tmp_path):
    bucket = make_bucket(endpoint, versioned=True)
    c = cli(endpoint, bucket)
    f = tmp_path / "a"
    f.write_bytes(b"1")
    old = c.upload("h/g.zip", f)
    c.upload("h/g.zip", f)
    for keep in (old, "inventada", None):
        c.drop_previous("h/g.zip", keep)
    assert len(all_versions(endpoint, bucket)) == 2


def test_limpiar_sin_versionado_no_borra(endpoint, monkeypatch, tmp_path):
    bucket = make_bucket(endpoint)
    monkeypatch.setattr(client, "new_pool", lambda: ErrorPool(501, "NotImplemented", lambda m, url: "versions" in url))
    c = cli(endpoint, bucket)
    f = tmp_path / "a"
    f.write_bytes(b"1")
    assert c.upload("h/g.zip", f) is None
    c.drop_previous("h/g.zip", None)
    c.drop_previous("h/g.zip", "x")
    assert all_versions(endpoint, bucket) == ["h/g.zip"]


def test_cancelar_a_mitad_no_deja_objeto_ni_partes(endpoint, pool, tmp_path):
    bucket = make_bucket(endpoint)
    c = cli(endpoint, bucket)
    f = tmp_path / "a"
    f.write_bytes(bytes(12 << 20))
    asked = []

    def cancelled():
        asked.append(1)
        return len(asked) > 2

    assert code_of(lambda: c.upload("h/g.zip", f, cancelled=cancelled)) == "err.cloud.failed"
    assert all_versions(endpoint, bucket) == []
    assert any(m == "DELETE" and "uploadId" in url for m, url in pool.calls)


# ---- recuperar: hubs del contenedor y descargas con límite ----
def test_hubs_solo_da_los_prefijos_con_forma_de_id(endpoint, pool, tmp_path):
    c = cli(endpoint, make_bucket(endpoint))
    f = tmp_path / "a"
    f.write_bytes(b"x")
    one, two = secrets.token_hex(16), secrets.token_hex(16)
    for key in (
        f"{one}/a",
        f"{one}/b/c",
        f"{two}/a",
        f"{one.upper()}x/a",
        "fotos/2020/a.jpg",
        one[:-1] + "/a",
        "suelto",
    ):
        c.upload(key, f)
    pool.calls.clear()
    assert set(c.hubs()) == {one, two}
    assert [m for m, _ in pool.calls] == ["GET"]  # sin listar lo ajeno por dentro


def test_descarga_con_limite_y_cancelable(endpoint, pool, tmp_path):
    c = cli(endpoint, make_bucket(endpoint))
    f = tmp_path / "a"
    f.write_bytes(b"12345")
    c.upload("k", f)
    assert c.read("k", 5) == b"12345"
    c.download("k", tmp_path / "b", 5)
    assert (tmp_path / "b").read_bytes() == b"12345"
    for fn in (lambda: c.read("k", 4), lambda: c.download("k", tmp_path / "c", 4)):
        with pytest.raises(client.CloudError) as e:
            fn()
        assert e.value.params == {"reason": "TooLarge"}
    with pytest.raises(client.CloudError) as e:
        c.download("k", tmp_path / "d", cancelled=lambda: True)
    assert e.value.params == {"reason": "Cancelled"}


def test_descarga_cortada_a_medias(monkeypatch, tmp_path):
    monkeypatch.setattr(client, "new_pool", MotoPool)
    with http_server(200, {}, body=b"mitad", length=10) as (host, _):
        c = cli(f"https://{host}", "cubo", region="us-east-1")
        assert code_of(lambda: c.download("k", tmp_path / "a")) == "err.cloud.unreachable"
