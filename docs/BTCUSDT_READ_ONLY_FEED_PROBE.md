# BTCUSDT Read-only Feed Probe

This temporary worker entry point is intended for explicitly approved, bounded market-data checks. The extended 60-minute mode is opt-in and must receive separate approval before Railway execution.

## Scope and safeguards

- Only Binance Spot BTCUSDT aggregate trades, sequence-checked order-book depth, and one-minute candles.
- Writes normalized public market data and collector heartbeats to the existing PostgreSQL database.
- Does not collect news, THORChain, stablecoin, or other symbols.
- Does not run strategies, Paper Observer, Risk Runtime, paper execution, or exchange account APIs.
- Does not place or simulate orders.
- Requires `BTC_FEED_PROBE_ENABLED=true` and an explicit PostgreSQL `DATABASE_URL`.
- Duration is capped at 3,600 seconds (60 minutes); the default is 3,600 seconds.
- The probe retains the normal 15-second order-book sampling cadence. A 3,600-second run fills up to the API's 240-sample history window, spanning about 3,585 seconds and meeting the unchanged qualification.
- BTCUSDT one-minute candles are refreshed every 15 seconds using only the existing Binance kline client.
- Does not create tables or run migrations; it fails closed if the database schema is not ready.
- On completion or cancellation, all three collector tasks are cancelled and the database engine is closed.

## Railway invocation

Configure a temporary service with:

- Start command: `python -m bot.btc_feed_probe`
- `BTC_FEED_PROBE_ENABLED=true`
- `BTC_FEED_PROBE_DURATION_SECONDS=3600`
- `DATABASE_URL=${{Postgres.DATABASE_URL}}`
- Restart policy: `NEVER`
- One replica in Amsterdam.

After the run, verify the `aggtrade_btcusdt` and `orderbook_btcusdt` heartbeat rows, fresh BTCUSDT candle age, and at least 200 strictly increasing order-book samples spanning at least 2,700 seconds through the existing read-only API. Stop and delete the temporary worker. Never leave the probe enabled as a permanent service.
