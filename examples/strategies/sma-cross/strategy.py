import sys
from datetime import date, timedelta

import dxcore
import polars as pl
from records import Records
from settings import load

BAR_SIZE = timedelta(days=1)
EPOCH_ORDINAL = date(1970, 1, 1).toordinal()


# ANCHOR: sma
class SmaCross:

    def __init__(self, fast: int, slow: int, shares: float) -> None:
        self.fast = fast
        self.slow = slow
        self.shares = shares

    def on_step(
        self, date: int, step: pl.DataFrame, history: pl.DataFrame, state: dict[str, object]
    ) -> dxcore.Signal | None:
        closes = step["close"]
        if history.width:
            closes = pl.concat([history["close"], closes])
        if len(closes) < self.slow:
            return None
        fast = float(closes.tail(self.fast).mean())  # pyright: ignore[reportArgumentType]
        slow = float(closes.tail(self.slow).mean())  # pyright: ignore[reportArgumentType]
        long = bool(state.get("long", False))
        if fast > slow and not long:
            state["long"] = True
            return dxcore.Signal(shares=self.shares)
        if fast < slow and long:
            state["long"] = False
            return dxcore.Signal(shares=0.0)
        return None
# ANCHOR_END: sma


def shares(quantity: dxcore.OrderQuantity) -> float:
    if isinstance(quantity, (dxcore.OrderQuantity.Abs, dxcore.OrderQuantity.Pct)):
        return quantity._0
    raise TypeError(f"unknown order quantity {quantity!r}")


def describe(order: dxcore.Order) -> dict[str, object]:
    return {
        "bar_date": date.fromordinal(EPOCH_ORDINAL + order.date).isoformat() if order.date is not None else None,
        "symbol": order.symbol,
        "side": str(order.side).removeprefix("Side."),
        "quantity": shares(order.quantity),
        "order_type": str(order.order_type).removeprefix("OrderType."),
    }


def main() -> int:
    cfg = load()
    records = Records(cfg.records_url, cfg.records_key.reveal(), role="strategy", source=cfg.name)
    # ANCHOR: find
    mesh = dxcore.MeshClient(cfg.mesh_url)
    feed = dxcore.TradingProxy(mesh.find(cfg.feed).url)
    broker = dxcore.TradingProxy(mesh.find(cfg.broker).url)
    # ANCHOR_END: find

    records.send(
        [
            records.event(
                "listening",
                strategy=cfg.name,
                data={"feed": cfg.feed, "symbol": cfg.symbol, "fast": cfg.fast, "slow": cfg.slow},
            )
        ]
    )
    print(f"[{cfg.name}] listening to {cfg.feed} for {cfg.symbol}", flush=True)

    # ANCHOR: listen
    executor = dxcore.AsyncExecutor(dxcore.BaseOrderEngine(cfg.symbol), SmaCross(cfg.fast, cfg.slow, cfg.shares))
    for order in executor.run(feed.listen(), dxcore.DailyView("date")):
        order_id = broker.submit_order(order)
    # ANCHOR_END: listen
        records.send(
            [
                records.event(
                    "order_sent",
                    strategy=cfg.name,
                    ref=f"{cfg.broker}/{order_id}",
                    data={"broker": cfg.broker, "order_id": order_id, **describe(order)},
                )
            ]
        )
        print(f"[{cfg.name}] sent {order_id} to {cfg.broker}: {order}", flush=True)
    print(f"[{cfg.name}] the feed stopped streaming", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
