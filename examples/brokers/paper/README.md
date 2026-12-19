# paper

A paper broker for the dxcore mesh. It is a `dxcore.TradingInterface` subclass served with
`dxcore.TradingService`, so it exposes `POST /submit_order`, `GET /orders` and `GET /executions` (API docs at `/docs`).
Market orders are filled at the best bid (sells) or ask (buys) of a quote it asks the feed for through the mesh;
limit and stop orders stay pending, and percentage sizes are rejected. Orders live in memory, and each order, fill and rejection is also recorded in the tenant's event store in the
dxforge API (`records_url`, with the tenant API key in `records_key`) before the broker keeps it.

```bash
pip install -r requirements.txt
dxcore mesh start &            # if no mesh is running
python broker.py               # needs the synthetic feed on the mesh to price orders
```

## Settings

`settings.py` was generated from the `[settings.*]` tables in `forge.toml` (`forge settings codegen --check`). Each
setting is a flag, else a `<NAME>` environment variable, else its default; `python broker.py --help` lists them.

| Setting    | Default                  |
| ---------- | ------------------------ |
| `name`     | `paper-broker`           |
| `addr`     | `127.0.0.1:8770`         |
| `mesh_url` | `http://127.0.0.1:8080`  |
| `tags`     | `broker,paper`           |
| `feed`     | `synthetic`              |
| `records_url` | `http://127.0.0.1:8000` |
| `records_key` | secret, required      |

The health URL in `forge.toml` has to match `addr` if you change the port.
