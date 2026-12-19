from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from hvac.exceptions import VaultError
from requests.exceptions import RequestException

from dxforge.api.schemas import (
    FunctionSettingsIn,
    FunctionSettingsOut,
    SettingDeclaration,
)
from dxforge.auth.dependencies import TenantContext, get_current_tenant
from dxforge.client.settings_runtime import Spec, coerce
from dxforge.crypto.secret_store import secret_writer
from dxforge.db.models import Function, Version
from dxforge.executor.environment import declared_settings

router = APIRouter(prefix="/functions", tags=["functions"])


def _owned(context: TenantContext, function_id: UUID) -> Function:
    function = context.session.get(Function, function_id)
    if function is None:
        raise HTTPException(status_code=404, detail="function not found")
    return function


def _declaration_out(name: str, spec: Spec) -> SettingDeclaration:
    return SettingDeclaration(
        name=name,
        type=spec["type"],
        default=spec["default"],
        choices=spec["choices"],
        secret=spec["secret"],
        description=spec["description"],
        required=spec["default"] is None,
    )


def _out(function: Function, version: Version) -> FunctionSettingsOut:
    return FunctionSettingsOut(
        version_id=version.id,
        declared=[_declaration_out(name, spec) for name, spec in declared_settings(version).items()],
        values=dict(function.settings),
        secrets=list(function.secret_names),
    )


@router.get("/{function_id}/settings", response_model=FunctionSettingsOut)
def get_settings(
    function_id: UUID,
    context: Annotated[TenantContext, Depends(get_current_tenant)],
    version_id: UUID | None = None,
) -> FunctionSettingsOut:
    function = _owned(context, function_id)
    version = context.session.get(Version, version_id or function.version_id)
    if version is None or version.project_id != function.project_id:
        raise HTTPException(status_code=404, detail="version not found in this function's project")
    return _out(function, version)


@router.put("/{function_id}/settings", response_model=FunctionSettingsOut)
def put_settings(
    function_id: UUID,
    body: FunctionSettingsIn,
    context: Annotated[TenantContext, Depends(get_current_tenant)],
) -> FunctionSettingsOut:
    function = _owned(context, function_id)
    version = context.session.get(Version, function.version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="version not found")
    declared = declared_settings(version)

    problems: list[str] = []
    values: dict[str, object] = {}
    for name, value in body.values.items():
        spec = declared.get(name)
        if spec is None or spec["secret"]:
            problems.append(f"{name}: not a setting this version declares")
        elif value is not None:
            try:
                values[name] = coerce(spec, value)
            except ValueError as error:
                problems.append(f"{name}: {error}")
    for name in body.secrets:
        spec = declared.get(name)
        if spec is None or not spec["secret"]:
            problems.append(f"{name}: not a secret this version declares")
    if problems:
        raise HTTPException(status_code=422, detail="; ".join(problems))

    names = set(function.secret_names)
    writer = secret_writer()
    try:
        for name, secret in body.secrets.items():
            if secret is None:
                writer.delete(context.tenant.id, function.id, name)
                names.discard(name)
            else:
                writer.put(context.tenant.id, function.id, name, secret)
                names.add(name)
    except (VaultError, RequestException) as error:
        raise HTTPException(status_code=503, detail=f"the secret store is unavailable: {error}") from error

    function.settings = values
    function.secret_names = sorted(names)
    context.session.commit()
    return _out(function, version)
