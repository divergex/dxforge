import io
import uuid
import zipfile
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dxforge.api.main import create_app
from dxforge.crypto.secret_store import secret_reader
from dxforge.db.models import Function, Version
from dxforge.db.session import session_factory
from dxforge.executor.environment import settings_environment

server = TestClient(create_app(version="test"))

MANIFEST = b"""\
schema = 1

[project]
name = "demo"

[settings.days]
type = "int"
default = 30

[settings.mode]
type = "str"
choices = ["daily", "weekly"]
default = "daily"

[settings.tags]
type = "list[str]"
default = ["a"]

[settings.debug]
type = "bool"
default = false

[settings.api_key]
type = "str"
secret = true
"""


def _archive(manifest: bytes | None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("main.py", "print('hi')\n")
        if manifest is not None:
            archive.writestr("forge.toml", manifest)
    return buffer.getvalue()


def build(headers: dict[str, str], project_id: str, manifest: bytes | None) -> str:
    upload = server.post(
        "/api/v1/upload", headers=headers, files={"file": ("project.zip", _archive(manifest), "application/zip")}
    )
    assert upload.status_code == 201, upload.text
    response = server.post(
        f"/api/v1/projects/{project_id}/build", headers=headers, json={"file_id": upload.json()["file_id"]}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


class Deployed:
    def __init__(self, name: str, manifest: bytes | None = MANIFEST) -> None:
        tenant = server.post("/api/v1/tenants", json={"name": name}).json()
        self.tenant_id = uuid.UUID(tenant["id"])
        self.headers = {"Authorization": f"Bearer {tenant['api_key']}"}
        project = server.post("/api/v1/projects", headers=self.headers, json={"name": "demo"}).json()
        self.project_id = project["id"]
        self.version_id = self.build(manifest)
        function = server.post(
            "/api/v1/functions",
            headers=self.headers,
            json={
                "name": "demo/run",
                "project_id": self.project_id,
                "version_id": self.version_id,
                "command": ["python", "main.py"],
            },
        )
        assert function.status_code == 201, function.text
        self.function_id = function.json()["id"]

    def build(self, manifest: bytes | None) -> str:
        return build(self.headers, self.project_id, manifest)

    def settings(self, **params: str) -> dict[str, Any]:
        response = server.get(f"/api/v1/functions/{self.function_id}/settings", headers=self.headers, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    def put(self, body: dict[str, object]):
        return server.put(f"/api/v1/functions/{self.function_id}/settings", headers=self.headers, json=body)

    def environment(self) -> dict[str, str]:
        session = session_factory(self.tenant_id)
        try:
            function = session.get(Function, uuid.UUID(self.function_id))
            assert function is not None
            version = session.get(Version, function.version_id)
            assert version is not None
            return settings_environment(self.tenant_id, function, version)
        finally:
            session.close()


@pytest.fixture
def deployed() -> Deployed:
    return Deployed("settings-a")


def test_a_version_records_what_its_forge_toml_declares(deployed: Deployed) -> None:
    declared = {item["name"]: item for item in deployed.settings()["declared"]}

    assert list(declared) == ["days", "mode", "tags", "debug", "api_key"]
    assert declared["days"]["default"] == 30 and declared["days"]["required"] is False
    assert declared["api_key"]["secret"] is True and declared["api_key"]["required"] is True
    assert declared["mode"]["choices"] == ["daily", "weekly"]


def test_values_are_stored_and_injected_as_plain_variables(deployed: Deployed) -> None:
    response = deployed.put({"values": {"days": 365, "mode": "weekly", "tags": ["x", "y"], "debug": True}})

    assert response.status_code == 200, response.text
    assert response.json()["values"] == {"days": 365, "mode": "weekly", "tags": ["x", "y"], "debug": True}
    assert deployed.environment() == {"DAYS": "365", "MODE": "weekly", "TAGS": "x,y", "DEBUG": "true"}


def test_a_secret_goes_to_the_secret_store_and_is_never_returned(deployed: Deployed) -> None:
    response = deployed.put({"secrets": {"api_key": "hunter2"}})

    assert response.status_code == 200, response.text
    assert response.json()["secrets"] == ["api_key"] and "hunter2" not in response.text
    assert "hunter2" not in str(deployed.settings())
    assert deployed.environment() == {"API_KEY": "hunter2"}
    assert secret_reader().get(deployed.tenant_id, uuid.UUID(deployed.function_id), "api_key") == "hunter2"

    removed = deployed.put({"secrets": {"api_key": None}})
    assert removed.json()["secrets"] == [] and deployed.environment() == {}


def test_putting_values_replaces_them_but_leaves_secrets_alone(deployed: Deployed) -> None:
    _ = deployed.put({"values": {"days": 1}, "secrets": {"api_key": "kept"}})

    _ = deployed.put({"values": {"mode": "weekly"}})

    assert deployed.settings()["values"] == {"mode": "weekly"}
    assert deployed.environment() == {"MODE": "weekly", "API_KEY": "kept"}


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"values": {"days": "many"}}, "days: expected int"),
        ({"values": {"mode": "hourly"}}, "mode: 'hourly' is not one of"),
        ({"values": {"nope": 1}}, "nope: not a setting this version declares"),
        ({"values": {"api_key": "x"}}, "api_key: not a setting this version declares"),
        ({"secrets": {"days": "x"}}, "days: not a secret this version declares"),
        ({"secrets": {"api_key": ""}}, None),
    ],
)
def test_values_are_checked_against_the_declared_settings(deployed: Deployed, body: dict[str, object], message: str | None) -> None:
    response = deployed.put(body)

    assert response.status_code == 422
    if message is not None:
        assert message in response.text
    assert deployed.settings()["values"] == {}


