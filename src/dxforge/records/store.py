from datetime import datetime
from typing import Any, cast
from uuid import UUID

import httpx
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.errors import CollectionInvalid

from dxforge.config import settings

DATABASE = "records"
COLLECTION = "events"

Event = dict[str, Any]


class RecordsUnavailable(Exception):
    pass


class RecordStore:
    def __init__(self, client: "MongoClient[Event]") -> None:
        self._client = client
        self._ready = False

    def _events(self) -> "Collection[Event]":
        database = self._client[DATABASE]
        if not self._ready:
            if COLLECTION not in database.list_collection_names():
                try:
                    _ = database.create_collection(
                        COLLECTION, timeseries={"timeField": "ts", "metaField": "meta"}
                    )
                except CollectionInvalid:
                    pass
            _ = database[COLLECTION].create_index([("ref", ASCENDING)])
            self._ready = True
        return database[COLLECTION]

    def close(self) -> None:
        self._client.close()

    def append(self, events: list[Event]) -> int:
        documents = [
            {
                "ts": event["ts"],
                "meta": {
                    "role": event["role"],
                    "source": event["source"],
                    "strategy": event.get("strategy"),
                    "kind": event["kind"],
                },
                "ref": event.get("ref"),
                "data": event.get("data", {}),
            }
            for event in events
        ]
        _ = self._events().insert_many(documents)
        return len(documents)

    def events(
        self,
        *,
        strategy: str | None = None,
        source: str | None = None,
        role: str | None = None,
        kind: str | None = None,
        refs: list[str] | None = None,
        since: datetime | None = None,
        limit: int = 1000,
    ) -> list[Event]:
        query: dict[str, Any] = {}
        for field, value in (("strategy", strategy), ("source", source), ("role", role), ("kind", kind)):
            if value is not None:
                query[f"meta.{field}"] = value
        if refs:
            query["ref"] = {"$in": refs}
        if since is not None:
            query["ts"] = {"$gte": since}
        found = self._events().find(query).sort("ts", DESCENDING).limit(limit)
        return [_event(document) for document in reversed(list(found))]

    def strategies(self) -> list[Event]:
        pipeline: list[Event] = [
            {"$match": {"meta.strategy": {"$ne": None}}},
            {
                "$group": {
                    "_id": "$meta.strategy",
                    "events": {"$sum": 1},
                    "last_ts": {"$max": "$ts"},
                }
            },
            {"$sort": {"_id": 1}},
        ]
        return [
            {"name": row["_id"], "events": row["events"], "last_ts": row["last_ts"]}
            for row in self._events().aggregate(pipeline)
        ]


def _event(document: Event) -> Event:
    meta = cast(Event, document["meta"])
    return {
        "ts": document["ts"],
        "role": meta["role"],
        "source": meta["source"],
        "kind": meta["kind"],
        "strategy": meta.get("strategy"),
        "ref": document.get("ref"),
        "data": document.get("data", {}),
    }


_stores: dict[UUID, tuple[str, RecordStore]] = {}


def _discover(tenant_id: UUID) -> str:
    if not settings.mesh_url:
        raise RecordsUnavailable("no mesh is configured, so the tenant's MongoDB cannot be found")
    try:
        answer = httpx.get(
            f"{settings.mesh_url.rstrip('/')}/discover",
            params=[("tag", "mongodb"), ("tag", f"tenant:{tenant_id}")],
            timeout=3,
        )
        _ = answer.raise_for_status()
        found = cast("list[dict[str, str]]", answer.json())
    except httpx.HTTPError as error:
        raise RecordsUnavailable(f"the mesh is unavailable: {error}") from error
    if not found:
        raise RecordsUnavailable("this tenant has no MongoDB on the mesh; run the inbuilt mongo project")
    return found[0]["url"]


def tenant_store(tenant_id: UUID) -> RecordStore:
    uri = _discover(tenant_id)
    known = _stores.get(tenant_id)
    if known is not None and known[0] == uri:
        return known[1]
    if known is not None:
        known[1].close()
    client: MongoClient[Event] = MongoClient(uri, tz_aware=True, serverSelectionTimeoutMS=3000)
    store = RecordStore(client)
    _stores[tenant_id] = (uri, store)
    return store
