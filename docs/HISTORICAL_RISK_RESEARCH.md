# Historical Risk Research and Calibration

## Scope

`bot.historical_research.analyze_price_history` calculates descriptive close-to-close return statistics for configured observation horizons. It can be used to explore BTC candles and, after a comparable time-series adapter is added, other market series.

The report includes sample counts, mean and median return, root-mean-square return volatility, absolute-move percentiles, a chronological training/holdout split, and holdout exceedance frequency for a training-set empirical 99th-percentile move.

## Data-quality rules

- Timestamps are normalized to UTC and sorted chronologically.
- Duplicate timestamps and non-positive prices are rejected.
- When `expected_interval_seconds` is supplied, returns crossing missing or irregular candle buckets are excluded.
- Horizon values count observations, not wall-clock units. Configure the expected interval to make the relationship explicit.
- The holdout is later in time than the training segment; random shuffling is intentionally not used.

## Safety boundary

This module is research-only. It does not write configuration, update live thresholds, call the risk gate, or authorize execution. Every result explicitly reports `research_only`, `live_threshold_updated=false`, and `execution_authorized=false`.

A percentile estimated from a historical sample is not a production risk limit. Before any threshold can be considered for policy review, the research process still needs:
1. Sufficient observations across multiple market regimes and stress periods.
2. Point-in-time data checks and documented source coverage.
3. Walk-forward evaluation across multiple non-overlapping periods.
4. Realistic fees, spreads, slippage, latency and venue outages.
5. Tail-risk review, false-positive/false-negative analysis and independent human approval.
6. Versioned approval records and rollback capability.

No historical result guarantees future protection. Missing, stale or contradictory live inputs continue to fail closed. The existing live gate remains unchanged and new risk remains disabled.


## Read-only portal endpoint

The portal exposes `GET /v1/research/btc/history?days=365&horizons=1,7,30`. It reads only cached, fully closed BTCUSDT daily candles and does not trigger a provider fetch. The period is bounded to 30–365 days and horizons to 1–90 observations. The response includes source, candle count, missing daily buckets, observation age, stale status and the research report. Data gaps are excluded from return windows when the expected daily interval is configured.

The dashboard displays sample counts, RMS volatility, absolute-move p95/p99 and later holdout exceedance rate. Insufficient samples are shown as unavailable rather than extrapolated. The endpoint explicitly reports `live_threshold_updated=false`; the report is informational and does not change the live protection gate.


## THORChain BTC.BTC pool depth research

The read-only endpoint `GET /v1/research/thorchain/btc-pool?days=365&horizons=1,7,30` reads only cached rows whose source is `thorchain_midgard_history`. Live snapshots are excluded so irregular collector cadence is not mixed with daily historical buckets. Asset depth (BTC units) and RUNE depth (RUNE units) are analyzed as separate positive-valued series; they are never added together. USD liquidity is analyzed only if Midgard supplied that field. Zero/negative values are excluded from percentage-return calculations and counted in `excluded_nonpositive_observations`.

The endpoint reports missing daily intervals, observation age and stale status. It does not fetch external data, infer missing USD liquidity, alter protection thresholds, or authorize execution.


## Same-day BTC / THORChain pool correlation

The BTC.BTC research endpoint additionally aligns cached BTCUSDT daily candles with Midgard BTC.BTC depth history. Midgard documents that depth values are the state at the end of each interval; daily end timestamps are therefore mapped to the UTC day just completed before matching BTC daily candles. Returns are calculated only across exactly adjacent 24-hour observations, and only common UTC-day returns are paired. Pearson correlation is calculated separately for BTC asset depth (BTC units), RUNE depth (RUNE units), and USD liquidity only where the source supplied USD liquidity. At least 30 paired observations are required; otherwise the coefficient is withheld. Zero-variance series also return no coefficient.

This is descriptive same-day co-movement, not causation, prediction, or a trading signal. It does not account for confounders, intraday ordering, fees, slippage, pool composition changes, or selection effects. The correlation report is read-only and explicitly leaves live thresholds, the risk gate, and execution authorization unchanged. The official Midgard API documentation states that depth values represent the end-of-interval state and documents daily bucket intervals: https://midgard.thorchain.network/v2/doc.
