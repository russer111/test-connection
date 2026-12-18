# Capital Preservation First — strategy and risk policy

**Status:** mandatory design principle for THORCHAIN BTC ACCUMULATOR.  
**Operating scope:** read-only, historical backtest, sandbox/testnet and paper trading only.  
**Live execution:** disabled; this document does not authorize real-money trading.

## 1. Primary objective

The platform optimizes for survival of capital and controlled risk before return. It must not select or promote a strategy merely because it has the highest short-term or in-sample profit.

The preferred strategy profile is a modest, repeatable, risk-adjusted return with bounded drawdowns, understandable behavior and resilience across market regimes. No strategy can promise stable or guaranteed profits. A strategy may correctly choose not to trade.

## 2. Strategy evaluation hierarchy

Evaluate candidates in this order; a failure at an earlier level cannot be compensated for by a high return later:

1. **Safety and integrity:** simulation-only enforcement, correct accounting, reproducible events, no unresolved critical/high-severity defects.
2. **Capital risk:** maximum drawdown, tail loss, loss streaks, exposure, concentration, liquidity and gap risk.
3. **Robustness:** out-of-sample results, walk-forward tests, parameter sensitivity, multiple market regimes and comparison with simple baselines.
4. **Net performance:** return after realistic fees, spread, slippage, funding, gas and other applicable costs.
5. **Operational quality:** stale-data handling, latency, partial fills, outages, restart recovery and kill-switch behavior.

A strategy that violates a safety or risk gate is rejected or paused regardless of its headline PnL.

## 3. Required reporting for every strategy

Store versioned, reproducible reports including:

- net PnL and return, with the exact virtual starting capital and period;
- maximum drawdown, drawdown duration and recovery time;
- daily/weekly loss distribution, worst loss and tail-loss observations;
- volatility and risk-adjusted metrics (Sharpe/Sortino only with sample-size and distribution caveats);
- profit factor, win/loss size, expectancy and number of completed trades;
- gross versus net performance and itemized fee/slippage/funding/gas assumptions;
- turnover, time in market, leverage (must be zero in the initial project phase), open-order count and per-asset exposure;
- rejected intents, risk stops, stale-feed periods, outages, partial fills and reconciliation differences;
- performance by asset, venue, time period and market regime;
- benchmark comparison, including cash/no-trade and buy-and-hold where appropriate.

Never hide inactive periods, failed runs, delisted assets, losing strategies or strategy revisions from the evaluation record. Label small samples and missing cost/depth inputs as unknown; never silently treat unknown costs as zero.

## 4. Risk controls and fail-closed behavior

The central Risk Gateway is authoritative. Engine-local limits are supplementary.

- Default to spot-only, unleveraged simulated strategies. No borrowing, margin or leverage in the initial acceptance scope.
- Enforce configurable limits for per-order notional, per-asset and aggregate exposure, open orders, daily loss and maximum drawdown.
- Reject new intents when market data is stale, price/depth inputs are invalid, the risk snapshot is unavailable, the event journal is unhealthy or accounting cannot be reconciled.
- Pause the affected strategy on unexplained balance/PnL divergence, unexpected order state, abnormal volatility, liquidity withdrawal, venue outage or repeated execution errors.
- Provide strategy-level and platform-wide kill switches; stops must be idempotent and leave an auditable reason.
- Resumption after a risk stop requires fresh health checks and an explicit policy-defined re-enable action; never silently auto-resume after an emergency stop.
- Missing fees, gas, depth, slippage or execution assumptions must be surfaced as unknown and block any claim of net profitability.

Numeric risk budgets are configuration governed by a separately reviewed risk profile, not values tuned to make backtests pass. They must be selected conservatively, versioned and tested under stress before any strategy can be accepted.

## 5. Research and anti-overfitting rules

- Use chronological train, validation and untouched out-of-sample test periods.
- Prevent look-ahead, future-candle leakage, survivorship bias and accidental use of revised/future data.
- Use walk-forward evaluation and parameter sensitivity; report the number of variants tried to expose selection bias.
- Include trending, ranging, high-volatility, low-liquidity and adverse market periods where data permits.
- Compare against simple baselines and a no-trade/cash baseline.
- Include realistic spreads, fees, slippage, partial fills, latency and outages; stress assumptions rather than relying on one optimistic setting.
- Keep immutable strategy/configuration revisions and tie every result to exact code, data, engine and parameter versions.
- A material change resets the relevant paper observation period unless a documented impact assessment and regression evidence justify otherwise.

## 6. Promotion gates

A candidate may move from research to paper only after reproducible tests and safety checks pass. A candidate may be considered for a separate live-pilot review only after meeting the sustained-paper requirements in `DEMO_ENGINE_ACCEPTANCE_AND_ADAPTATION.md`, passing all applicable risk and operational gates, and receiving a separate explicit user approval.

A paper acceptance never authorizes live orders. Any future micro-live pilot must have a separately approved venue, strategy revision, maximum capital at risk, per-order and daily loss limits, drawdown stop, duration, credential design and emergency procedure. The pilot amount must be affordable to lose in full; no automatic top-ups or scaling.

## 7. Product and commercial presentation

The portal must present risk alongside return, not bury it. Show drawdown, worst periods, sample size, fees, exposure, strategy age, data freshness and paper/live status wherever performance is displayed.

Rankings must not be based on raw PnL alone. Do not market a strategy as safe, guaranteed, stable or profitable based solely on backtests or paper results. Clearly distinguish simulated performance from verified live track records and disclose limitations, conflicts and methodology.

## 8. Current enforcement boundary

Until a separate live phase is reviewed and explicitly authorized, all engines and project strategies remain in backtest, read-only, sandbox/testnet or paper mode. No funded accounts, production order endpoints, wallet secrets or live trading credentials are part of routine development or CI.
