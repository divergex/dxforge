from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from pymongo import MongoClient

from dxforge.records.store import RecordStore

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def store(mongo_uri: str) -> Iterator[RecordStore]:
    client: MongoClient[dict[str, Any]] = MongoClient(mongo_uri, tz_aware=True, serverSelectionTimeoutMS=3000)
    yield RecordStore(client)
    client.drop_database("records")
    client.close()


def _event(seconds: int, **fields: object) -> dict[str, object]:
    return {"ts": T0 + timedelta(seconds=seconds), "role": "strategy", "source": "sma", "kind": "order_sent", **fields}


def test_events_come_back_oldest_first_and_filtered(store: RecordStore) -> None:
    _ = store.append(
        [
            _event(2, strategy="sma", ref="paper/2", data={"n": 2}),
            _event(1, strategy="sma", ref="paper/1", data={"n": 1}),
            _event(3, strategy="other", ref="paper/3"),
            _event(4, role="broker", source="paper", kind="fill", ref="paper/1", data={"price": 5.0}),
        ],
    )

    sma = store.events(strategy="sma")
    assert [event["ref"] for event in sma] == ["paper/1", "paper/2"]
    assert sma[0]["data"] == {"n": 1} and sma[0]["role"] == "strategy" and sma[0]["strategy"] == "sma"
    assert [e["kind"] for e in store.events(kind="fill")] == ["fill"]
    assert [e["kind"] for e in store.events(refs=["paper/1"])] == ["order_sent", "fill"]
    assert len(store.events(since=T0 + timedelta(seconds=3))) == 2


def test_the_limit_keeps_the_newest_events(store: RecordStore) -> None:
    _ = store.append([_event(second, strategy="sma", ref=f"p/{second}") for second in range(5)])

    assert [event["ref"] for event in store.events(limit=2)] == ["p/3", "p/4"]


def test_strategies_are_listed_with_counts_and_last_event(store: RecordStore) -> None:
    _ = store.append(
        [
            _event(1, strategy="b"),
            _event(5, strategy="a"),
            _event(2, strategy="a"),
            _event(3, role="broker", source="paper", kind="fill"),
        ],
    )

    assert store.strategies() == [
        {"name": "a", "events": 2, "last_ts": T0 + timedelta(seconds=5)},
        {"name": "b", "events": 1, "last_ts": T0 + timedelta(seconds=1)},
    ]
