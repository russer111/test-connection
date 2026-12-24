# Data-source resilience, portfolio risk and backtest tooling — additional source review

**Research date:** 2026-12-24  
**Purpose:** add code-level findings from exchange abstraction, market-data collection, tail-risk and simple backtesting tools. These are engineering references, not adopted dependencies.

## 1. CCXT — exchange abstraction and request pacing

Repository: [ccxt/ccxt](https://github.com/ccxt/ccxt)  
Snapshot: 45,363 stars, MIT, latest default-branch commit reviewed: `64ba2e767df81ef487d95b3d6e8a69cb77c84edf`.

Reviewed: [Python BaseExchange](https://github.com/ccxt/ccxt/blob/64ba2e767df81ef487d95b3d6e8a69cb77c84edf/python/ccxt/base/exchange.py).

Observed:
- The base exchange layer has an explicit per-exchange `rateLimit`, request timeout and `enableRateLimit` setting.
- The synchronous throttle calculates elapsed time since the last REST request and sleeps for the remaining configured interval multiplied by endpoint cost.
- Market metadata is loaded and cached; a normal `load_markets()` call reuses already loaded markets unless reload is requested.
- Safe REST order-book snapshot retrieval can retry a bounded number of times (default 3 in the reviewed helper).
- `fetch_l2_order_book` aggregates duplicate price levels and sorts bids/asks into a unified shape.

Interpretation:
- Reusable for a normalized REST adapter layer, endpoint cost/rate limiting, market metadata caching and bounded retry around snapshot acquisition.
- CCXT's unified L2 representation is not a replacement for raw venue-native WebSocket evidence. It does not by itself prove sequence continuity, snapshot/diff synchronization, exact venue timestamps or full L3/order-log semantics.
- Do not let a unified adapter silently erase source-specific integrity requirements. Venue adapters still need native sequence/checksum gates and explicit capability metadata.

Potential adoption:
- One rate-limit scheduler per venue/account/API key, with endpoint weights and shared request budgets.
- Cache market metadata with version/refresh timestamp and explicit invalidation.
- Retry idempotent public reads only; distinguish rate limits, timeouts, malformed responses and permanent errors.
- Preserve raw response, venue timestamp and normalized output version.
- Never retry a non-idempotent action blindly.

## 2. AKShare — resilient multi-provider data collection

Repository: [akfamily/akshare](https://github.com/akfamily/akshare)  
Snapshot: 23,883 stars, MIT, latest default-branch commit reviewed: `9cea01033bb4d11e14780bd55ff7a28d3346e7b8`.

Reviewed:
- [request.py](https://github.com/akfamily/akshare/blob/9cea01033bb4d11e14780bd55ff7a28d3346e7b8/akshare/request.py)
- [utils/http.py](https://github.com/akfamily/akshare/blob/9cea01033bb4d11e14780bd55ff7a28d3346e7b8/akshare/utils/http.py)

Observed:
- The public request facade centralizes GET/POST behavior and error mapping instead of letting each data endpoint invent its own request loop.
- The shared HTTP module applies global timeout and proxy defaults at request time.
- Retry policy is explicit: selected transient statuses (429, 500, 502, 503, 504) and transport failures are retryable, with exponential backoff and jitter.
- Other HTTP statuses are returned to the caller rather than retried blindly.
- Provider-specific blocks are recognized. In the reviewed code, some Eastmoney Push2 connection resets are treated as temporary IP bans and immediately surfaced without more retries because repeated calls can prolong the ban.
- A separate exchange/provider anti-bot HTTP 412 condition is recognized and converted into a descriptive provider-block error rather than allowing downstream JSON/ZIP parsing to fail obscurely.
- The request facade rejects empty/malformed JSON and maps rate-limit, API, network and parsing errors into distinct classes.

Interpretation:
- This is a valuable data-collector design: central transport policy, typed failures, provider-specific circuit breakers and avoiding retries that worsen a ban.
- A universal retry loop is dangerous. The retry policy must be aware of provider semantics and idempotency.

Potential adoption:
- Shared HTTP/WebSocket error taxonomy across all market-data collectors.
- Provider-specific cooldown/circuit-breaker registry.
- Exponential backoff + jitter for transient, idempotent reads only.
- Immediate stop on explicit ban/anti-bot/permission-denied conditions.
- Separate network failure, rate limit, invalid payload, stale source, unsupported endpoint and provider maintenance states.
- Maintain per-provider reliability scores and fallback order, but do not merge sources until their symbol mapping, timestamp, currency and adjustment semantics are validated.

## 3. Riskfolio-Lib — broader tail-risk and drawdown analytics

Repository: [dcajasn/Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib)  
Snapshot: 4,693 stars, BSD-3-Clause, latest default-branch commit reviewed: `c710501582893bad08df3a9d02f804cb8bb8ef48`.

Reviewed:
- [RiskFunctions.py](https://github.com/dcajasn/Riskfolio-Lib/blob/c710501582893bad08df3a9d02f804cb8bb8ef48/riskfolio/src/RiskFunctions.py)
- [Portfolio.py](https://github.com/dcajasn/Riskfolio-Lib/blob/c710501582893bad08df3a9d02f804cb8bb8ef48/riskfolio/src/Portfolio.py)

Observed:
- Risk functions include mean absolute deviation, semideviation, kurtosis, historical VaR/CVaR, entropic risk, drawdown measures, conditional drawdown at risk, expected drawdown at risk, ulcer index, risk contribution and factor risk contribution.
- The input validation path rejects NaN/infinite returns and requires a minimum sample count.
- Portfolio optimization exposes a wide set of risk measures and supports constraints on long/short weights, effective number of assets, turnover, factor exposures and benchmark deviations.

Interpretation:
- Useful for a broader analytics layer than only Sharpe ratio and max drawdown.
- Tail-risk and drawdown-based metrics may better represent downside than volatility alone.
- Optimizer output is not an execution signal. Estimation error, non-stationarity, correlated assets and unstable covariance matrices can make an apparently optimal portfolio fragile.

Potential adoption:
- Add CVaR, CDaR/conditional drawdown, downside deviation, ulcer index, risk contribution and concentration to offline portfolio reports.
- Compare optimized allocations against equal-weight, buy-and-hold and current allocation baselines.
- Require walk-forward and out-of-sample validation; report sensitivity to estimation window and covariance method.
- Keep optimizer calculations outside the authoritative money ledger.

## 4. Backtesting.py — warmup and indicator visibility

Repository: [kernc/backtesting.py](https://github.com/kernc/backtesting.py)  
Snapshot: 9,474 stars, AGPL-3.0, latest default-branch commit reviewed: `ca2e2611621e472542ba90f7243a1fa06a7d7108`.

Reviewed: [backtesting.py core](https://github.com/kernc/backtesting.py/blob/ca2e2611621e472542ba90f7243a1fa06a7d7108/backtesting/backtesting.py).

Observed:
- Strategy indicators are declared as arrays but exposed gradually in the `next()` callback, rather than allowing the strategy to read the entire future array at every step.
- The source warns that rolling indicators may have NaN warmup values and that the backtest begins only once all declared indicators have valid values. This changes the effective sample and must be considered when comparing strategies.
- The framework includes a broker simulator and performance statistics, but it is a bar-oriented engine, not a full venue-native L2/latency simulator.

Interpretation:
- Useful guardrail against accidental future data access and for explicitly handling warmup.
- Not a replacement for tick/order-book simulation when evaluating thin liquidity, partial fills or DEX impact.
- AGPL-3.0 is a strong copyleft license; no embedding without legal review.

## 5. Portfolio research tools discovered

These candidates were identified for a later source pass. Their source has not yet been audited in this task:
- [PyPortfolioOpt](https://github.com/PyPortfolio/PyPortfolioOpt) — efficient frontier, covariance and allocation optimization.
- [skfolio](https://github.com/skfolio/skfolio) — portfolio optimization, cross-validation and risk-aware selection.
- [zipline-reloaded](https://github.com/stefan-jansen/zipline-reloaded) — event-driven backtesting, calendars and portfolio analytics.
- [bt](https://github.com/pmorissette/bt) — portfolio allocation and rebalancing backtests.
- [OpenBB](https://github.com/OpenBB-finance/OpenBB) — financial data and research workspace.

## 6. Project-specific implications

- Our market-data collectors should not implement a generic retry loop in every connector. Use a central transport policy plus provider-specific stop conditions.
- Rate-limit scheduling must be shared at the venue/account level, not independently per symbol, or the combined collectors can still exceed venue limits.
- Source fallback must preserve provenance and validate symbol, quote currency, timestamp, market type, adjustment semantics and data completeness before combining feeds.
- Public market-data adapters remain read-only. This review does not authorize CEX execution.
- Add risk-report metrics from Riskfolio-Lib as offline analytics candidates; do not make an optimizer authoritative.
- Backtests must disclose warmup truncation and the exact sample used for metrics.
- Keep AGPL/GPL/Commons-Clause restrictions in the dependency gate.