def test_settings_can_be_read_as_another_version_declares_them(deployed: Deployed) -> None:
    newer = deployed.build(MANIFEST + b'\n[settings.extra]\ntype = "str"\ndefault = "x"\n')

    current = [item["name"] for item in deployed.settings()["declared"]]
    loaded = deployed.settings(version_id=newer)

    assert "extra" not in current
    assert [item["name"] for item in loaded["declared"]][-1] == "extra"
    assert loaded["version_id"] == newer
    assert server.get(
        f"/api/v1/functions/{deployed.function_id}/settings",
        headers=deployed.headers,
        params={"version_id": str(uuid.uuid4())},
    ).status_code == 404


def test_values_stored_for_a_setting_the_version_no_longer_declares_are_not_injected() -> None:
    deployed = Deployed("settings-b")
    _ = deployed.put({"values": {"days": 5}})
    newer = deployed.build(b'schema = 1\n[project]\nname = "demo"\n[settings.mode]\ntype = "str"\ndefault = "daily"\n')
    moved = server.put(
        f"/api/v1/functions/{deployed.function_id}",
        headers=deployed.headers,
        json={
            "name": "demo/run",
            "project_id": deployed.project_id,
            "version_id": newer,
            "command": ["python", "main.py"],
        },
    )
    assert moved.status_code == 200, moved.text

    assert deployed.environment() == {}


def test_a_version_without_a_forge_toml_declares_nothing() -> None:
    deployed = Deployed("settings-c", manifest=None)

    assert deployed.settings()["declared"] == []
    assert deployed.put({"values": {"days": 1}}).status_code == 422


def test_a_bad_settings_table_rejects_the_upload() -> None:
    tenant = server.post("/api/v1/tenants", json={"name": "settings-d"}).json()
    headers = {"Authorization": f"Bearer {tenant['api_key']}"}
    project = server.post("/api/v1/projects", headers=headers, json={"name": "demo"}).json()

    upload = server.post(
        "/api/v1/upload",
        headers=headers,
        files={"file": ("p.zip", _archive(b'[settings.path]\ntype = "str"\n'), "application/zip")},
    )
    response = server.post(
        f"/api/v1/projects/{project['id']}/build", headers=headers, json={"file_id": upload.json()["file_id"]}
    )

    assert response.status_code == 400
    assert "PATH is an environment variable" in response.text


def test_tenants_cannot_touch_each_others_settings(deployed: Deployed) -> None:
    other = Deployed("settings-e")

    response = server.put(
        f"/api/v1/functions/{deployed.function_id}/settings", headers=other.headers, json={"values": {"days": 1}}
    )

    assert response.status_code == 404
