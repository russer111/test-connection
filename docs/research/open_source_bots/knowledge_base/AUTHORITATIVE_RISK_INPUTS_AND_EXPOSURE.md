# Authoritative risk-input provenance and exposure derivation

**Status:** source-verified architecture gap; design only.  
**Priority:** P0 before any unattended paper-strategy rollout; mandatory before live trading is ever considered.  
**Canonical files reviewed:** src/bot/risk_policy.py blob 7ce6eab52b1af4aa52b0cbb9b15d310b9697f6fb; src/bot/risk_integration.py blob 9387d89b41525841f92cc1f9fdfc9968d6aa2909; src/bot/risk_runtime.py blob 4291375492486ca8845b574c73e6fa2d30923dcd; src/bot/paper_controller.py blob 30296f0fc84523a387e5c9ed79cd1627ecd71b9d; src/bot/strategy_performance.py blob 2965ec6c64c81f5dbbba1d4cdfd8adf8729768a7; src/bot/paper_valuation.py blob 3bd8fec90af52a871df12815a8f60dc72bf3d566.

## Positive controls already present

- Risk policy is fail-closed when profile/inputs are missing, malformed, or health booleans are false.
- Drawdown is derived from a chronological positive equity curve, not supplied as a raw percentage.
- Risk runtime probes journal health before evaluation and downgrades a permissive decision if audit persistence fails.
- PaperExecutionController calls reconcile_paper_portfolio and requires both caller's accounting flag and an actual RECONCILED result.
- Market-data evidence is bound to the exact MarketObservation and checked before simulation.

These controls should be retained.

## Gap: daily loss and asset exposure are caller-supplied

PaperRiskContext accepts daily_loss_pct, max_asset_exposure_pct, equity_observations, risk_gateway_healthy and accounting_reconciled from its caller. PaperExecutionController passes daily_loss_pct and max_asset_exposure_pct straight into evaluate_and_record_risk_decision. RiskIntegration explicitly documents that daily loss and exposure remain separately supplied portfolio measurements and are not inferred from the equity curve.

RiskRuntime persists these values, but does not attach source snapshot IDs, observation timestamps, valuation coverage, calculation version or a proof that they were derived from the current authoritative paper ledger. The risk policy checks their numeric range but cannot tell whether they are stale, incomplete or miscomputed.

This is not evidence that the current mock caller is malicious. It is an input-contract gap: the central risk gate has no independent way to distinguish a measured 2% exposure from a caller accidentally passing 0%.

## Gap: equity history freshness

calculate_equity_risk_report validates positive values and strictly increasing timestamps, but has no current-time/max-age requirement. A perfectly valid but old equity curve can still produce a NORMAL drawdown result. Market-data freshness is checked separately, but that does not prove that the account equity/valuation snapshot is current.

## Gap: risk limits do not include order/portfolio notional reservations

RiskManager currently checks data age, best bid/ask validity, spread and an estimated-slippage ceiling. RiskProfile contains drawdown, daily-loss and max-single-asset-exposure thresholds. There is no independent maximum order notional or portfolio-wide reserved exposure in this market-level gate. Cash sufficiency is checked later in the ledger, but cash sufficiency is not a complete risk-budget check. GAP-001 covers the concurrency/reservation requirement.

## Recommended future contract

Replace caller-supplied naked percentages with a typed RiskInputSnapshot:
- portfolio ID, reporting currency and snapshot ID;
- as-of timestamp and maximum age;
- reconciled ledger version/event high-water mark;
- equity, cash, market value and open positions from the same snapshot;
- valuation coverage and per-asset native/reporting-currency values;
- daily starting equity and external cash flows, so daily loss is flow-adjusted;
- source quote IDs, price timestamps, provider lineage and stale/missing flags;
- calculated daily loss, current/max drawdown and maximum asset exposure;
- profile version and calculation version.

The risk engine should recompute or independently verify derived metrics from the supplied immutable snapshot. Missing positions, stale marks, unreconciled ledger, invalid conversion, or incomplete valuation coverage must block new risk.

### Suggested calculations

- Daily loss: flow-adjusted decline from the defined UTC day-start equity to current equity. Deposits/withdrawals/transfers must not be misclassified as trading P&L.
- Single-asset exposure: absolute reporting-currency market value of each asset divided by current equity; use the maximum, not a caller estimate.
- Total gross/net exposure: separate metrics for future margin/derivatives; do not assume spot-only constraints apply to every instrument.
- Order budget: evaluate proposed notional plus all active reservations against portfolio, strategy, asset, currency and venue limits before fill simulation.
- Freshness: the last equity snapshot and every material mark must be inside policy age bounds.

All monetary values and underlying conversion amounts stay Decimal/base-unit exact. Percentages may be rendered as decimals for reporting, but they must be derived from exact source values and carry source provenance.

## Acceptance tests

