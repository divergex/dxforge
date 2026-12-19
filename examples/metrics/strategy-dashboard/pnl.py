from dataclasses import dataclass
from bisect import bisect_right
from datetime import date, datetime, time, timezone
from typing import Any

Event = dict[str, Any]


@dataclass(frozen=True)
class OrderRow:
    sent_at: datetime
    ref: str
    broker: str
    symbol: str
    side: str
    quantity: float
    status: str
    price: float | None
    filled_at: datetime | None
    note: str | None
    bar_date: date | None


@dataclass(frozen=True)
class Summary:
    pnl: float
    cash: float
    positions: dict[str, float]
    marks: dict[str, float]


def when(timestamp: str) -> datetime:
    return datetime.fromisoformat(timestamp)


def _received_matches(sent: Event, received: Event) -> bool:
    order = received["data"].get("order", {})
    quantity = order.get("quantity", {})
    return (
        order.get("symbol") == sent["data"]["symbol"]
        and order.get("side") == sent["data"]["side"]
        and quantity.get("Abs") == sent["data"]["quantity"]
    )


def order_rows(sent: list[Event], broker_events: list[Event]) -> list[OrderRow]:
    by_ref: dict[str, dict[str, Event]] = {}
    for event in broker_events:
        by_ref.setdefault(event["ref"], {})[event["kind"]] = event
    rows: list[OrderRow] = []
    for event in sorted(sent, key=lambda event: event["ts"]):
        data = event["data"]
        seen = by_ref.get(event["ref"], {})
        status, price, filled_at, note = "unconfirmed", None, None, None
        received = seen.get("order_received")
        if received is not None and not _received_matches(event, received):
            status, note = "mismatch", "the broker recorded a different order"
        elif "fill" in seen:
            status, price, filled_at = "filled", float(seen["fill"]["data"]["price"]), when(seen["fill"]["ts"])
        elif "order_rejected" in seen:
            status, note = "rejected", str(seen["order_rejected"]["data"].get("reason"))
        elif received is not None:
            status = "pending"
        rows.append(
            OrderRow(
                sent_at=when(event["ts"]),
                ref=event["ref"],
                broker=data["broker"],
                symbol=data["symbol"],
                side=data["side"],
                quantity=float(data["quantity"]),
                status=status,
                price=price,
                filled_at=filled_at,
                note=note,
                bar_date=date.fromisoformat(data["bar_date"]) if data.get("bar_date") else None,
            )
        )
    return rows


def _fills(rows: list[OrderRow]) -> list[OrderRow]:
    return sorted(
        (row for row in rows if row.status == "filled" and row.filled_at is not None and row.price is not None),
        key=lambda row: row.filled_at or row.sent_at,
    )


def _signed(row: OrderRow) -> float:
    return row.quantity if row.side == "Buy" else -row.quantity


def summary(rows: list[OrderRow], marks: dict[str, float] | None = None) -> Summary:
    cash = 0.0
    positions: dict[str, float] = {}
    last_fill: dict[str, float] = {}
    for row in _fills(rows):
        price = row.price or 0.0
        cash -= _signed(row) * price
        positions[row.symbol] = positions.get(row.symbol, 0.0) + _signed(row)
        last_fill[row.symbol] = price
    prices = {**last_fill, **(marks or {})}
    open_value = sum(quantity * prices[symbol] for symbol, quantity in positions.items())
    return Summary(pnl=cash + open_value, cash=cash, positions=positions, marks=prices)


def merge_series(
    history: list[tuple[datetime, float]], live: list[tuple[datetime, float]]
) -> list[tuple[datetime, float]]:
    live = sorted(live)
    first = live[0][0] if live else None
    return [point for point in sorted(history) if first is None or point[0] < first] + live


def _effective(row: OrderRow) -> datetime:
    day = row.bar_date
    return datetime.combine(day, time.min, tzinfo=timezone.utc) if day is not None else (row.filled_at or row.sent_at)


def pnl_over_time(
    rows: list[OrderRow], series: dict[str, list[tuple[datetime, float]]]
) -> list[tuple[datetime, float]]:
    fills = sorted(_fills(rows), key=_effective)
    if not fills:
        return []
    start = _effective(fills[0])
    times = sorted({at for points in series.values() for at, _ in points if at >= start})
    stamps = {symbol: [at for at, _ in points] for symbol, points in series.items()}
    curve: list[tuple[datetime, float]] = []
    cash = 0.0
    positions: dict[str, float] = {}
    applied = 0
    for at in times:
        while applied < len(fills) and _effective(fills[applied]) <= at:
            row = fills[applied]
            cash -= _signed(row) * (row.price or 0.0)
            positions[row.symbol] = positions.get(row.symbol, 0.0) + _signed(row)
            applied += 1
        value = 0.0
        for symbol, quantity in positions.items():
            known = bisect_right(stamps.get(symbol, []), at)
            if known:
                value += quantity * series[symbol][known - 1][1]
        curve.append((at, cash + value))
    return curve
