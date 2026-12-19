import re
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import ClassVar, Literal, cast
from urllib.parse import urlsplit

import tomlkit
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)
from tomlkit.container import Container
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import Table
from tomlkit.toml_document import TOMLDocument

from dxforge.client import settings_runtime

MANIFEST = "forge.toml"
SCHEMA_VERSION = 1

# Probes run on the dxforge host, so the server only accepts loopback targets.
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

COMMAND_FIELDS = ("kind", "health", "alive_timeout_seconds", "hard_timeout_seconds")


class ManifestError(ValueError):
    pass


class CommandMesh(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1)
    scheme: str = "http"
    tags: list[str] = Field(default_factory=list)


class Command(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    argv: list[str] = Field(min_length=1)
    # A service runs until stopped, so it gets no hard timeout unless one is set.
    kind: Literal["service", "job"] = "job"
    health: str | None = None
    alive_timeout_seconds: int | None = Field(default=None, ge=1)
    hard_timeout_seconds: int | None = Field(default=None, ge=1)
    ports: list[int] = Field(default_factory=list)
    volumes: list[str] = Field(default_factory=list)
    mesh: CommandMesh | None = None

    @field_validator("argv")
    @classmethod
    def _argv(cls, argv: list[str]) -> list[str]:
        if any(not arg or "\x00" in arg for arg in argv):
            raise ValueError("arguments must be non-empty")
        return argv

    @field_validator("health")
    @classmethod
    def _health(cls, health: str | None) -> str | None:
        if health is None:
            return None
        try:
            parsed = urlsplit(health)
            _ = parsed.port
        except ValueError:
            raise ValueError("not a valid URL")
        if parsed.scheme not in ("http", "https") or parsed.hostname not in _LOOPBACK_HOSTS:
            raise ValueError("must be an http(s) URL on localhost, 127.0.0.1 or ::1")
        return health


class Project(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    build_tool: Literal["none", "make", "docker"] = "none"
    build_command: str | None = None
    settings_file: str | None = None
    verify_settings: bool = False

    @field_validator("settings_file")
    @classmethod
    def _inside_project(cls, file: str | None) -> str | None:
        if file is not None and (PurePath(file).is_absolute() or ".." in PurePath(file).parts):
            raise ValueError("must be a path inside the project")
        return file


class Remote(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    url: str


class Manifest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: int = Field(default=SCHEMA_VERSION, alias="schema")
    project: Project
    remote: dict[str, Remote] = Field(default_factory=dict)
    commands: dict[str, Command] = Field(default_factory=dict)
    settings: dict[str, dict[str, object]] = Field(default_factory=dict)

    @field_validator("schema_version")
    @classmethod
    def _schema(cls, version: int) -> int:
        if version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema {version}; this forge reads schema {SCHEMA_VERSION}")
        return version

    @field_validator("commands")
    @classmethod
    def _names(cls, commands: dict[str, Command]) -> dict[str, Command]:
        for name in commands:
            if not _NAME.match(name):
                raise ValueError(f"invalid command name {name!r}")
        return commands

    @field_validator("settings", mode="before")
    @classmethod
    def _settings(cls, raw: object) -> dict[str, dict[str, object]]:
        if not isinstance(raw, dict):
            raise ValueError("must be a table")
        try:
            return cast("dict[str, dict[str, object]]", settings_runtime.normalize(cast("dict[str, object]", raw)))
        except settings_runtime.SettingsError as error:
            raise ValueError(str(error)) from error


@dataclass
class Loaded:
    path: Path
    document: TOMLDocument
    manifest: Manifest

    @property
    def root(self) -> Path:
        return self.path.parent

    def save(self) -> None:
        self.manifest = save(self.path, self.document)


def _message(error: ValidationError) -> str:
    parts: list[str] = []
    for item in error.errors():
        where = ".".join(str(part) for part in item["loc"]) or "manifest"
        message = item["msg"].removeprefix("Value error, ")
        parts.append(f"{where}: {message}")
    return "; ".join(parts)


def validate(document: TOMLDocument) -> Manifest:
    try:
        return Manifest.model_validate(document.unwrap())
    except ValidationError as error:
        raise ManifestError(_message(error)) from error


def find(start: Path | None = None) -> Path:
    """The nearest `forge.toml` at or above `start`, like git finds its repository."""
    here = (start or Path.cwd()).resolve()
    for directory in (here, *here.parents):
        candidate = directory / MANIFEST
        if candidate.is_file():
            return candidate
    raise ManifestError(f"no {MANIFEST} here or in a parent directory; run 'forge init'")


def load(path: Path) -> Loaded:
    try:
        document = tomlkit.parse(path.read_text())
    except TOMLKitError as error:
        raise ManifestError(f"{path}: {error}") from error
    try:
        manifest = validate(document)
    except ManifestError as error:
        raise ManifestError(f"{path}: {error}") from error
    return Loaded(path=path, document=document, manifest=manifest)


def save(path: Path, document: TOMLDocument) -> Manifest:
    """Writes the document, but only if it is still a valid manifest."""
    manifest = validate(document)
    _ = path.write_text(tomlkit.dumps(document))
    return manifest


def new_document(name: str, build_tool: str = "none") -> TOMLDocument:
    document = tomlkit.document()
    _ = document.add(tomlkit.comment("dxforge project. Edit by hand or with `forge command ...`."))
    _ = document.add("schema", SCHEMA_VERSION)
    _ = document.add(tomlkit.nl())
    project = tomlkit.table()
    _ = project.add("name", name)
    _ = project.add("build_tool", build_tool)
    _ = document.add("project", project)
    return document


def set_settings_file(document: TOMLDocument, file: str, verify_on_load: bool) -> None:
    project = cast(Table, document["project"])
    project["settings_file"] = file
    project["verify_settings"] = verify_on_load


def _commands(document: TOMLDocument, create: bool = False) -> Container | Table:
    if "commands" not in document:
        if not create:
            raise ManifestError("this project has no commands")
        document["commands"] = tomlkit.table(is_super_table=True)
    return cast("Container | Table", document["commands"])


def add_command(
    document: TOMLDocument, name: str, argv: list[str], fields: dict[str, object]
) -> None:
    commands = _commands(document, create=True)
    if name in commands:
        raise ManifestError(f"command {name!r} already exists")
    table = tomlkit.table()
    table["argv"] = argv
    for key, value in fields.items():
        if value is not None:
            table[key] = value
    commands[name] = table


def update_command(
    document: TOMLDocument,
    name: str,
    argv: list[str] | None,
    fields: dict[str, object],
    unset: list[str],
) -> None:
    commands = _commands(document)
    if name not in commands:
        raise ManifestError(f"no command {name!r}")
    table = cast(Table, commands[name])
    if argv:
        table["argv"] = argv
    for key, value in fields.items():
        if value is not None:
            table[key] = value
    for key in unset:
        if key not in COMMAND_FIELDS:
            raise ManifestError(f"cannot unset {key!r}; one of {', '.join(COMMAND_FIELDS)}")
        if key in table:
            del table[key]


def remove_command(document: TOMLDocument, name: str) -> None:
    commands = _commands(document)
    if name not in commands:
        raise ManifestError(f"no command {name!r}")
    del commands[name]


def set_remote(document: TOMLDocument, name: str, url: str) -> None:
    if "remote" not in document:
        document["remote"] = tomlkit.table(is_super_table=True)
    table = tomlkit.table()
    table["url"] = url
    cast("Container | Table", document["remote"])[name] = table


def remove_remote(document: TOMLDocument, name: str) -> None:
    remotes = cast("Container | Table", document["remote"]) if "remote" in document else None
    if remotes is None or name not in remotes:
        raise ManifestError(f"no remote {name!r}")
    del remotes[name]
