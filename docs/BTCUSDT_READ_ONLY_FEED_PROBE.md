# BTCUSDT Read-only Feed Probe

This temporary worker entry point is intended for explicitly approved, bounded market-data checks.

## Scope and safeguards

- Only Binance Spot BTCUSDT aggregate trades and sequence-checked order-book depth.
- Writes normalized public market data and collector heartbeats to the existing PostgreSQL database.
- Does not collect candles, news, THORChain, stablecoin, or other symbols.
- Does not run strategies, Paper Observer, Risk Runtime, paper execution, or exchange account APIs.
- Does not place or simulate orders.
- Requires `BTC_FEED_PROBE_ENABLED=true` and an explicit PostgreSQL `DATABASE_URL`.
- Duration is capped at 900 seconds (15 minutes); the default is 900 seconds.
- Does not create tables or run migrations; it fails closed if the database schema is not ready.
- On completion or cancellation, both stream tasks are cancelled and the database engine is closed.

## Railway invocation

Configure a temporary service with:

- Start command: `python -m bot.btc_feed_probe`
- `BTC_FEED_PROBE_ENABLED=true`
- `BTC_FEED_PROBE_DURATION_SECONDS=900`
- `DATABASE_URL=${{Postgres.DATABASE_URL}}`
- Restart policy: `NEVER`
- One replica in Amsterdam.

After the run, verify the `aggtrade_btcusdt` and `orderbook_btcusdt` heartbeat rows and the newest aggregate-trade/order-book sample timestamps through the existing read-only API. Stop and delete the temporary worker. Never leave the probe enabled as a permanent service.
