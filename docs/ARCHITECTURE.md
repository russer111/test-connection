# Architecture

## Data flow
Adapters -> normalized market events -> storage/cache -> scanners/strategies -> opportunity proposal -> risk gate -> paper broker -> ledger -> alerts/dashboard.

The strategy layer must never call an exchange or sign a blockchain transaction directly.

## Project-wide economic objective and currency boundaries
The platform's overall objective is risk-controlled growth of the initial capital through researched opportunities across assets, pairs, venues and quote currencies. BTC accumulation is the dedicated objective of thorchain_accumulator only; it is not a global mandate. Other strategies may operate in USDC, USDT or another approved native quote asset and must be evaluated in that asset. The platform may research temporary rotation between BTC and stablecoins (or back) when the complete cost/risk analysis supports it; no automatic conversion or return to BTC is assumed. See [Capital Growth and Multi-Currency Trading Objective](CAPITAL_GROWTH_AND_MULTI_CURRENCY_TRADING_OBJECTIVE.md).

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

Every non-THORChain strategy declares its own instruments, quote/settlement currency, accounting rules and risk sleeve. Shared portfolio reporting may show USD/BTC equivalents, but these are valuation views and do not force conversion or replace native-currency P&L.

## Persistence
Start with SQLite for local development. Move to PostgreSQL for multi-user/production. Redis is optional for ephemeral state and distributed locks.

Market-data research storage keeps immutable source-version lineage, raw spot observations, and a request-attempt journal that records successes, partial responses, errors, timeouts, gaps, reconnects, and empty successes. Attempt idempotency keys are bound to a canonical content hash; reusing a caller-supplied key with changed attempt content is rejected. Collection-health aggregates expose bounded sample sizes and must not be interpreted as complete historical totals.

Paper-ledger storage precision, accounting-version replay, booked-notional rounding, and migration safeguards are specified in [Paper Ledger Accounting and Precision](PAPER_LEDGER_ACCOUNTING_AND_PRECISION.md).

The immutable risk-to-paper-fill intent binding, canonical SHA-256 payload, transactional ledger checks, and reconciliation rules are specified in [Paper Intent Authorization and Ledger Binding](PAPER_INTENT_AUTHORIZATION.md).

## Runtime
One process is sufficient for the first read-only prototype. Separate ingestion, strategy workers and API only when measured load requires it. Use UTC timestamps everywhere.

### BTC paper valuation worker
`bot.paper_btc_valuation_scheduler` provides an opt-in, sequential worker that periodically calls the BTC paper valuation collector. It reads persisted spot observations, requires the configured independent-source quorum, and appends a valuation snapshot only when the evidence is complete. It does not create trade proposals, submit orders, sign transactions, or enable live execution. The worker is disabled by default and is a callable runtime component; adding it to an application process requires explicit startup wiring and operational monitoring.

Configuration is supplied through environment variables:
- `PAPER_BTC_VALUATION_ENABLED` (`false` by default)
- `PAPER_BTC_VALUATION_STRATEGY_ID`
- `PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS` (JSON array of registered, approved source IDs)
- `PAPER_BTC_VALUATION_INTERVAL_SECONDS` (60–86400; default 300)
- `PAPER_BTC_VALUATION_MAX_QUOTE_AGE_SECONDS` (15–600; default 180)
- `PAPER_BTC_VALUATION_REQUIRED_SOURCES` (2 through the approved source count; default 3)
- `PAPER_BTC_VALUATION_MAX_DEVIATION_BPS` (positive decimal up to 10000; default 50)

Invalid enabled settings fail closed. Keep the worker disabled until source IDs, their lineage, runtime startup, monitoring, and persistence behavior have been reviewed in the target environment.


### BTC paper observer
`bot.paper_btc_observer` is a separate observer path for BTC-base paper portfolios. It starts only after ledger reconciliation, rejects non-BTC portfolios, and obtains marks exclusively through the BTC valuation collector's persisted independent-source quorum. It does not reuse USD market marks, USD equity snapshots, or the USD observer's `latest_equity_usd` fields.

A BTC observation is prepared without persisting its valuation first. The storage boundary then writes the immutable BTC valuation snapshot and its `PaperRunObservation` link in one database transaction. A failed observation insert rolls back the valuation snapshot as well. Replays are idempotent by run and observation key; changed payloads are rejected. BTC status reports BTC-denominated equity and drawdown metrics separately. The USD observer remains USD-only.

The observer is callable through `start_paper_btc_run`, `record_paper_btc_observation`, and `get_paper_btc_run_status`. It is not wired into application startup or an automated scheduler yet.

This BTC-specific observer and its BTC-denominated equity/drawdown fields must not be generalized into the accounting model for USDC/USDT or other strategy portfolios. Each observer and ledger must retain its declared native accounting currency.

## Reliability
- bounded retries with exponential backoff and jitter; respect HTTP 429/503 and provider limits
- WebSocket reconnect, heartbeat, sequence-gap detection and snapshot resync
- reject stale/out-of-order observations
- idempotent event handling and unique proposal IDs
- structured logs, health checks and graceful shutdown
- secrets via environment variables; read-only keys by default
