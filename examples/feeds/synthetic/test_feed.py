import datetime
import statistics

import dxcore

from feed import EPOCH_ORDINAL, SyntheticFeed


def _feed(**overrides: object) -> SyntheticFeed:
    options: dict[str, object] = {
        "days": 30,
        "spread": 0.0005,
        "quote_levels": 5,
        "symbol": "AAPL",
        "tick_seconds": 0.01,
        "volatility": 0.01,
        "drift_volatility": 0.002,
    }
    options.update(overrides)
    return SyntheticFeed(**options)  # pyright: ignore[reportArgumentType]


def test_history_is_the_same_every_time_for_a_symbol() -> None:
    assert _feed()._bars == _feed()._bars  # pyright: ignore[reportPrivateUsage]


def test_the_stream_continues_from_the_last_historical_close_on_trading_days() -> None:
    feed = _feed()
    last = feed._bars[-1]  # pyright: ignore[reportPrivateUsage]
    feed.start()

    steps = [feed.step() for _ in range(8)]

    assert all(step is not None for step in steps)
    days = [EPOCH_ORDINAL + step[0] for step in steps if step]
    dates = [datetime.date.fromordinal(day) for day in days]
    assert all(day.weekday() < 5 for day in dates) and dates == sorted(set(dates)) and dates[0] > last["date"]
    first = steps[0][1].row(0, named=True) if steps[0] else {}
    assert first["open"] == last["close"]
    assert steps[-1] is not None and (feed.now() or 0) >= steps[-1][0]


def test_the_stream_is_not_the_same_every_run() -> None:
    first, second = _feed(), _feed()
    first.start()
    second.start()

    one = [first.step() for _ in range(5)]
    two = [second.step() for _ in range(5)]

    assert [s[1]["close"][0] for s in one if s] != [s[1]["close"][0] for s in two if s]


def test_the_drift_changes_so_returns_are_not_a_plain_random_walk() -> None:
    feed = _feed(days=2000, volatility=0.0001, drift_volatility=0.002)
    closes = [bar["close"] for bar in feed._bars]  # pyright: ignore[reportPrivateUsage]
    returns = [b / a - 1.0 for a, b in zip(closes, closes[1:])]
    window = [statistics.mean(returns[i : i + 50]) for i in range(0, len(returns) - 50, 50)]

    assert max(window) > 0 > min(window)


def test_a_symbol_that_is_not_streamed_has_a_fixed_history() -> None:
    feed = _feed()

    assert feed._bars_of("MSFT") == feed._bars_of("msft")  # pyright: ignore[reportPrivateUsage]
    assert feed._bars_of("MSFT") != feed._bars_of("AAPL")  # pyright: ignore[reportPrivateUsage]


def test_a_quote_is_stamped_with_the_market_time_of_the_latest_bar() -> None:
    feed = _feed()
    quote = feed.quote(dxcore.Instrument(0, "AAPL", "STK", "SMART", "USD"), 1)

    assert quote is not None
    stamped = datetime.datetime.fromtimestamp(quote["timestamp"], datetime.timezone.utc).date()
    assert stamped == feed._bars[-1]["date"]  # pyright: ignore[reportPrivateUsage]
