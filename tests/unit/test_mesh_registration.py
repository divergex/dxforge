import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from dxforge.executor.mesh import MeshRegistration


class FakeMesh:
    def __init__(self) -> None:
        self.registered: list[dict[str, object]] = []
        self.beats = 0
        self.removed = 0
        self.forget = False
        mesh = self

        class Handler(BaseHTTPRequestHandler):
            def _json(self, status: int, body: object) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                _ = self.wfile.write(data)

            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                try:
                    body = json.loads(raw)
                except ValueError:
                    return self._json(400, {"error": "invalid JSON body"})
                if self.path == "/services":
                    mesh.registered.append(body)
                    mesh.forget = False
                    return self._json(200, {"uuid": f"id-{len(mesh.registered)}", "ttl_seconds": 0.5})
                if mesh.forget:
                    return self._json(404, {"error": "unknown service"})
                mesh.beats += 1
                self._json(200, {"uuid": "x"})

            def do_DELETE(self) -> None:
                mesh.removed += 1
                self._json(200, {})

            def log_message(self, format: str, *args: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def mesh() -> Iterator[FakeMesh]:
    fake = FakeMesh()
    yield fake
    fake.server.shutdown()


def _until(condition, seconds: float = 10.0) -> None:
    import time

    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError("timed out")


def test_a_registration_is_kept_alive_and_removed_on_exit(mesh: FakeMesh) -> None:
    with MeshRegistration(mesh.url, "mongo", "mongodb://127.0.0.1:1", ["mongodb"]):
        _until(lambda: mesh.beats >= 2)
        assert mesh.registered[0] == {"name": "mongo", "url": "mongodb://127.0.0.1:1", "tags": ["mongodb"]}

    assert mesh.removed == 1


def test_a_registration_the_mesh_forgot_is_made_again(mesh: FakeMesh) -> None:
    with MeshRegistration(mesh.url, "mongo", "mongodb://127.0.0.1:1", []):
        _until(lambda: mesh.beats >= 1)
        mesh.forget = True
        _until(lambda: len(mesh.registered) == 2)
