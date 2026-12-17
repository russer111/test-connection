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

## Phase 2 — Intelligence foundation and market history
- typed source/event/observation/signal contracts, source registry and provenance
- historical BTC, THORChain and tracked-asset OHLCV; chart API and data-health checks
- fundamental profiles and versioned knowledge base
- no predictive claims until point-in-time datasets and out-of-sample validation exist

## Phase 3 — news and event monitoring
- RSS/Atom, official API, webhook and WebSocket adapters with source health tracking
- deduplication, event clustering, source-confidence labels and correction tracking
- portal news/event feed and Telegram high-severity alerts
- primary-source corroboration for critical security, chain and exchange events

## Phase 4 — analytics and historical pattern research
- multi-timeframe indicators, volatility/regime detection, event studies and historical analogs
- sample counts, uncertainty, realistic fees/slippage and walk-forward validation
- store forecasts, evidence, invalidation conditions and outcomes for calibration

## Phase 5 — central capital-protection layer
- independent deterministic risk engine shared by all strategies and LP managers
- stale/conflicting-data circuit breakers, exposure/liquidity limits, scoped/global pause and kill switch
- portfolio risk cockpit, stress scenarios and simulated protective proposals
- fault-injection tests for price gaps, depegs, exploits, chain halts and provider outages

## Phase 6 — volatility discovery and execution research
- universe filtering by liquidity, age, volume, spread and venue availability
- realized volatility (multiple windows), ATR, volume z-score, spread/depth and price impact
- alerts only; no automatic scalping until fills and fees are modelled
- WebSocket order book/trade streams, partial fills, latency and queue-position assumptions

## Phase 7 — arbitrage and DEX LP research
- centralized exchange triangular/cross-venue price checks
- DEX quote comparison, pool ranking, net-yield simulation and LP position tracking
- only call an edge actionable when net expected value remains positive after all costs and conservative safety margins
- inventory-aware execution simulation; cross-chain transfer arbitrage remains disabled until settlement and counterparty risks are modelled

## Phase 8 — production review
- independent security review, monitoring, backups, access control, deployment hardening
- explicit user approval and separate opt-in for any live execution or protective action
- start with tiny limits and exchange API keys without withdrawal permission
- live protection remains disabled until operational, security and recovery tests pass
