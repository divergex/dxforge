# Examples

Projects that show how to build services on [dxforge](..): a feed, a broker, a strategy and a dashboard that run
together on the dxcore mesh. Each directory is a dxforge project with its own `forge.toml`; the
[guide](../docs) walks through them, and [`inbuilt/`](../inbuilt) holds ready-made services such as MongoDB.

## Make

```bash
make zip-synthetic                # one source, as dist/synthetic.zip
make run-synthetic                # run one source locally
```

A source is a directory with its own `Makefile` providing `run` and `zip` (`zip` writes `<directory>.zip`).
To add one, create the directory and list it in `SOURCES` in the `Makefile` here.

## Feeds

Long-running data sources that register themselves on the dxcore mesh.

| Directory | What it does |
| --- | --- |
| [`feeds/synthetic`](feeds/synthetic) | Made-up bars, streamed live with a Brownian walk whose drift changes. No network needed. |
| [`feeds/yfinance-historical`](feeds/yfinance-historical) | Daily bars from Yahoo Finance. |

Each feed directory has a `Makefile` with `run` and `zip`. Create the function with the command in its README
and a health URL, and leave the hard timeout empty.

## Brokers

| Directory | What it does |
| --- | --- |
| [`brokers/paper`](brokers/paper) | Paper broker: takes orders and fills market orders at the feed's quote. |

## Metrics

| Directory | What it does |
| --- | --- |
| [`metrics/strategy-dashboard`](metrics/strategy-dashboard) | Streamlit dashboard: orders sent and running P&L per strategy, from the tenant's records. |

## Strategies

| Path | What it does |
| --- | --- |
| [`strategies/sma-cross`](strategies/sma-cross) | SMA crossover that listens to a feed and sends orders to a broker, both found on the mesh. |

`feeds/synthetic`, `brokers/paper` and `strategies/sma-cross` are dxforge projects (each has a `forge.toml` and a
generated `settings.py`) and run together: see [`strategies/sma-cross`](strategies/sma-cross).
