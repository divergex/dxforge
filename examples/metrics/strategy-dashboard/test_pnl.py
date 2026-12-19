from typing import Any

import pytest

from datetime import datetime, timezone

from pnl import merge_series, order_rows, pnl_over_time, summary


def _sent(
    order_id: int,
    side: str = "Buy",
    quantity: float = 10.0,
    ts: str = "2026-01-01T00:00:01+00:00",
    bar_date: str | None = None,
) -> dict[str, Any]:
    return {
        "ts": ts,
        "ref": f"paper/{order_id}",
        "data": {
            "broker": "paper",
            "order_id": order_id,
            "symbol": "AAPL",
            "side": side,
            "quantity": quantity,
            "bar_date": bar_date,
        },
    }


def _at(day: int, hour: int = 0) -> datetime:
    return datetime(2026, 3, day, hour, tzinfo=timezone.utc)


def _received(order_id: int, side: str = "Buy", quantity: float = 10.0) -> dict[str, Any]:
    order = {"symbol": "AAPL", "side": side, "quantity": {"Abs": quantity}}
    return {"ts": "2026-01-01T00:00:02+00:00", "ref": f"paper/{order_id}", "kind": "order_received", "data": {"order": order}}


def _fill(order_id: int, price: float, ts: str) -> dict[str, Any]:
    return {"ts": ts, "ref": f"paper/{order_id}", "kind": "fill", "data": {"price": price, "quantity": 10.0}}


def test_each_sent_order_shows_what_the_broker_recorded() -> None:
    sent = [_sent(1), _sent(2), _sent(3), _sent(4), _sent(5, quantity=3.0)]
    broker = [
        _received(1),
        _fill(1, 100.0, "2026-01-01T00:00:03+00:00"),
        _received(2),
        {"ts": "2026-01-01T00:00:04+00:00", "ref": "paper/2", "kind": "order_rejected", "data": {"reason": "no quote"}},
        _received(3),
        _received(5, quantity=4.0),
    ]

    rows = order_rows(sent, broker)

    assert [row.status for row in rows] == ["filled", "rejected", "pending", "unconfirmed", "mismatch"]
    assert rows[0].price == 100.0 and rows[1].note == "no quote"


def test_pnl_is_cash_flow_plus_the_open_position_at_the_mark() -> None:
    rows = order_rows(
        [_sent(1), _sent(2, side="Sell", quantity=4.0)],
        [
            _received(1),
            _fill(1, 100.0, "2026-01-01T00:00:03+00:00"),
            _received(2, side="Sell", quantity=4.0),
            {**_fill(2, 110.0, "2026-01-01T00:00:04+00:00"), "data": {"price": 110.0, "quantity": 4.0}},
        ],
    )

    at_fill = summary(rows)
    marked = summary(rows, {"AAPL": 120.0})

    assert at_fill.cash == -1000.0 + 440.0 and at_fill.positions == {"AAPL": 6.0}
    assert at_fill.pnl == pytest.approx(-560.0 + 6 * 110.0)
    assert marked.pnl == pytest.approx(-560.0 + 6 * 120.0)


def test_pnl_moves_with_every_price_point_not_only_with_fills() -> None:
    rows = order_rows(
        [_sent(1, bar_date="2026-03-02")],
        [_received(1), _fill(1, 100.0, "2026-03-02T00:00:03+00:00")],
    )
    series = {"AAPL": [(_at(1), 90.0), (_at(2), 100.0), (_at(3), 103.0), (_at(4), 98.0)]}

    curve = pnl_over_time(rows, series)

    assert [(at.day, round(value, 2)) for at, value in curve] == [(2, 0.0), (3, 30.0), (4, -20.0)]


def test_a_position_is_closed_by_the_sell_and_stops_following_the_price() -> None:
    rows = order_rows(
        [_sent(1, bar_date="2026-03-02"), _sent(2, side="Sell", bar_date="2026-03-03")],
        [
            _received(1),
            _fill(1, 100.0, "2026-03-02T00:00:03+00:00"),
            _received(2, side="Sell"),
            _fill(2, 105.0, "2026-03-03T00:00:03+00:00"),
        ],
    )
    series = {"AAPL": [(_at(2), 100.0), (_at(3), 105.0), (_at(4), 150.0)]}

    assert [round(value, 2) for _, value in pnl_over_time(rows, series)] == [0.0, 50.0, 50.0]


def test_the_history_only_fills_in_before_the_first_live_point() -> None:
    history = [(_at(1), 1.0), (_at(2), 2.0), (_at(3), 3.0)]
    live = [(_at(3, 12), 3.5), (_at(4), 4.0)]

    assert merge_series(history, live) == [(_at(1), 1.0), (_at(2), 2.0), (_at(3), 3.0), (_at(3, 12), 3.5), (_at(4), 4.0)]
    assert merge_series(history, [(_at(2, 6), 2.5)]) == [(_at(1), 1.0), (_at(2), 2.0), (_at(2, 6), 2.5)]
    assert merge_series(history, []) == history


def test_orders_without_fills_have_no_pnl() -> None:
    rows = order_rows([_sent(1)], [_received(1)])

    assert summary(rows).pnl == 0.0 and pnl_over_time(rows, {"AAPL": [(_at(1), 1.0)]}) == []
