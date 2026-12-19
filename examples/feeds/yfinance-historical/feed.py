import os
import sys
import time
from datetime import date, timedelta
from typing import TYPE_CHECKING

import dxcore
import polars as pl
import yfinance as yf

if TYPE_CHECKING:
    from dxcore.interface import Quote

NAME = os.environ.get("FEED_NAME", "yfinance-historical")
ADDR = os.environ.get("FEED_ADDR", "127.0.0.1:8766")
MESH_URL = os.environ.get("MESH_URL", "http://127.0.0.1:8080").rstrip("/")
TAGS = [tag for tag in os.environ.get("FEED_TAGS", "feed,market-data,daily,yfinance,real-data").split(",") if tag]
BAR_SIZE = timedelta(days=1)
CACHE_SECONDS = 900

SCHEMA = {
    "date": pl.Date,
    "open": pl.Float64,
    "high": pl.Float64,
    "low": pl.Float64,
    "close": pl.Float64,
    "volume": pl.Int64,
}


class YfinanceHistorical(dxcore.TradingInterface):

    def __init__(self) -> None:
        super().__init__()
        self._cache: dict[tuple[str, date], tuple[float, pl.DataFrame]] = {}

    def market_history(
        self, instrument: dxcore.Instrument, bar_size: timedelta, duration: timedelta
    ) -> pl.DataFrame:
        if bar_size != BAR_SIZE:
            raise ValueError(f"only daily bars are available, not {bar_size}")
        return self._bars(instrument.symbol, date.today() - duration)

    def quote(self, instrument: dxcore.Instrument, levels: int) -> "Quote | None":
        if levels != 1:
            return None
        last = self._bars(instrument.symbol, date.today() - timedelta(days=7))["close"][-1]
        return {"timestamp": int(time.time()), "levels": [{"bid": last, "ask": last}]}

    def _bars(self, symbol: str, since: date) -> pl.DataFrame:
        symbol = symbol.strip().upper()
        key = (symbol, since)
        cached = self._cache.get(key)
        if cached is not None and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        history = yf.Ticker(symbol).history(start=since.isoformat(), interval="1d", auto_adjust=True)
        if history.empty:
            raise ValueError(f"no data for {symbol!r}")
        bars = pl.DataFrame(
            [
                {
                    "date": index.date(),
                    "open": round(float(row["Open"]), 4),
                    "high": round(float(row["High"]), 4),
                    "low": round(float(row["Low"]), 4),
                    "close": round(float(row["Close"]), 4),
                    "volume": int(row["Volume"]),
                }
                for index, row in history.iterrows()
            ],
            schema=SCHEMA,
        )
        self._cache[key] = (time.monotonic(), bars)
        return bars


def main() -> int:
    with dxcore.ServiceManager() as manager:
        manager.add(NAME, dxcore.TradingService(YfinanceHistorical(), name=NAME), tags=TAGS)
        manager.bind(NAME, ADDR)
        manager.start()
        manager.register_to_mesh(MESH_URL, retry_for=60)
        print(f"[{NAME}] serving http://{manager.addr(NAME)}, registered on {MESH_URL}", flush=True)
        manager.wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
