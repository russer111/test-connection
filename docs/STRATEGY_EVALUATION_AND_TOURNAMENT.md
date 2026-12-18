# Strategy Evaluation and Tournament — capital-first scoring

**Status:** design specification for the strategy research and paper-trading platform.  
**Project:** THORCHAIN BTC ACCUMULATOR.  
**Operating boundary:** historical backtest, read-only, sandbox/testnet and paper only. This document does not authorize live execution.

## 1. Purpose

Compare strategies by their ability to preserve capital and produce repeatable net returns under realistic conditions. Raw profit, win rate, a short winning streak or a single backtest must never determine the winner.

The system has two separate decisions:

1. **Eligibility:** hard safety, data-quality, sample-size and risk gates. A failed gate excludes a strategy from ranking.
2. **Relative score:** a transparent, versioned score used only to compare eligible strategies within a comparable strategy cohort.

A high score is not a forecast, guarantee or authorization to trade.

## 2. Hard gates — before any score

A strategy is ineligible for promotion or leaderboard ranking if any applicable condition is true:

- Simulation mode cannot be proven or an order could reach a production endpoint.
- An unresolved critical safety, accounting, reconciliation or data-integrity defect exists.
- Market data is stale, incomplete, misidentified or has unexplained gaps in the evaluation interval.
- Fees, spread, slippage, funding, gas or other material costs are silently assumed to be zero.
- Look-ahead, future-candle leakage, survivorship bias or contaminated train/test splits are detected.
- Risk limits, kill switch, event journal or restart recovery fail their tests.
- Exposure, drawdown or loss limits configured in the approved risk profile are breached.
- The evaluation has insufficient observations for the claim being made.

A failed gate produces a reason-coded state such as BLOCKED_SAFETY, BLOCKED_DATA, BLOCKED_COST_MODEL, BLOCKED_RISK, or INSUFFICIENT_SAMPLE. Do not replace missing values with zero or silently omit failed runs.

## 3. Evaluation stages

### Stage A — research / backtest

- Use chronological train, validation and untouched out-of-sample test periods.
- Include walk-forward evaluation and parameter sensitivity.
- Record every tested variant to expose selection bias.
- Compare with cash/no-trade and suitable buy-and-hold or simple strategy baselines.
- Report results by asset, venue, timeframe and market regime.
- Preserve exact dataset, engine, code, configuration and risk-profile revisions.

### Stage B — paper observation

Default minimum before a separate live-pilot review may even be considered:

- 90 consecutive calendar days after the final material strategy/configuration change;
- at least 100 completed simulated trades where realistic for the strategy's intended frequency; otherwise extend the observation period and document the sampling rationale;
- more than one market regime;
- complete event journal and reproducible reports;
- no unresolved critical/high-severity safety or accounting defects.

A material change to logic, execution assumptions, risk limits or engine version resets the observation clock unless a documented impact assessment and regression evidence justify otherwise.

### Stage C — optional micro-live review

Outside current scope. Passing any research or paper gate never enables live orders. A separate security, operational, legal/venue and risk review plus explicit user approval of exact limits is mandatory.

## 4. Metrics required for every run

Persist at least:

- period, venue, assets, timeframe, strategy/code/config hash, engine release and dataset revision;
- virtual starting capital, equity curve, gross PnL, net PnL and net return;
- maximum drawdown, drawdown duration, recovery time and worst peak-to-trough loss;
- daily and weekly return distribution, worst day/week, tail-loss observations and loss streaks;
- realized and unrealized PnL, profit factor, expectancy, win/loss size and completed trade count;
- volatility and risk-adjusted measures, with sample-size and distribution caveats;
- fees, spread, slippage, funding, gas and other costs itemized as observed, modeled or unknown;
- turnover, time in market, exposure by asset/venue, concentration, open orders and leverage;
- rejected intents, partial fills, stale-data intervals, outages, risk stops and reconciliation differences;
- performance segmented by market regime and out-of-sample window.

Use a consistent return convention and time basis. Do not compare metrics calculated with different fee assumptions, quote currencies, capital bases or sampling intervals.

## 5. Capital-first score (eligible strategies only)

The initial proposed weighting is a transparent research default, not a universal financial truth. Store the score-model version with every result and calibrate only through documented review — never tune weights to make a favored strategy win.

| Dimension | Weight | What it rewards |
|---|---:|---|
| Drawdown and tail-risk control | 30% | Lower peak-to-trough loss, shorter underwater periods, contained worst losses |
| Robustness / out-of-sample stability | 25% | Consistency across unseen periods, regimes and reasonable parameter changes |
| Net risk-adjusted performance | 20% | Positive net expectancy after realistic costs, relative to volatility/downside |
| Exposure and liquidity discipline | 15% | Controlled concentration, turnover and market impact; adequate executable depth |
| Operational reliability | 10% | Clean reconciliation, data freshness, restart behavior and no unexplained failures |

Each dimension is normalized to a 0–100 subscore using documented cohort-specific rules and capped/winsorized inputs where appropriate. Missing or unreliable data makes the strategy ineligible; it does not earn a neutral score.

