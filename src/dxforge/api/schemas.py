import json
import re
from datetime import datetime
from typing import Annotated, Any, ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from dxforge.config import settings


class TenantCreate(BaseModel):
    name: str


class TenantCreated(BaseModel):
    id: UUID
    name: str
    api_key: str


class ProjectCreate(BaseModel):
    name: str
    build_tool: Literal["none", "make", "docker"] = "none"


class ProjectUpdate(BaseModel):
    name: str


class ProjectOut(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    build_tool: str
    created_at: datetime


class UploadOut(BaseModel):
    file_id: str


class CredentialCreate(BaseModel):
    name: str
    private_key: str


class CredentialOut(BaseModel):
    id: UUID
    name: str


class BuildRequest(BaseModel):
    file_id: str | None = None
    repo_url: str | None = None
    credential_id: UUID | None = None
    runtime: str | None = None
    build_tool: Literal["none", "make", "docker"] | None = None
    build_command: str | None = None


VOLUME = re.compile(r"[a-z][a-z0-9_-]{0,30}:/[A-Za-z0-9_./-]+")


class FunctionMesh(BaseModel):

    name: str | None = Field(default=None, min_length=1, max_length=255)
    scheme: str = Field(default="http", pattern=r"^[a-z][a-z0-9+.-]{0,15}$")
    tags: list[Annotated[str, StringConstraints(min_length=1, max_length=64)]] = Field(
        default_factory=list, max_length=16
    )

    @field_validator("tags")
    @classmethod
    def _tags(cls, tags: list[str]) -> list[str]:
        if any(tag.startswith("tenant:") for tag in tags):
            raise ValueError("tags starting with 'tenant:' are set by the platform")
        return tags


class FunctionCreate(BaseModel):
    name: str
    project_id: UUID
    version_id: UUID
    command: list[str]
    description: str | None = None
    # Loopback URL polled for liveness; no 2xx for alive_timeout_seconds kills the run.
    health_url: str | None = None
    alive_timeout_seconds: int = Field(default=30, ge=1)
    # Kill after this many seconds regardless of health; null = never.
    hard_timeout_seconds: int | None = Field(
        default_factory=lambda: settings.execution_timeout_seconds, ge=1
    )
    ports: list[Annotated[int, Field(ge=1, le=65535)]] = Field(default_factory=list, max_length=8)
    volumes: list[str] = Field(default_factory=list, max_length=4)
    mesh: FunctionMesh | None = None

    @field_validator("volumes")
    @classmethod
    def _volumes(cls, volumes: list[str]) -> list[str]:
        for volume in volumes:
            if not VOLUME.fullmatch(volume) or ".." in volume.split("/"):
                raise ValueError(f"{volume!r} is not a name:/absolute/path volume")
        if len({volume.partition(":")[0] for volume in volumes}) != len(volumes):
            raise ValueError("volume names must be unique")
        return volumes

    @field_validator("ports")
    @classmethod
    def _ports(cls, ports: list[int]) -> list[int]:
        if len(set(ports)) != len(ports):
            raise ValueError("ports must be unique")
        return ports

    @model_validator(mode="after")
    def _mesh_needs_a_port(self) -> "FunctionCreate":
        if self.mesh is not None and not self.ports:
            raise ValueError("mesh needs at least one port to point at")
        return self


class FunctionOut(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    project_id: UUID
    version_id: UUID
    command: list[str]
    health_url: str | None
    alive_timeout_seconds: int
    hard_timeout_seconds: int | None
    ports: list[int]
    volumes: list[str]
    mesh: FunctionMesh | None
    created_at: datetime
    updated_at: datetime


class VersionOut(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(from_attributes=True)

    id: UUID
    version_number: int
    runtime: str
    build_tool: str
    status: str
    created_at: datetime


class ScheduleCreate(BaseModel):
    function_id: UUID
    version_id: UUID | None = None
    # Repeat cycle (see scheduler/cron.py); null = run once, at submit/update time.
    rule: str | None = None
    enabled: bool = True
    executor_backend: str = "host"


class ScheduleOut(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(from_attributes=True)

    id: UUID
    function_id: UUID
    version_id: UUID | None
    rule: str | None
    enabled: bool
    executor_backend: str
    last_fired_at: datetime | None
    trigger_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ExecutionOut(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(from_attributes=True)

    id: UUID
    schedule_id: UUID | None
    function_id: UUID
    version_id: UUID
    status: str
    executor_backend: str
    exit_code: int | None
    started_at: datetime
    finished_at: datetime | None
    duration_seconds: float | None
    heartbeat_at: datetime | None
    stop_requested: bool


class ExecutionLogsOut(BaseModel):
    execution_id: UUID
    stdout: str
    stderr: str


MAX_RECORD_DATA_BYTES = 64 * 1024


class RecordIn(BaseModel):
    role: Literal["strategy", "broker"]
    source: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    kind: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=50)]
    strategy: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None = None
    ref: Annotated[str, StringConstraints(min_length=1, max_length=200)] | None = None
    ts: datetime | None = None
    data: dict[str, Any] = Field(default_factory=dict)

    @field_validator("data")
    @classmethod
    def _small(cls, data: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(data, default=str)) > MAX_RECORD_DATA_BYTES:
            raise ValueError(f"data is larger than {MAX_RECORD_DATA_BYTES} bytes")
        return data


class RecordOut(BaseModel):
    ts: datetime
    role: str
    source: str
    kind: str
    strategy: str | None
    ref: str | None
    data: dict[str, Any]


class RecordsAdded(BaseModel):
    added: int


class StrategyOut(BaseModel):
    name: str
    events: int
    last_ts: datetime


class SettingDeclaration(BaseModel):
    name: str
    type: str
    default: Any = None
    choices: list[str] | None = None
    secret: bool
    description: str
    required: bool


class FunctionSettingsOut(BaseModel):
    version_id: UUID
    declared: list[SettingDeclaration]
    values: dict[str, Any]
    secrets: list[str]


class FunctionSettingsIn(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    secrets: dict[str, Annotated[str, StringConstraints(min_length=1, max_length=8192)] | None] = Field(
        default_factory=dict
    )


class MeshServiceOut(BaseModel):
    uuid: str = ""
    name: str
    url: str
    protocols: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    endpoints: dict[str, dict[str, Any]] = Field(default_factory=dict)
