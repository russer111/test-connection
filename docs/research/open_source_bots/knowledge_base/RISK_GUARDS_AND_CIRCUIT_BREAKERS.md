# Risk guards and circuit breakers: Freqtrade source audit

Research date: 2026-12-25. This document records source-backed behavior, including limitations that should NOT be copied blindly.

## Pinned upstream revision

Repository: https://github.com/freqtrade/freqtrade  
Commit: 98b7264b67284b0d5b50d6886e88d46528e5be31

| File | Blob SHA | Review |
|---|---|---|
| freqtrade/plugins/protections/stoploss_guard.py | 4a7271cfecb5fb703ea03425d9bd387de59e41e6 | SOURCE-VERIFIED |
| freqtrade/plugins/protections/max_drawdown_protection.py | b528e2892579a9522259735384b9e44f4dd9cc10 | SOURCE-VERIFIED |
| tests/plugins/test_protections.py | 2c8ef2c2d26630dbf248353f3e0fe81c4f3920b2 | TEST-VERIFIED |

## StoplossGuard: what it really counts

The implementation queries closed trades in a lookback window and counts exits with reasons:
- trailing stop loss;
- stop loss;
- stop loss on exchange;
- liquidation.

It further requires close_profit to be truthy and less than required_profit. The default required_profit is 0.0, so break-even (exactly zero) is not counted by that truthiness filter. It can optionally filter by long/short side. It supports a global lock and a per-pair lock; only_per_pair disables the global lock.

Important boundaries:
- It looks at closed trades; it is not a real-time mark-to-market loss monitor for open positions.
- It locks position entry; it does not liquidate or close existing exposure.
- It is based on count of qualifying exit events in a lookback period, not on total portfolio risk.
- Its tests explicitly verify the time window, pair filtering, side filtering and global-vs-local lock behavior.

Project adaptation: use this only as one entry circuit breaker, alongside independent unrealized drawdown, portfolio loss, data-quality and exposure gates. Include exact-zero/fee-adjusted break-even cases in tests rather than inheriting truthiness behavior.

## MaxDrawdown: two different calculation modes

The source defaults calculation_mode to ratios:
- ratios mode builds a series from each trade's close_profit ratio and calculates drawdown in the ratio sequence;
- equity mode sums absolute realized profits before the lookback window, adds them to starting_balance, then calculates relative account drawdown using absolute profit amounts within the window.

These are not interchangeable. The upstream tests use the same trade sequence and expect different lock outcomes between ratios and equity modes. The test suite also verifies the threshold boundary: the implementation locks only when drawdown is strictly greater than max_allowed_drawdown, not equal.

Additional implementation facts:
- MaxDrawdown is a global stop only; has_local_stop is false and stop_per_pair returns None.
- A minimum trade_limit must be met before calculation.
- If calculate_max_drawdown raises ValueError, the protection returns None (no lock) rather than escalating the calculation error.
- The source contains a TODO to validate max_drawdown configuration values.

Project adaptation:
1. Define the official drawdown basis explicitly: realized-only, mark-to-market equity, or combined equity; use time-aligned account equity across venues and quote currencies.
2. Keep a separate threshold-boundary test for > vs >=.
3. Treat missing/stale equity, invalid data, or calculation failure as a protection-system fault. Our policy should block new risk-increasing activity or move to a documented degraded mode, not silently interpret an unavailable calculation as "safe".
4. Do not rely on trade count alone; sparse trades can conceal severe open exposure.
5. Keep per-asset/per-strategy circuit breakers and global portfolio circuit breakers distinct.

## Test evidence and cases

The upstream test suite includes:
- StoplossGuard lookback window exclusion.
- Global lock after configured qualifying stoplosses.
- Per-pair filtering and optional side-specific lock.
- MaxDrawdown ratios and equity modes.
- Same trade sequence producing different outcomes in ratios vs equity modes.
- Strict threshold boundary.
- Different timeframes and duration configuration.

Exact test path: https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/tests/plugins/test_protections.py

## Proposed project risk layers

1. Data-quality gate: stale feed, sequence gap, missing book, bad timestamp or missing equity valuation blocks new entries.
2. Per-position hard risk: maximum loss/size, instrument-specific stop/exit policy and independent position monitoring.
3. Strategy/pair circuit breaker: loss streak, repeated stop exits, cooldown.
4. Portfolio circuit breaker: daily and rolling mark-to-market drawdown, tail risk, concentration and correlated exposure.
5. Capital reservation gateway: atomic shared budget before future send.
6. Execution/reconciliation guard: ambiguous order outcomes remain unresolved; no blind replacement.
7. Independent audit: reconcile balances, positions, fills, fees and realized/unrealized PnL.

No single protection is a substitute for the others. A lock on new entries does not protect an already open position.

## Adoption decision

Adopt as research patterns: separate local/global locks, configurable lookback and cooldown, side-aware filters, separate realized and equity drawdown definitions, explicit threshold semantics and robust test matrices.

Do not copy the fail-open behavior on ValueError or the assumption that a closed-trade count captures current portfolio risk. No Freqtrade code is copied into the project.
