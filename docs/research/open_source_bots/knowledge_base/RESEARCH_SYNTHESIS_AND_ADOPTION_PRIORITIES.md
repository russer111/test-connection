# Research synthesis and adoption priorities

**Research snapshot:** 2026-12-25  
**Status:** broad ecosystem survey and focused engineering review consolidated; adoption decisions remain separate.  
**Branch:** `research/knowledge-base-expansion`  
**No production adoption is implied by this document.**

## 1. Executive conclusion

The research does not support importing one large trading bot as the platform foundation. The useful engineering patterns are distributed across specialized systems:

- Freqtrade: strategy lifecycle, data download, entry protections and backtest-bias analysis.
- Hummingbot: venue connector boundaries, order-book data pipeline, order tracking and paper/execution lifecycle patterns. The inspected Binance Spot path has a sequence-gap validation concern that must be treated as a connector-specific integration risk.
- NautilusTrader: centralized risk engine, atomic per-order reservations, explicit order/position reconciliation, recovery state and execution-policy boundaries.
- LEAN, vn.py and WonderTrader: portfolio/exposure controls, event-driven architecture, data readers and fill/replay modeling.
- HFTBacktest: queue-position and latency realism.
- PyPortfolioOpt, skfolio and cvxportfolio: portfolio objectives, constraints, tail-risk and transaction-cost modeling.
- Arrow/Parquet: immutable analytical history and replay datasets, not the authoritative money ledger.
- THORChain and Uniswap documentation: DEX quote economics, fees, minimum output, expiry, route checks and defensive swap controls.

The platform should remain a purpose-built modular system with its own authoritative ledger, central risk gateway, venue-specific data adapters, paper execution/reconciliation and audit trail. External projects are references or isolated research candidates, not dependencies to import wholesale.

## 2. Target architecture distilled from the research

| Layer | Required responsibility | Reference patterns | Project decision |
|---|---|---|---|
| Venue data adapters | Native parsing, rate limits, retries, snapshot/diff/checksum/sequence validation, timestamps | Hummingbot, vn.py, CCXT, NautilusTrader | Design requirement; each venue independently verified |
| Canonical market-data model | Normalized assets, instruments, quote currencies, precision, source provenance and quality state | vn.py, NautilusTrader, Qlib | Design requirement |
| Raw evidence store | Append-only original events, sequence IDs, receive/event times, payload hashes | NautilusTrader catalog, Arrow | Design requirement |
| Analytical history | Candles, trades, depth features, indicators, replay data | Arrow/Parquet, Freqtrade, Jesse | Benchmark candidate |
| Research/backtesting | No-lookahead, warmup stability, fees, spread, impact, queue, latency, partial fills and data gaps | Freqtrade, HFTBacktest, LEAN, WonderTrader | Mandatory research gates |
| Portfolio construction | Multi-asset/multi-currency weights, correlation, concentration, turnover and tail-risk constraints | skfolio, PyPortfolioOpt, cvxportfolio | Offline prototype only |
| Central risk gateway | Atomic shared capital reservations, risk budgets, exposure caps, fail-closed data/risk checks and circuit breakers | NautilusTrader, Freqtrade, LEAN | Critical design requirement |
| Order intent and reconciliation | Durable intent before send, stable identity, UNKNOWN state, fill dedup, startup reconciliation | NautilusTrader, Hummingbot | Critical design requirement; no live sends authorized |
| DEX route safety | Fresh quote, full fee normalization, pool depth, minimum output, slippage ceiling, expiry and refund risk | THORChain, Uniswap docs | Paper-only design requirement |
| Audit and reporting | Exact fees/fills/P&L, reproducible decisions, drawdown and benchmark reporting | Jesse, QuantStats, skfolio | Design requirement |

## 3. Decisions by priority

### P0 — required before any future live execution

1. **Fail-closed risk authorization.** Any sizing exception, missing/stale input, non-finite value, invalid precision, failed constraint or failed reservation must produce NO_ENTRY. Never silently substitute a default stake.
2. **Atomic shared reservations.** Multiple strategies must not spend the same free balance or exceed a shared exposure limit concurrently.
3. **Order ambiguity.** Timeout or lost acknowledgement means UNKNOWN/UNRESOLVED, not rejected. No replacement or blind retry without venue-specific idempotency proof.
4. **Restart reconciliation.** Reconcile open orders, fills, fees and explicit positions before risk-increasing strategies resume. Missing position data is not a flat position.
5. **Depth integrity.** Native sequence/checksum rules, stale-data gates and resnapshot/reconnect logic are mandatory. The inspected Hummingbot Binance Spot path requires an independent continuity gate before it can be trusted for depth-dependent signals.
6. **DEX economics.** Include inbound, swap/liquidity, affiliate, outbound and refund costs; enforce quote expiry, recommended minimum input and hard minimum output/slippage bounds.
7. **CEX boundary.** CEX feeds remain read-only. No CEX order placement.

