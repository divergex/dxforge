from datetime import datetime

import pandas as pd
import requests
import streamlit as st
from pnl import Event, OrderRow, merge_series, order_rows, pnl_over_time, summary
from prices import Prices
from settings import Settings, load

st.set_page_config(page_title="Strategy dashboard", layout="wide")


@st.cache_resource
def settings() -> Settings:
    return load()


@st.cache_resource
def prices() -> Prices:
    cfg = settings()
    return Prices(cfg.mesh_url, cfg.feed)


def records(path: str, **params: str | int | list[str]) -> list[Event]:
    cfg = settings()
    response = requests.get(
        f"{cfg.records_url.rstrip('/')}/api/v1/records{path}",
        headers={"Authorization": f"Bearer {cfg.records_key.reveal()}"},
        params=params,
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def events_for(refs: list[str]) -> list[Event]:
    found: list[Event] = []
    for start in range(0, len(refs), 500):
        found += records("/events", ref=refs[start : start + 500], limit=5000)
    return found


def table(rows: list[OrderRow]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "sent": row.sent_at,
                "broker": row.broker,
                "order": row.ref,
                "symbol": row.symbol,
                "side": row.side,
                "quantity": row.quantity,
                "status": row.status,
                "fill price": row.price,
                "note": row.note,
            }
            for row in reversed(rows)
        ]
    )


@st.fragment(run_every=settings().refresh_seconds)
def view(strategy: str) -> None:
    try:
        started = records("/events", strategy=strategy, kind="listening", limit=1)
        since = {"since": str(started[-1]["ts"])} if started else {}
        sent = records("/events", strategy=strategy, kind="order_sent", limit=5000, **since)
        broker_events = events_for([str(event["ref"]) for event in sent if event["ref"]])
    except requests.RequestException as error:
        st.error(f"Could not read the records: {error}")
        return

    rows = order_rows(sent, broker_events)
    series: dict[str, list[tuple[datetime, float]]] = {}
    try:
        for symbol in sorted({row.symbol for row in rows}):
            earliest = min((row.bar_date for row in rows if row.symbol == symbol and row.bar_date), default=None)
            prices().sample(symbol)
            history = prices().history(symbol, earliest) if earliest else []
            series[symbol] = merge_series(history, prices().live_points(symbol))
    except RuntimeError as error:
        st.warning(f"No prices from {settings().feed}, so the P&L only moves with fills: {error}")
    marks = {symbol: points[-1][1] for symbol, points in series.items() if points}
    result = summary(rows, marks)
    curve = pnl_over_time(rows, series)

    pnl, position, orders, unconfirmed = st.columns(4)
    _ = pnl.metric("Running P&L", f"{result.pnl:,.2f}")
    _ = position.metric("Position", ", ".join(f"{q:g} {s}" for s, q in result.positions.items()) or "flat")
    _ = orders.metric("Orders sent", len(rows))
    _ = unconfirmed.metric(
        "Not confirmed by the broker", sum(row.status in ("unconfirmed", "mismatch") for row in rows)
    )

    st.subheader("Running P&L")
    if curve:
        st.line_chart(pd.DataFrame({"P&L": [value for _, value in curve]}, index=pd.DatetimeIndex([at for at, _ in curve], name="market time")))
    else:
        st.caption("No fills with prices yet.")
    st.subheader("Orders sent")
    st.dataframe(table(rows), width="stretch", hide_index=True)
    if marks:
        st.caption(f"Marked at the latest quote from {settings().feed}; earlier points come from its history.")
    if started:
        st.caption(f"Orders since the strategy last started, {started[-1]['ts']}.")


st.title("Strategy dashboard")
try:
    strategies = records("/strategies")
except requests.HTTPError as error:
    st.error(
        "The records API refused the key."
        if error.response is not None and error.response.status_code == 401
        else f"Records API error: {error}"
    )
    st.stop()
except requests.RequestException as error:
    st.error(f"Cannot reach the records API at {settings().records_url}: {error}")
    st.stop()

if not strategies:
    st.info("No strategy has recorded anything yet.")
    st.stop()

names = [str(strategy["name"]) for strategy in strategies]
chosen = st.sidebar.selectbox("Strategy", names)
view(chosen)
