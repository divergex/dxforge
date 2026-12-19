import os
import uuid
from collections.abc import Mapping
from typing import cast

from dxforge.client.settings_runtime import Schema, variable
from dxforge.crypto.secret_store import secret_reader
from dxforge.db.models import Function, Version

PLATFORM_PREFIX = "FORGE_"


def declared_settings(version: Version) -> Schema:
    manifest = version.manifest or {}
    return cast(Schema, manifest.get("settings", {}))


def to_env(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ",".join(str(item) for item in cast("list[object]", value))
    return str(value)


def settings_environment(tenant_id: uuid.UUID, function: Function, version: Version) -> dict[str, str]:
    declared = declared_settings(version)
    env = {
        variable(name): to_env(value)
        for name, value in function.settings.items()
        if name in declared and not declared[name]["secret"]
    }
    names = [name for name in function.secret_names if name in declared and declared[name]["secret"]]
    if names:
        reader = secret_reader()
        for name in names:
            env[variable(name)] = reader.get(tenant_id, function.id, name)
    return env


def child_environment(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    inherited = {key: value for key, value in os.environ.items() if not key.startswith(PLATFORM_PREFIX)}
    return {**inherited, **(extra or {})}
