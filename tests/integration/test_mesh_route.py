import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from dxforge.api.main import create_app
from dxforge.config import settings

server = TestClient(create_app(version="test"))

SERVICE = {"uuid": "u1", "name": "synthetic", "url": "http://127.0.0.1:1", "protocols": ["http"], "tags": ["feed"], "endpoints": {}}


@pytest.fixture
def mesh(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[list[str]]]:
    asked: list[list[str]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            asked.append(parse_qs(urlsplit(self.path).query).get("tag", []))
            body = json.dumps([SERVICE]).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            _ = self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    fake = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "mesh_url", f"http://127.0.0.1:{fake.server_port}")
    yield asked
    fake.shutdown()


def _headers() -> dict[str, str]:
    created = server.post("/api/v1/tenants", json={"name": "mesh-route"}).json()
    return {"Authorization": f"Bearer {created['api_key']}"}


def test_the_registry_is_listed_through_the_api_with_the_tags_asked_for(mesh: list[list[str]]) -> None:
    response = server.get("/api/v1/mesh/discover", params={"tag": ["feed", "daily"]}, headers=_headers())

    assert response.status_code == 200
    assert [service["name"] for service in response.json()] == ["synthetic"]
    assert mesh == [["feed", "daily"]]


def test_the_registry_needs_a_tenant_key(mesh: list[list[str]]) -> None:
    assert server.get("/api/v1/mesh/discover").status_code == 401
    assert mesh == []


def test_without_a_mesh_url_it_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mesh_url", "")

    response = server.get("/api/v1/mesh/discover", headers=_headers())

    assert response.status_code == 503 and "FORGE_MESH_URL" in response.json()["detail"]


def test_an_unreachable_mesh_is_a_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mesh_url", "http://127.0.0.1:1")

    response = server.get("/api/v1/mesh/discover", headers=_headers())

    assert response.status_code == 503 and "mesh is unavailable" in response.json()["detail"]
