# Roadmap

## Phase 0 — foundation
- modular package layout, typed contracts, configuration and paper-only risk gate
- tests for configuration, stale-data rejection and risk limits
- no private keys, deposits, withdrawals or live order placement

## Phase 1 — THORChain data MVP
- Midgard: pools, pool stats, swap history and actions for analytics
- THORNode: network state and quote endpoint for current swap estimates
- BTC accumulation signal: target allocation, configurable cadence/threshold, quote-aware minimum order size
- Telegram alerts and a minimal web status page
- replay historical data and run a 2–4 week paper forward test

## Phase 2 — volatility discovery
- universe filtering by liquidity, age, volume, spread and venue availability
- realized volatility (multiple windows), ATR, volume z-score, spread/depth and price impact
- alerts only; no automatic scalping until fills and fees are modelled

## Phase 3 — scalping research
- WebSocket order book/trade streams
- maker/taker fee schedules, partial fills, latency and queue-position assumptions
- paper execution and walk-forward evaluation; kill switch and daily loss cap

## Phase 4 — arbitrage research
- centralized exchange triangular/cross-venue price checks
- DEX quote comparison and route simulation
- only call an edge actionable when net expected value remains positive after all costs and conservative safety margins
- inventory-aware execution simulation; cross-chain transfer arbitrage remains disabled until settlement and counterparty risks are modelled

## Phase 5 — production review
- independent security review, monitoring, backups, access control, deployment hardening
- explicit user approval and separate opt-in for any live execution module
- start with tiny limits and exchange API keys without withdrawal permission
