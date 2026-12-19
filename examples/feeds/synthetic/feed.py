import hashlib
import math
import random
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime
from typing import TYPE_CHECKING, TypedDict, override

import dxcore
import polars as pl
from settings import load

if TYPE_CHECKING:
    from dxcore.interface import Quote

BAR_SIZE = timedelta(days=1)
EPOCH_ORDINAL = date(1970, 1, 1).toordinal()
DRIFT_PULL = 0.05

# ANCHOR: schema
SCHEMA = {
    "date": pl.Date,
    "open": pl.Float64,
    "high": pl.Float64,
    "low": pl.Float64,
    "close": pl.Float64,
    "volume": pl.Int64,
}
# ANCHOR_END: schema


class Bar(TypedDict):
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


# ANCHOR: walk
class Walk:

    def __init__(self, rng: random.Random, price: float, volatility: float, drift_volatility: float) -> None:
        self.rng = rng
        self.price = price
        self.drift = 0.0
        self.volatility = volatility
        self.drift_volatility = drift_volatility

    def advance(self, day: date) -> Bar:
        self.drift += -DRIFT_PULL * self.drift + self.rng.gauss(0.0, self.drift_volatility)
        open_price = self.price
        shock = self.rng.gauss(0.0, 1.0)
        close = open_price * math.exp(self.drift - 0.5 * self.volatility**2 + self.volatility * shock)
        wick = self.volatility / 3.0
        self.price = close
        return {
            "date": day,
            "open": round(open_price, 4),
            "high": round(max(open_price, close) * (1.0 + self.rng.uniform(0.0, wick)), 4),
            "low": round(min(open_price, close) * (1.0 - self.rng.uniform(0.0, wick)), 4),
            "close": round(close, 4),
            "volume": int(self.rng.uniform(100_000, 5_000_000)),
        }
# ANCHOR_END: walk


class SyntheticFeed(dxcore.TradingInterface):

    def __init__(
        self,
        days: int,
        spread: float,
        quote_levels: int,
        symbol: str,
        tick_seconds: float,
        volatility: float,
        drift_volatility: float,
    ) -> None:
        super().__init__()
        self.days = days
        self.spread = spread
        self.quote_levels = quote_levels
        self.symbol = symbol.strip().upper()
        self.tick_seconds = tick_seconds
        self.volatility = volatility
        self.drift_volatility = drift_volatility
        self._bars, self._walk = self._history(self.symbol)
        self._walk.rng = random.Random()
        self._next = len(self._bars)
        self._changed = threading.Condition()

    def _history(self, symbol: str) -> tuple[list[Bar], Walk]:
        digest = int.from_bytes(hashlib.sha256(symbol.encode("utf-8")).digest()[:8], "little")
        rng = random.Random(digest)
        walk = Walk(rng, round(rng.uniform(20.0, 500.0), 2), self.volatility, self.drift_volatility)
        return [walk.advance(day) for day in _trading_days(self.days)], walk

    # ANCHOR: stream
    def start(self) -> None:
        threading.Thread(target=self._tick, daemon=True).start()

    def _tick(self) -> None:
        while True:
            time.sleep(self.tick_seconds)
            with self._changed:
                self._bars.append(self._walk.advance(_next_day(self._bars[-1]["date"])))
                self._changed.notify_all()

    def _bars_of(self, symbol: str) -> list[Bar]:
        symbol = symbol.strip().upper()
        if symbol != self.symbol:
            return self._history(symbol)[0]
        with self._changed:
            return list(self._bars)

    @override
    def step(self) -> tuple[int, pl.DataFrame] | None:
        with self._changed:
            if not self._changed.wait_for(lambda: self._next < len(self._bars), timeout=max(3 * self.tick_seconds, 3.0)):
                return None
            bar = self._bars[self._next]
            self._next += 1
        return bar["date"].toordinal() - EPOCH_ORDINAL, pl.DataFrame([bar], schema=SCHEMA)

    @override
    def now(self) -> int | None:
        with self._changed:
            return self._bars[-1]["date"].toordinal() - EPOCH_ORDINAL
    # ANCHOR_END: stream

    # ANCHOR: history
    @override
    def market_history(
        self, instrument: dxcore.Instrument, bar_size: timedelta, duration: timedelta
    ) -> pl.DataFrame:
        if bar_size != BAR_SIZE:
            raise ValueError(f"only daily bars are available, not {bar_size}")
        since = date.today() - duration
        return pl.DataFrame([bar for bar in self._bars_of(instrument.symbol) if bar["date"] > since], schema=SCHEMA)

    @override
    def quote(self, instrument: dxcore.Instrument, levels: int) -> "Quote | None":
        if not 1 <= levels <= self.quote_levels:
            return None
        last = self._bars_of(instrument.symbol)[-1]
        close = last["close"]
        return {
            "timestamp": int(datetime.combine(last["date"], dtime.min, timezone.utc).timestamp()),
            "levels": [
                {
                    "bid": round(close * (1.0 - self.spread * depth), 4),
                    "ask": round(close * (1.0 + self.spread * depth), 4),
                }
                for depth in range(1, levels + 1)
            ],
        }
    # ANCHOR_END: history


def _trading_days(count: int) -> list[date]:
    days: list[date] = []
    cursor = date.today()
    while len(days) < count:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor -= timedelta(days=1)
    days.reverse()
    return days


def _next_day(day: date) -> date:
    day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


# ANCHOR: main
def main() -> int:
    cfg = load()
    feed = SyntheticFeed(
        cfg.days, cfg.spread, cfg.quote_levels, cfg.symbol, cfg.tick_seconds, cfg.volatility, cfg.drift_volatility
    )
    feed.start()
    with dxcore.ServiceManager() as manager:
        manager.add(cfg.name, dxcore.TradingService(feed, name=cfg.name), tags=cfg.tags)
        manager.bind(cfg.name, cfg.addr)
        manager.start()
        manager.register_to_mesh(cfg.mesh_url, retry_for=60)
        print(f"[{cfg.name}] serving http://{manager.addr(cfg.name)}, registered on {cfg.mesh_url}", flush=True)
        manager.wait()
    return 0
# ANCHOR_END: main


if __name__ == "__main__":
    sys.exit(main())
