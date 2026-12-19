# yfinance-historical

Daily historical bars from Yahoo Finance, served as a dxcore mesh data source. It has the same
endpoints as the synthetic feed, with real prices.

The feed is a `dxcore.TradingInterface` subclass served with `dxcore.TradingService`.

```bash
pip install -r requirements.txt
dxcore mesh start &            # if no mesh is running
python feed.py
```

```bash
curl -X GET localhost:8766/market_history -H 'content-type: application/json' -d '{
  "instrument": {"contract_id": 0, "symbol": "AAPL", "security_type": "STK", "exchange": "SMART", "currency": "USD"},
  "bar_size": "1 day",
  "duration": "180 days"
}'
```

Endpoints: `market_history` (daily bars; spans must be in days or weeks), `quote` (one level, bid and ask
both the last close, since Yahoo history has no order book), `health`. Results are cached for 15 minutes.

| Variable      | Default                 |
| ------------- | ----------------------- |
| `FEED_NAME`   | `yfinance-historical`   |
| `FEED_ADDR`   | `127.0.0.1:8766`        |
| `FEED_TAGS`   | `feed,market-data,daily,yfinance,real-data` |
| `MESH_URL`    | `http://127.0.0.1:8080` |
