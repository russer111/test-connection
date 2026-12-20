# Architecture

## Data flow
Adapters -> normalized market events -> storage/cache -> scanners/strategies -> opportunity proposal -> risk gate -> paper broker -> ledger -> alerts/dashboard.

The strategy layer must never call an exchange or sign a blockchain transaction directly.

## Core contracts
- MarketDataProvider: fetch snapshots and stream updates.
- MarketEvent: timestamped, normalized observation with source and quality metadata.
- Strategy: consumes observations and emits zero or more TradeProposal objects.
- RiskManager: validates freshness, liquidity, spread, estimated fees/slippage, exposure and loss limits.
- Broker: paper implementation first; live implementation is out of scope until separate security and operational review.
- Notifier: Telegram/web delivery; notification failures must not stop market-data ingestion.

## Strategy modules
- thorchain_accumulator: DCA/threshold-based BTC accumulation; use THORNode quotes for executable estimates and Midgard for analytics/history.
- volatility_scanner: rank tokens by realized volatility, volume acceleration, spread, depth and abnormal returns; avoid ranking on price change alone.
- scalping: later module; requires low-latency order-book data, realistic maker/taker fees, queue/fill modelling and strict exposure caps.
- arbitrage: later module; compare executable bid/ask or route quotes, not last-traded prices. Include fees, gas, slippage, bridge/settlement time, inventory and failure risk.

## Persistence
Start with SQLite for local development. Move to PostgreSQL for multi-user/production. Redis is optional for ephemeral state and distributed locks.

Paper-ledger storage precision, accounting-version replay, booked-notional rounding, and migration safeguards are specified in [Paper Ledger Accounting and Precision](PAPER_LEDGER_ACCOUNTING_AND_PRECISION.md).\n\nThe immutable risk-to-paper-fill intent binding, canonical SHA-256 payload, transactional ledger checks, and reconciliation rules are specified in [Paper Intent Authorization and Ledger Binding](PAPER_INTENT_AUTHORIZATION.md).

## Runtime
One process is sufficient for the first read-only prototype. Separate ingestion, strategy workers and API only when measured load requires it. Use UTC timestamps everywhere.

## Reliability
- bounded retries with exponential backoff and jitter; respect HTTP 429/503 and provider limits
- WebSocket reconnect, heartbeat, sequence-gap detection and snapshot resync
- reject stale/out-of-order observations
- idempotent event handling and unique proposal IDs
- structured logs, health checks and graceful shutdown
- secrets via environment variables; read-only keys by default
