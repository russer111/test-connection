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
