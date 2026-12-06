import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.core import settings


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    return tmp_path / "data"


class Hub:
    """Servidor HTTP local de prueba: registra peticiones y responde con `status` (o redirige / espera)."""

    def __init__(self):
        self.requests = []
        self.status = 200
        self.location = None
        self.delay = 0.0

        hub = self

        class H(BaseHTTPRequestHandler):
            def _do(self):
                n = int(self.headers.get("content-length") or 0)
                body = self.rfile.read(n) if n else b""
                hub.requests.append(
                    {"method": self.command, "path": self.path, "headers": dict(self.headers), "body": body}
                )
                if hub.delay:
                    import time

                    time.sleep(hub.delay)
                try:
                    self.send_response(hub.status)
                    if hub.location:
                        self.send_header("Location", hub.location)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                except OSError:
                    pass

            do_POST = _do
            do_GET = _do

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/hook/secret-token"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def json(self, i=-1):
        return json.loads(self.requests[i]["body"].decode("utf-8"))


@pytest.fixture
def hub():
    h = Hub()
    yield h
    h.httpd.shutdown()
    h.httpd.server_close()