### P1 — required for credible paper testing

1. No-lookahead and recursive-indicator/warmup stability tests.
2. Conservative execution simulation: bid/ask spread, fees, impact, queue position, latency, partial fills, cancel uncertainty, gas, pool movement and capital lock-up.
3. Realized equity and mark-to-market drawdown are separate measures. Entry locks do not manage open positions.
4. Portfolio constraints are rechecked after optimization, rounding, universe changes and fallback allocation.
5. Compare strategies against equal-weight, buy-and-hold or appropriate benchmark baselines; report drawdown, tail loss, turnover, exposure and recovery time, not only net profit.
6. Keep raw order-book evidence separate from sampled operational telemetry.

### P2 — research after core safety

1. Spoofing/layering/quote-churn features as confidence reducers and anomaly alerts, never as proof of intent.
2. Parquet/Arrow historical analytics, after measuring file size, CPU, RAM, query latency, compaction and replay fidelity.
3. Cross-asset allocation methods such as volatility targeting, risk parity and CVaR/CDaR constraints.
4. Streaming-swap versus single-swap comparisons using total net output, completion time and capital exposure.

## 4. Prototype inventory

All prototypes are original, standard-library Python reference code. No upstream source was copied and none connects to an exchange, wallet, DB or production service.

| Prototype | Current test evidence | Purpose | Limit |
|---|---:|---|---|
| `prototypes/risk_budget.py` | 7/7 PASS (prior isolated run) | Decimal spot sizing by risk, notional, available balance and lot step | Simple stop/fee/slippage envelope; no gap/impact/gas/portfolio reservation |
| `prototypes/reconciliation_guard.py` | 10/10 PASS (prior isolated run) | Ambiguous submit, fill dedup, overfill rejection and replacement gating | No durable DB/outbox or venue-specific idempotency |
| `prototypes/order_book_integrity.py` | 10/10 PASS (exact committed files re-run in isolation) | Snapshot freshness, normalized sequence continuity, duplicate handling and resync gate | No venue adapter, checksum, persistent stream or reconnect implementation |

These are executable specifications for future design and tests, not production components.

## 5. License and reuse posture

- MIT / Apache-2.0 / BSD-3-Clause components may be easier to evaluate, but exact revision, dependencies, notices, transitive licenses and distribution model still require review.
- GPL-3.0 projects (including Freqtrade, cvxportfolio, Backtrader, OctoBot and EA31337 in the reviewed catalog) are design/test references unless a deliberate license review approves reuse.
- AGPL-3.0 and custom commercial terms need separate legal analysis; Backtesting.py and RQAlpha/StockSharp have already been flagged in the broader audit.
- No external package was installed and no third-party source code was copied in this research pass.
- A README license badge is not a substitute for checking the exact files and dependencies.

## 6. What this research does not prove

- No strategy's profitability or future return is established.
- No live or paper performance benchmark of the user's own strategy has been completed by this research pass.
- No complete security audit of any upstream project was performed.
- No universal sequence/checksum behavior can be assumed across venues.
- No Arrow/Parquet settings have been selected by benchmark.
- No labeled manipulation dataset exists here; anomaly detection remains research-only.
- No DEX signing, broadcasting, wallet custody or live execution was tested or enabled.
- AIH and AI Model Intelligence/Orchestration remain paused; this work authorizes no AI provider, key, API spend or agent integration.

## 7. Completion checklist and next engineering gate

The broad open-source survey and focused research library are consolidated. The remaining items are not more general web research; they are project-specific verification and engineering work:

- [ ] Compare the documented controls with the current canonical code and identify actual gaps.
- [ ] Run the existing project CI for the selected canonical PR/branch only after reviewing scope and cost.
- [ ] Implement and fixture-test venue-native sequence/checksum gates, especially before trusting any Hummingbot-derived Binance Spot path.
- [ ] Add fail-closed sizing and shared atomic reservation tests to the platform's own risk gateway.
- [ ] Extend paper execution with queue/latency/partial-fill and ambiguous-cancel scenarios.
- [ ] Benchmark Arrow/Parquet against existing storage on representative data.
- [ ] Validate every prototype against production architecture before any adoption proposal.
- [ ] Verify independent GitLab/R2 backup coverage for this research branch and transcript.
- [ ] Obtain explicit user approval before merge, dependency addition, deployment or any live execution.

**Bottom line:** research findings now form a reusable technical reference and a prioritized engineering plan. The correct next step is a controlled gap analysis against our own implementation, not importing an external bot or enabling automatic trading.
