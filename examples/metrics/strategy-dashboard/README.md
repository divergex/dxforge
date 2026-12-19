# strategy-dashboard

A Streamlit dashboard for the strategies that record to the tenant's event store in the dxforge API. Pick a strategy
in the sidebar to see the orders it sent, what the broker recorded about each one, and its running P&L. The view
refreshes every `refresh_seconds`.

- **Orders sent.** Each row is an `order_sent` event from the strategy, matched by `ref` (`<broker>/<order id>`) to the
  broker's own events. The status is `filled`, `rejected` or `pending` as the broker recorded it, `unconfirmed` when
  the broker recorded nothing for the order, and `mismatch` when it recorded a different order.
- **Running P&L.** Cash flow of the filled orders plus the open position, marked at the last close the strategy read
  (its `bars_read` event). The chart shows the P&L after each fill, with open positions at the last fill price.

```bash
pip install -r requirements.txt
RECORDS_KEY=<tenant API key> streamlit run dashboard.py
```

## Settings

`settings.py` is generated from `forge.toml` (`forge settings codegen --check`).

| Setting           | Default                 |
| ----------------- | ----------------------- |
| `records_url`     | `http://127.0.0.1:8000` |
| `records_key`     | secret, required        |
| `refresh_seconds` | `5`                     |

`records_key` is the tenant API key. A secret has no flag: set `RECORDS_KEY`, or
`RECORDS_KEY_FILE` to a file that holds it.

`python -m pytest test_pnl.py` checks the order matching and the P&L arithmetic.
