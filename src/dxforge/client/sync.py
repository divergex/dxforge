from dxforge.client.api import ApiError, Client, Json
from dxforge.client.manifest import Manifest


def function_name(manifest: Manifest, command: str) -> str:
    return f"{manifest.project.name}/{command}"


def find_project(client: Client, manifest: Manifest) -> Json | None:
    for project in client.projects():
        if project["name"] == manifest.project.name:
            return project
    return None


def ensure_project(client: Client, manifest: Manifest) -> Json:
    """The server's project for this manifest, created on first use."""
    return find_project(client, manifest) or client.create_project(
        manifest.project.name, manifest.project.build_tool
    )


def push(client: Client, manifest: Manifest, archive: bytes) -> Json:
    project = ensure_project(client, manifest)
    body: Json = {
        "file_id": client.upload(archive),
        "build_tool": manifest.project.build_tool,
    }
    if manifest.project.build_command:
        body["build_command"] = manifest.project.build_command
    return client.build(str(project["id"]), body)


def find_version(client: Client, project_id: str, number: int | None = None) -> Json:
    versions = client.versions(project_id)
    if not versions:
        raise ApiError(404, "this project has no versions yet; run 'forge push'")
    if number is None:
        return max(versions, key=lambda version: int(str(version["version_number"])))
    for version in versions:
        if version["version_number"] == number:
            return version
    raise ApiError(404, f"no version {number}")


def function_body(manifest: Manifest, command: str, project_id: str, version_id: str) -> Json:
    spec = manifest.commands[command]
    body: Json = {
        "name": function_name(manifest, command),
        "project_id": project_id,
        "version_id": version_id,
        "command": spec.argv,
        "health_url": spec.health,
    }
    if spec.alive_timeout_seconds is not None:
        body["alive_timeout_seconds"] = spec.alive_timeout_seconds
    if spec.hard_timeout_seconds is not None:
        body["hard_timeout_seconds"] = spec.hard_timeout_seconds
    elif spec.kind == "service":
        body["hard_timeout_seconds"] = None
    body["ports"] = spec.ports
    body["volumes"] = spec.volumes
    body["mesh"] = spec.mesh.model_dump(exclude_none=True) if spec.mesh else None
    return body


def deploy(
    client: Client,
    manifest: Manifest,
    commands: list[str],
    project_id: str,
    version_id: str,
) -> list[tuple[str, str]]:
    """Creates or updates one function per command, pinned to the version. Returns (name, action)."""
    existing = {
        str(function["name"]): str(function["id"])
        for function in client.functions()
        if function["project_id"] == project_id
    }
    done: list[tuple[str, str]] = []
    for command in commands:
        body = function_body(manifest, command, project_id, version_id)
        name = str(body["name"])
        if name in existing:
            _ = client.update_function(existing[name], body)
            done.append((name, "updated"))
        else:
            _ = client.create_function(body)
            done.append((name, "created"))
    return done
