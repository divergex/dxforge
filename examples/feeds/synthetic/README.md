# synthetic

Made-up daily bars, served as a dxcore mesh data source. Each symbol gets a random walk seeded by its
name, so the same symbol always gives the same series. It is not market data: use it to check that a
pipeline works, not to judge a strategy.

The feed is a `dxcore.TradingInterface` subclass served with `dxcore.TradingService`.

```bash
pip install -r requirements.txt
dxcore mesh start &            # if no mesh is running
python feed.py
```

```bash
curl -X GET localhost:8765/market_history -H 'content-type: application/json' -d '{
  "instrument": {"contract_id": 0, "symbol": "AAPL", "security_type": "STK", "exchange": "SMART", "currency": "USD"},
  "bar_size": "1 day",
  "duration": "30 days"
}'
```

Endpoints: `market_history` (daily bars; spans must be in days or weeks), `quote` (up to `quote_levels` bid/ask
levels around the last close), `health`. API docs are at `/docs`. In dxforge, the command is `python feed.py` and the
health URL is `http://127.0.0.1:8765/health`.

## Settings

The feed reads its settings through `settings.py`, which `forge settings codegen --check` generated from the
`[settings.*]` tables in `forge.toml`. Each one is a flag, else a `<NAME>` environment variable, else its default
(`python feed.py --help` lists them):

| Setting         | Default                           |
| --------------- | --------------------------------- |
| `name`          | `synthetic`                       |
| `addr`          | `127.0.0.1:8765`                  |
| `mesh_url`      | `http://127.0.0.1:8080`           |
| `tags`          | `feed,market-data,daily,synthetic` |
| `days`          | `756`                             |
| `spread`        | `0.0005`                          |
| `quote_levels`  | `5`                               |

After editing a setting in `forge.toml`, run `forge settings codegen`. `python settings.py --check` verifies the
file, `load()` does the same when the manifest is next to it, and `forge push` refuses to upload a stale one.
The health URL in `forge.toml` has to match `addr` if you change the port.