1. Caller cannot set daily_loss_pct/exposure independently of the immutable snapshot.
2. Missing, stale or incomplete equity snapshot blocks even when the percentage fields are set to safe-looking values.
3. Ledger reconciliation high-water mark must match the valuation snapshot.
4. Daily P&L removes external deposits/withdrawals/transfers correctly.
5. Asset exposure is recomputed from all positions and fresh marks.
6. A missing/stale mark on any material holding blocks full-coverage risk.
7. Order notional and active reservations are checked atomically with portfolio budget.
8. Snapshot/profile/calculation versions and provenance are persisted in the risk event.
9. Replaying the same snapshot and profile yields identical risk inputs.
10. Concurrent updates cannot change the underlying portfolio after the risk snapshot without invalidating the authorization or being caught by the fill-boundary check.

No canonical code, DB schema, Railway, secrets, wallets or live execution changed.


## Precision note

The current EquityPoint contract stores equity as float and calculate_equity_risk_report converts all equity values to float before computing returns/drawdown. PaperEquitySnapshot itself stores Decimal, so a future authoritative risk snapshot should preserve Decimal amounts through valuation and only convert the final bounded percentage for display if necessary. Threshold comparisons near policy boundaries should be deterministic and explicitly rounded/versioned; do not make binary float the authoritative money source.


## Audit confirmation — 2026-12-25

The follow-up review re-fetched the current research-branch implementation and its tests. It confirms the gaps above and adds these concrete details:

1. **Stale equity history can pass the runtime gate.** `calculate_equity_risk_report` validates that timestamps are timezone-aware and strictly increasing, but does not compare the newest timestamp with current time or a configured maximum age. In `tests/test_risk_runtime.py`, the helper `equity_curve` starts at 2026-12-01 and emits hourly points. The test `test_runtime_persists_decision_and_returns_event_id` expects and receives `RiskState.NORMAL` from that historical curve. At the review date (2026-12-25), the entire curve is approximately 22–24 days old. This is direct test evidence that the present contract does not reject stale equity history; it is not evidence of a live incident.
2. **The valuation pipeline is not the risk gate's authority.** `paper_valuation.value_paper_positions` rejects stale/missing provider quotes and withholds complete equity when coverage is incomplete. But `PaperExecutionController.execute_once` passes `risk_context.equity_observations`, `daily_loss_pct`, and `max_asset_exposure_pct` directly to `evaluate_and_record_risk_decision`. The reviewed controller does not load a persisted `PaperEquitySnapshot`/history, compare its ledger high-water mark, or derive those percentages from the same valuation snapshot. The separate valuation safeguards therefore do not, by themselves, establish freshness/provenance for the active risk decision.
3. **Caller-controlled risk percentages are range-checked, not independently verified.** `risk_policy.evaluate_risk_state` rejects non-finite, negative and out-of-range values and compares them with the profile. It has no snapshot ID, source timestamp, valuation coverage or calculation-version input. A safe-looking but stale/understated percentage is not distinguishable from a current authoritative measurement.
4. **No order-notional or reserved-exposure budget is enforced by the current policy.** `RiskManager` checks market-data age, bid/ask validity, spread, quantity/price positivity and estimated slippage. `PaperBroker` calculates notional after those checks, but does not compare it with a configured maximum order notional or remaining portfolio/strategy/asset budget. The paper ledger's cash sufficiency check is not equivalent to an exposure reservation. GAP-001 separately covers atomic reservations and concurrency.
5. **Precision remains a boundary concern.** `EquityPoint.equity` is a float and the drawdown calculation converts equity observations to float. This is acceptable only as a bounded analytics representation, not as the authoritative money ledger; risk inputs should derive from Decimal/base-unit snapshots, with versioned deterministic percentage conversion.

### Re-fetched source and test revisions

- `src/bot/paper_controller.py`: blob `30296f0fc84523a387e5c9ed79cd1627ecd71b9d`
- `src/bot/risk_runtime.py`: blob `4291375492486ca8845b574c73e6fa2d30923dcd`
- `src/bot/risk_integration.py`: blob `9387d89b41525841f92cc1f9fdfc9968d6aa2909`
- `src/bot/risk_policy.py`: blob `7ce6eab52b1af4aa52b0cbb9b15d310b9697f6fb`
- `src/bot/strategy_performance.py`: blob `2965ec6c64c81f5dbbba1d4cdfd8adf8729768a7`
- `src/bot/paper_valuation.py`: blob `3bd8fec90af52a871df12815a8f60dc72bf3d566`
- `src/bot/paper.py`: blob `67c6fb894dd3f8c893135e33aba05f8405df4a24`
- `tests/test_risk_runtime.py`: blob `11fea4a7ead47e120fb2429493eb85f712a7f7ca`
- `tests/test_risk_integration.py`: blob `2c8f8bbd25c5b58be076f5027027ee2767075e02`
- `tests/test_risk_policy.py`: blob `6be6c7d077796aa96c2c254168be183e45fe3788`
- `tests/test_strategy_performance.py`: blob `a8683c13df436411b63447fe23009919e3a96518`
- `tests/test_paper_controller.py`: blob `c061a32cbace4eee1192f8a073528672721e9175`

**Validation boundary:** source/test review only. No tests were executed in this session, no PostgreSQL concurrency test was run, and no production code/schema/CI/Railway/secrets/wallet/live execution was changed.
