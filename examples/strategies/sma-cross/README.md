# sma-cross

A moving-average crossover that runs end to end on dxforge and the dxcore mesh. It finds the market-data feed and the
broker by name on the mesh (`dxcore.MeshClient`), reads daily bars from the feed (`dxcore.TradingProxy`), runs the
strategy through `dxcore.Executor` with a `BaseOrderEngine`, and sends the orders it produced to the broker.

It holds `shares` while the fast average is above the slow one and is flat otherwise. The run replays the whole
window, so it sends only the newest `max_orders` of the orders produced; a live strategy would send just the latest.

```bash
python ../../feeds/synthetic/feed.py &    # a feed named "synthetic" on the mesh
python ../../brokers/paper/broker.py &    # a broker named "paper-broker"
python strategy.py
```

The strategy also records what it reads (`bars_read`) and sends (`order_sent`, filed under `name`) in the tenant's
event store in the dxforge API, and [`metrics/strategy-dashboard`](../../metrics/strategy-dashboard) shows them.

## On dxforge

Each of the three directories is a dxforge project made with the CLI (`forge init`, `forge settings codegen --check`,
`forge push`, `forge deploy`). Run the feed and the broker (services) first, then the strategy (a job).

## Settings

| Setting        | Default                 |
| -------------- | ----------------------- |
| `mesh_url`     | `http://127.0.0.1:8080` |
| `feed`         | `synthetic`             |
| `broker`       | `paper-broker`          |
| `symbol`       | `AAPL`                  |
| `history_days` | `365`                   |
| `fast`         | `5`                     |
| `slow`         | `20`                    |
| `shares`       | `10.0`                  |
| `max_orders`   | `3`                     |
| `name`         | `sma-cross`             |
| `records_url`  | `http://127.0.0.1:8000` |
| `records_key`  | secret, required        |

Each is a flag, else a `<NAME>` environment variable, else its default; `python strategy.py --help` lists them.
