import io
import time
import urllib.request
import uuid
import zipfile
from collections.abc import Callable
from typing import Any

import docker
import httpx
import pytest
from fastapi.testclient import TestClient

from dxforge.api.main import create_app
from dxforge.config import settings
from dxforge.db.models import Execution
from dxforge.db.session import session_factory
from dxforge.scheduler.dispatcher import dispatch_schedule

pytestmark = pytest.mark.skipif(
    not (settings.bao_ingest_token and settings.minio_ingest_secret_key), reason="infra not configured"
)

client = TestClient(create_app(version="test"))
MESH = "http://127.0.0.1:8080"

DOCKERFILE = b"""\
FROM python:3.11-slim
COPY server.py /srv/server.py
RUN chmod 644 /srv/server.py && useradd -m -u 2000 app && mkdir /data && chown app /data
USER app
"""

SERVER = b"""\
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

boots = int(open("/data/boots").read()) + 1 if os.path.exists("/data/boots") else 1
open("/data/boots", "w").write(str(boots))
print("boot", boots, "token", os.environ.get("TOKEN"), flush=True)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = f"boot {boots}".encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
"""

MANIFEST = b'schema = 1\n[project]\nname = "svc"\n[settings.token]\ntype = "str"\ndefault = "none"\n'


def _wait_for(condition: Callable[[], Any], what: str, timeout: float = 90) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = condition()
        if found:
            return found
        time.sleep(0.3)
    raise AssertionError(f"timed out waiting for {what}")


def _discover(tag: str) -> list[dict[str, Any]]:
    return httpx.get(f"{MESH}/discover", params={"tag": tag}, timeout=5).json()


class Service:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        try:
            _ = docker.from_env().ping()
            _ = httpx.get(f"{MESH}/health", timeout=2)
        except Exception:
            pytest.skip("docker or the mesh is not reachable")
        monkeypatch.setattr(settings, "mesh_url", MESH)
        tenant = client.post("/api/v1/tenants", json={"name": f"svc-{uuid.uuid4().hex[:6]}"}).json()
        self.tenant_id = uuid.UUID(tenant["id"])
        self.headers = {"Authorization": f"Bearer {tenant['api_key']}"}
        self.tag = f"svc-{uuid.uuid4().hex[:8]}"
        project = client.post(
            "/api/v1/projects", json={"name": "svc", "build_tool": "docker"}, headers=self.headers
        ).json()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("Dockerfile", DOCKERFILE)
            archive.writestr("server.py", SERVER)
            archive.writestr("forge.toml", MANIFEST)
        upload = client.post(
            "/api/v1/upload", files={"file": ("p.zip", buffer.getvalue(), "application/zip")}, headers=self.headers
        )
        version = client.post(
            f"/api/v1/projects/{project['id']}/build", json={"file_id": upload.json()["file_id"]}, headers=self.headers
        )
        assert version.status_code == 201, version.text
        self.project_id = project["id"]
        self.version_id = version.json()["id"]
        self.function_id = self.function()
        self.started: list[str] = []

    def function(self, **extra: Any) -> str:
        body = {
            "name": "svc/run",
            "project_id": self.project_id,
            "version_id": self.version_id,
            "command": ["python", "/srv/server.py"],
            "hard_timeout_seconds": None,
            "ports": [8000],
            "volumes": ["data:/data"],
            "mesh": {"name": "svc", "scheme": "http", "tags": [self.tag]},
            **extra,
        }
        response = client.post("/api/v1/functions", json=body, headers=self.headers)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def start(self, backend: str = "docker") -> str:
        schedule = client.post(
            "/api/v1/schedules",
            json={"function_id": self.function_id, "rule": None, "executor_backend": backend},
            headers=self.headers,
        )
        assert schedule.status_code == 201, schedule.text
        schedule_id = schedule.json()["id"]
        _ = dispatch_schedule(self.tenant_id, uuid.UUID(schedule_id))

        def execution() -> str | None:
            listing = client.get(f"/api/v1/executions?schedule_id={schedule_id}", headers=self.headers).json()
            return listing[0]["id"] if listing else None

        started = _wait_for(execution, "the execution to exist")
        self.started.append(started)
        return started

    def status(self, execution_id: str) -> str:
        session = session_factory(self.tenant_id)
        try:
            execution = session.get(Execution, uuid.UUID(execution_id))
            assert execution is not None
            return execution.status
        finally:
            session.close()

    def stop(self, execution_id: str) -> None:
        assert client.post(f"/api/v1/executions/{execution_id}/stop", headers=self.headers).status_code in (200, 202)
        _wait_for(lambda: self.status(execution_id) != "running", "the execution to stop")

    def answer(self) -> str:
        url = _wait_for(lambda: (found := _discover(self.tag)) and found[0]["url"], "the service on the mesh")
        return _wait_for(lambda: _get(url), "the service to answer")


def _get(url: str) -> str | None:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.read().decode()
    except OSError:
        return None


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch):
    service = Service(monkeypatch)
    yield service
    for execution in service.started:
        if service.status(execution) == "running":
            service.stop(execution)
    docker_client = docker.from_env()
    for volume in docker_client.volumes.list(filters={"name": f"dxforge-{service.function_id}"}):
        volume.remove(force=True)


def test_a_docker_service_is_published_on_the_mesh_and_keeps_its_volume(service: Service) -> None:
    first = service.start()
    assert service.answer() == "boot 1"
    discovered = _discover(service.tag)[0]
    assert discovered["name"] == "svc" and f"tenant:{service.tenant_id}" in discovered["tags"]
    assert discovered["url"].startswith("http://127.0.0.1:")
    assert client.get(f"/api/v1/executions/{first}", headers=service.headers).json()["status"] == "running"

    service.stop(first)
    assert service.status(first) == "stopped"
    _wait_for(lambda: not _discover(service.tag), "the service to leave the mesh")

    second = service.start()
    assert service.answer() == "boot 2"
    service.stop(second)


def test_settings_reach_the_container_and_its_output_is_logged_while_it_runs(service: Service) -> None:
    put = client.put(
        f"/api/v1/functions/{service.function_id}/settings", json={"values": {"token": "abc"}}, headers=service.headers
    )
    assert put.status_code == 200, put.text

    execution = service.start()
    _ = service.answer()
    logs = client.get(f"/api/v1/executions/{execution}/logs", headers=service.headers).json()["stdout"]

    assert "boot 1 token abc" in logs
    service.stop(execution)


def test_ports_and_volumes_are_refused_on_the_host_backend(service: Service) -> None:
    response = client.post(
        "/api/v1/schedules",
        json={"function_id": service.function_id, "rule": None, "executor_backend": "host"},
        headers=service.headers,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "extra",
    [
        {"ports": [0]},
        {"ports": [8000, 8000]},
        {"volumes": ["data/data"]},
        {"volumes": ["data:/a/../b"]},
        {"volumes": ["a:/x", "a:/y"]},
        {"ports": [], "mesh": {"tags": []}},
        {"mesh": {"tags": ["tenant:someone-else"]}},
    ],
)
def test_bad_service_declarations_are_rejected(service: Service, extra: dict[str, Any]) -> None:
    response = client.post(
        "/api/v1/functions",
        json={
            "name": "x",
            "project_id": service.project_id,
            "version_id": service.version_id,
            "command": ["serve"],
            **extra,
        },
        headers=service.headers,
    )

    assert response.status_code == 422
