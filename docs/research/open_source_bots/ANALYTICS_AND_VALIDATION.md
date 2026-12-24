# Strategy analytics, backtesting and validation

**Research date:** 2026-12-24  
**Status:** source-backed research; not a strategy recommendation and not an implementation change.

## 1. Freqtrade — explicit tests for indicator and signal bias

### Lookahead analysis
Freqtrade documents that backtesting may initialize a full dataframe and calculate indicators across all candles. A strategy can accidentally use future candles and produce falsely optimistic results. Its lookahead-analysis workflow runs controlled backtests and compares indicator/signal changes to detect this class of bias.

**Lesson:** every strategy research pipeline should have an automated no-lookahead test. Include future-data perturbation tests and verify that changing later candles cannot alter earlier signals.

### Recursive-indicator analysis
Freqtrade's recursive analysis compares indicator values produced with different startup-candle counts. Recursive indicators such as EMA may vary with warmup length; the objective is to show that the variance is small enough not to alter decisions.

**Lesson:** record warmup requirements and quantify indicator instability. A strategy should not be accepted just because its final backtest report looks good.

### Backtest requirements
Historical data must be present for the requested venue/pairs/time range. Data download supports incremental update and explicit time ranges. Backtest configuration should pin the dataset and parameters used.

## 2. Jesse — detailed result diagnostics and research interface

Jesse documents backtests candle-by-candle and exposes metrics including net profit, win rate, maximum drawdown, Sharpe/Calmar/Sortino, annual return, plus cumulative-return versus benchmark charts, drawdown/underwater views, monthly heatmaps and trade P&L distributions.

Its research API supports importing, storing, retrieving and plotting candles. Jesse uses 1-minute candles as its base and can generate other timeframes from them.

**Lessons:**
- Compare strategy returns to a buy-and-hold or appropriate asset/quote benchmark; raw profit alone is misleading.
- Always show drawdown periods and underwater curves, not only terminal equity.
- Inspect trade-level P&L distributions and monthly/rolling performance; aggregate win rate can conceal tail losses.
- Preserve canonical base candles and define deterministic resampling rules if multiple timeframes are derived.
- Include warmup data separately from the scored evaluation interval.

### Source-code inspection: Jesse research candle API

The upstream Jesse research API validates that stored candle input is a NumPy array and enforces a 1-minute timestamp interval before storing it as 1m data. Its retrieval API exposes explicit time bounds, warmup candle count and an optional cache flag. This is a useful pattern: validate canonical input cadence at the ingestion boundary and make warmup/caching explicit in research calls rather than implicit global behavior.

Potential caution: the inspected implementation checks the first interval; our own validation must also check every subsequent timestamp for gaps, duplicates and out-of-order rows before accepting a dataset.

Source: https://github.com/jesse-ai/jesse/blob/master/jesse/research/candles.py

## 3. OctoBot — same event channels for live and replay

OctoBot's backtesting engine replays market/social inputs through the same channel system used by live processing, with a simulated clock and priority ordering.

**Lesson:** prefer a shared data/evaluator pipeline with explicit live/replay clocks, instead of maintaining two subtly different indicator paths. Reproducibility requires immutable input datasets, deterministic event ordering and recorded configuration versions.

## 4. NautilusTrader — typed, timestamp-precise historical catalog

NautilusTrader stores typed market data in Parquet/Arrow and preserves UTC timestamp precision. It warns that downstream SQL readers can truncate sub-microsecond timestamps if mapped to lower-precision timestamp types.

**Lesson:** timestamp precision and timezone semantics are part of market-data correctness. Do not silently round event times when evaluating latency, event order or short-horizon strategies.

## 5. Recommended validation ladder for our strategies

1. **Input integrity:** venue/instrument/quote identity, freshness, sequence continuity, no duplicate trades, correct candle boundaries and timestamp semantics.
2. **Indicator integrity:** warmup sufficiency, recursive stability, no-lookahead and deterministic calculation.
3. **Simulation realism:** maker/taker fees, spread, slippage, partial fills, min notional/lot sizes, latency, liquidity limits, funding/gas where relevant, and failed/rejected actions.
4. **Statistical validation:** chronological train/validation/test splits; out-of-sample; walk-forward; sensitivity to parameter changes; multiple market regimes; sample-size and confidence warnings.
5. **Risk evaluation:** max drawdown, daily/rolling loss, tail loss, exposure, concentration, turnover, worst streak, time under water and recovery time.
6. **Robustness:** Monte Carlo/trade-order resampling where assumptions are appropriate, bootstrap confidence intervals, stress scenarios, and perturbation of fees/slippage/latency.
7. **Paper validation:** long-duration paper run with source-quality gates, realistic execution assumptions and no live order permissions.
8. **Operational validation:** restart recovery, durable event journal, deterministic rerun, alerting and resource ceilings.

## 6. Metrics to avoid misusing
- Win rate alone ignores payoff ratio and tail loss.
- Sharpe/Sortino without sample size, frequency, risk-free assumptions and serial-correlation caveats can mislead.
- A high backtest return without out-of-sample and walk-forward validation is not evidence of durable edge.
- Cross-venue spread without executable-size depth, fees, gas, latency and slippage is not an arbitrage opportunity.
- Paper trading does not fully reproduce queue position, market impact, MEV, chain inclusion, gas volatility or outages.

## 7. Candidate analytics improvements (proposal only)
- Add a strategy experiment manifest: code commit, strategy version, dataset IDs/checksums, market universe, quote currency, fees, slippage, latency model, date splits and risk limits.
- Store raw result metrics and trade-level events separately from chart caches.
- Make every chart exportable with its exact query/config and data provenance.
- Add no-lookahead and warmup-stability gates to CI for strategies when strategy code exists.
- Report net P&L in the strategy's native quote currency and provide optional benchmark/FX conversion; do not force all platform strategies into BTC denomination.

## Primary sources
- Freqtrade lookahead analysis: https://www.freqtrade.io/en/2026.7/lookahead-analysis/
- Freqtrade recursive analysis: https://www.freqtrade.io/en/stable/recursive-analysis/
- Freqtrade backtesting: https://www.freqtrade.io/en/latest/backtesting/
- Freqtrade data download: https://www.freqtrade.io/en/latest/data-download/
- Jesse backtesting: https://docs.jesse.trade/docs/backtest/
- Jesse candle research: https://docs.jesse.trade/docs/research/candles
- OctoBot backtesting: https://oss.octobot.online/developers/packages/backtesting
- NautilusTrader catalog: https://nautilustrader.io/docs/latest/concepts/data/catalog/
