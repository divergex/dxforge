from datetime import date, datetime, time, timedelta, timezone

import dxcore

BAR_SIZE = timedelta(days=1)


class Prices:

    def __init__(self, mesh_url: str, feed: str) -> None:
        self.mesh = dxcore.MeshClient(mesh_url)
        self.feed = feed
        self.live: dict[str, dict[datetime, float]] = {}
        self._proxy: dxcore.TradingProxy | None = None

    def proxy(self) -> dxcore.TradingProxy:
        if self._proxy is None:
            self._proxy = dxcore.TradingProxy(self.mesh.find(self.feed).url)
        return self._proxy

    def sample(self, symbol: str) -> None:
        try:
            quote = self.proxy().quote(_instrument(symbol), 1)
        except RuntimeError:
            self._proxy = None
            raise
        if quote is None:
            return
        level = quote["levels"][0]
        at = datetime.fromtimestamp(quote["timestamp"], timezone.utc)
        self.live.setdefault(symbol, {})[at] = (level["bid"] + level["ask"]) / 2

    def history(self, symbol: str, since: date) -> list[tuple[datetime, float]]:
        try:
            bars = self.proxy().market_history(
                _instrument(symbol), BAR_SIZE, timedelta(days=max(1, (date.today() - since).days + 1))
            )
        except RuntimeError:
            self._proxy = None
            raise
        return [
            (datetime.combine(row["date"], time.min, tzinfo=timezone.utc), float(row["close"]))
            for row in bars.iter_rows(named=True)
        ]

    def live_points(self, symbol: str) -> list[tuple[datetime, float]]:
        return sorted(self.live.get(symbol, {}).items())


def _instrument(symbol: str) -> dxcore.Instrument:
    return dxcore.Instrument(0, symbol, "STK", "SMART", "USD")