capital_first_score = 0.30*risk + 0.25*robustness + 0.20*net_performance + 0.15*liquidity + 0.10*operations

The portal must display the component scores, raw metrics, score-model version and eligibility reasons. Never show only one composite number.

### Important comparison rules

- Compare like with like: same strategy family, venue type, asset universe, timeframe, cost model, data window and virtual capital assumptions.
- Do not compare market-making, trend-following, DEX arbitrage and long-only accumulation in one undifferentiated leaderboard.
- A strategy with negative net expectancy cannot be promoted just because its drawdown is low.
- A strategy with attractive returns but unacceptable drawdown/tail risk fails the risk gate.
- Sharpe/Sortino are supporting metrics, not standalone ranking criteria; report sample size, skew, serial correlation and non-normality caveats.
- Do not infer safety from a high win rate. Report average loss, worst loss and tail outcomes.
- Preserve retired, rejected and losing strategies in history; no survivorship filtering.

## 6. Risk profiles and thresholds

Numeric limits are owned by a separately reviewed, versioned risk profile. They must not be inferred from backtest optimization or relaxed automatically to admit a strategy.

A profile defines, at minimum:

- maximum virtual order notional and aggregate/per-asset exposure;
- maximum drawdown and daily/weekly loss;
- maximum open orders and concentration;
- minimum data freshness and liquidity/depth requirements;
- volatility/dislocation and venue-health stop conditions;
- strategy-level and platform-wide kill-switch behavior.

The Risk Gateway is authoritative. If the gateway, risk snapshot, market data or event journal is unavailable, block new simulated intents. Any stop must be auditable and must not silently auto-resume.

## 7. Strategy Tournament workflow

1. Register a candidate with immutable source, code and config revisions.
2. Validate provenance, license, dependencies and simulation-only mode.
3. Run deterministic contract and accounting tests.
4. Run backtest and out-of-sample evaluation with a pinned dataset and cost model.
5. Run stress, parameter-sensitivity and regime tests.
6. If all gates pass, admit to a paper cohort with fixed virtual capital and risk profile.
7. Collect the sustained paper evidence; periodically recalculate metrics without changing the historical record.
8. Produce a reproducible evaluation report and a human-reviewed decision: REJECTED, RESEARCH_ONLY, PAPER_CANDIDATE, or PAPER_ACCEPTED.
9. Re-evaluate after material changes. Keep previous versions and scores visible.

No automatic strategy promotion, capital scaling, wallet access or live order permission is allowed.

## 8. Suggested evaluation record

Each immutable evaluation record should include:

- evaluation_id, strategy_id, strategy_revision, engine_name, engine_version;
- dataset_id, dataset_hash, cost_model_id, risk_profile_id;
- evaluation_started_at, evaluation_ended_at, mode;
- gate_results[] with status, reason code and evidence reference;
- metrics with units, sample counts and explicit nulls for unknown values;
- component_scores, capital_first_score, score_model_version;
- market_regime_coverage[], baseline_comparison[];
- decision, reviewer, decision_timestamp, report_hash.

Store source events and report artifacts so a result can be reproduced later. Never overwrite an earlier evaluation when a strategy is changed.

## 9. Portal presentation

The Strategy Control Center should show:

- eligibility state and exact blocked reasons;
- paper/backtest/testnet mode with a persistent simulation-only label;
- net return next to max drawdown, worst loss and exposure;
- sample size, test duration, regime coverage and data freshness;
- fee/slippage assumptions and any unknown cost/depth fields;
- component score breakdown and score-model version;
- strategy revision, engine version and last evaluation timestamp;
- audit history, risk stops and prior revisions.

Sort by capital-first score only within eligible, comparable cohorts. Provide filters for risk profile and market regime. Never advertise backtest or paper results as guaranteed, stable or risk-free profits.

## 10. Current implementation boundary

This document defines the next implementation contract; it does not claim that a scoring engine, tournament UI or database schema is already implemented. The next coding step is a pure, deterministic evaluator with unit tests for hard gates, missing data, score weights, cohort compatibility and immutable evaluation records. All tests must use synthetic fixtures and remain simulation-only.


## Liquidity and market-microstructure evidence

All strategy families must be evaluated with liquidity and market-behavior context where relevant. The required feature families, event definitions, confidence rules, data-quality gates and validation methodology are specified in `docs/LIQUIDITY_MARKET_BEHAVIOR_INTELLIGENCE.md`.

A breakout is not validated by a candle close or displayed order-book wall alone. A mean-reversion entry must distinguish ordinary extension from a possible liquidation cascade. Momentum strategies must account for liquidity withdrawal and adverse order flow. Accumulation strategies must consider execution quality and market dislocation without relaxing portfolio risk limits.

Backtests must use point-in-time data and avoid future leakage when reconstructing order-book, open-interest and liquidation features. Strategy comparisons must disclose feed coverage, venue differences, missing data, snapshot frequency and execution assumptions. Signals that cannot be reconstructed historically must not be used to claim validated historical performance.
