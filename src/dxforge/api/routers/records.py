from collections.abc import Callable
from datetime import datetime, timezone
from typing import Annotated, Any, TypeVar

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pymongo.errors import PyMongoError

from dxforge.api.schemas import RecordIn, RecordOut, RecordsAdded, StrategyOut
from dxforge.auth.dependencies import TenantContext, get_current_tenant
from dxforge.records.store import RecordsUnavailable, RecordStore, tenant_store

router = APIRouter(prefix="/records", tags=["records"])

T = TypeVar("T")


def get_store(context: Annotated[TenantContext, Depends(get_current_tenant)]) -> RecordStore:
    try:
        return tenant_store(context.tenant.id)
    except RecordsUnavailable as error:
        raise HTTPException(status_code=503, detail=f"the records store is unavailable: {error}") from error


def _stored(action: Callable[[], T]) -> T:
    try:
        return action()
    except PyMongoError as error:
        raise HTTPException(status_code=503, detail=f"the records store is unavailable: {error}") from error


@router.post("/events", status_code=201, response_model=RecordsAdded)
def add_events(
    events: Annotated[list[RecordIn], Body(min_length=1, max_length=500)],
    store: Annotated[RecordStore, Depends(get_store)],
) -> RecordsAdded:
    now = datetime.now(timezone.utc)
    rows = [{**event.model_dump(), "ts": event.ts or now} for event in events]
    return RecordsAdded(added=_stored(lambda: store.append(rows)))


@router.get("/events", response_model=list[RecordOut])
def list_events(
    store: Annotated[RecordStore, Depends(get_store)],
    strategy: str | None = None,
    source: str | None = None,
    role: str | None = None,
    kind: str | None = None,
    ref: Annotated[list[str] | None, Query(max_length=1000)] = None,
    since: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 1000,
) -> list[dict[str, Any]]:
    return _stored(
        lambda: store.events(
            strategy=strategy,
            source=source,
            role=role,
            kind=kind,
            refs=ref,
            since=since,
            limit=limit,
        )
    )


@router.get("/strategies", response_model=list[StrategyOut])
def list_strategies(
    store: Annotated[RecordStore, Depends(get_store)],
) -> list[dict[str, Any]]:
    return _stored(lambda: store.strategies())
