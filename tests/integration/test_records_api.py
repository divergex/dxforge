from collections.abc import Iterator
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from dxforge.api.main import create_app
from dxforge.config import settings

server = TestClient(create_app(version="test"))
MESH = "http://127.0.0.1:8080"

_registered: list[str] = []
_used: set[str] = set()


@pytest.fixture(autouse=True)
def _mesh(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    try:
        _ = httpx.get(f"{MESH}/health", timeout=2).raise_for_status()
    except httpx.HTTPError:
        pytest.skip("the mesh is not reachable")
    monkeypatch.setattr(settings, "mesh_url", MESH)
    yield
    while _registered:
        _ = httpx.delete(f"{MESH}/services/{_registered.pop()}", timeout=5)
    while _used:
        client: MongoClient[dict[str, object]] = MongoClient(_used.pop(), serverSelectionTimeoutMS=500)
        try:
            client.drop_database("records")
        except PyMongoError:
            pass
        client.close()


def _register(tenant_id: str, uri: str) -> None:
    answer = httpx.post(
        f"{MESH}/services",
        json={"name": "mongo", "url": uri, "tags": ["mongodb", f"tenant:{UUID(tenant_id)}"]},
        timeout=5,
    )
    _registered.append(answer.json()["uuid"])
    _used.add(uri)


def _tenant(name: str, mongo: str | None = None) -> dict[str, str]:
    created = server.post("/api/v1/tenants", json={"name": name}).json()
    if mongo is not None:
        _register(created["id"], mongo)
    return {"Authorization": f"Bearer {created['api_key']}"}


def _event(**fields: object) -> dict[str, object]:
    return {"role": "strategy", "source": "sma-cross", "kind": "order_sent", "strategy": "sma-cross", **fields}


def test_a_tenant_records_and_reads_its_events(mongo_uri: str) -> None:
    mine = _tenant("records-a", mongo_uri)

    added = server.post(
        "/api/v1/records/events",
        headers=mine,
        json=[
            _event(ref="paper/1", ts="2026-01-01T00:00:01Z", data={"side": "Buy", "quantity": 10}),
            {"role": "broker", "source": "paper", "kind": "fill", "ref": "paper/1", "data": {"price": 5.5}},
        ],
    )
    assert added.status_code == 201 and added.json() == {"added": 2}

    sent = server.get("/api/v1/records/events", headers=mine, params={"strategy": "sma-cross"}).json()
    assert [(e["kind"], e["ref"], e["data"]) for e in sent] == [("order_sent", "paper/1", {"side": "Buy", "quantity": 10})]
    by_ref = server.get("/api/v1/records/events", headers=mine, params={"ref": ["paper/1"]}).json()
    assert [e["kind"] for e in by_ref] == ["order_sent", "fill"]
    assert by_ref[1]["strategy"] is None and by_ref[1]["ts"].startswith("20")  # the server stamps a missing ts
    assert server.get("/api/v1/records/strategies", headers=mine).json() == [
        {"name": "sma-cross", "events": 1, "last_ts": "2026-01-01T00:00:01Z"}
    ]


def test_each_tenant_records_in_the_mongodb_it_runs(mongo_uri: str, other_mongo_uri: str) -> None:
    mine, theirs = _tenant("records-mine", mongo_uri), _tenant("records-theirs", other_mongo_uri)
    _ = server.post("/api/v1/records/events", headers=mine, json=[_event(ref="paper/1")])

    assert server.get("/api/v1/records/events", headers=theirs).json() == []
    assert server.get("/api/v1/records/strategies", headers=theirs).json() == []
    assert len(server.get("/api/v1/records/events", headers=mine).json()) == 1


def test_a_tenant_without_a_mongodb_is_told_to_run_one() -> None:
    response = server.get("/api/v1/records/events", headers=_tenant("records-none"))

    assert response.status_code == 503
    assert "no MongoDB on the mesh" in response.json()["detail"]


def test_without_a_mesh_there_is_nowhere_to_look(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mesh_url", "")

    response = server.get("/api/v1/records/events", headers=_tenant("records-nomesh"))

    assert response.status_code == 503
    assert "no mesh is configured" in response.json()["detail"]


def test_records_need_an_api_key() -> None:
    assert server.get("/api/v1/records/events").status_code == 401
    assert server.post("/api/v1/records/events", json=[_event()]).status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        [],
        [_event(kind="Order-Sent")],
        [_event(role="exchange")],
        [_event(data={"blob": "x" * 70_000})],
        [{"role": "strategy", "kind": "order_sent"}],
    ],
)
def test_malformed_events_are_rejected(body: list[dict[str, object]], mongo_uri: str) -> None:
    response = server.post("/api/v1/records/events", headers=_tenant("records-bad", mongo_uri), json=body)

    assert response.status_code == 422


def test_an_unreachable_mongodb_is_a_503() -> None:
    response = server.get("/api/v1/records/events", headers=_tenant("records-down", "mongodb://127.0.0.1:1"))

    assert response.status_code == 503
    assert "records store is unavailable" in response.json()["detail"]
