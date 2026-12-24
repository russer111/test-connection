# Order submission ambiguity and reconciliation safety

Research date: 2026-12-25. Source-backed design reference and isolated original prototype. Not connected to execution.

## Pinned NautilusTrader evidence

Revision: d0439428ccd48fc9440e75405822e468923edfcd.

- Risk engine source: https://github.com/nautechsystems/nautilus_trader/blob/d0439428ccd48fc9440e75405822e468923edfcd/crates/risk/src/engine/mod.rs
  Blob: fbfff3a0c23ddc201c14ba441e7c0b1e7a5b9d51
- Reconciliation source: https://github.com/nautechsystems/nautilus_trader/blob/d0439428ccd48fc9440e75405822e468923edfcd/crates/execution/src/reconciliation/mod.rs
  Blob: 530e4886c97ab16e0475c9d2e13e052577a69118
- Execution policies: https://github.com/nautechsystems/nautilus_trader/blob/d0439428ccd48fc9440e75405822e468923edfcd/docs/concepts/execution/policies.md
  Blob: 7820c764d91489c8a12da50932a494d72cdc3691
- Runtime reconciliation: https://github.com/nautechsystems/nautilus_trader/blob/d0439428ccd48fc9440e75405822e468923edfcd/docs/concepts/execution/reconciliation_runtime.md
  Blob: 5807db4c9114c1cdd2f60cdc21825d422c6429ec

Confidence: source-verified for the two Rust files; documentation-verified for the policies and runtime reconciliation. This is a selected-file review, not a complete framework security audit.

## Findings worth preserving

### 1. Reservations prevent concurrent overspend

The risk engine stores per-order reservations. It holds free-balance exposure for orders already sent but not yet reflected in account snapshots, replaces a reservation when that order is re-checked, and releases it only when cached order state reflects the reserved exposure. Position-reducing checks also account for open leaves quantities and existing reserved position quantity.

Project adaptation: the future Risk Gateway must reserve budget atomically before an order intent can leave the process. A quote check alone is not enough: two strategies can both observe the same free balance and overspend unless reservations are shared and concurrency-safe.

### 2. Trading state has distinct modes

Nautilus documents progressively restrictive states:
- ACTIVE: ordinary submit/modify/cancel/query.
- REDUCING: eligible individual reduce-only submissions plus cancel/query.
- HALTED: cancel/query only; even protective stops are denied.

A platform must separately specify (a) stop new risk, (b) allow only verified risk-reducing orders, and (c) full halt. HALTED can prevent exits too; it is not an automatic safe liquidation mechanism.

### 3. No exactly-once order delivery guarantee

Submit/modify/cancel are not guaranteed exactly-once. A request may reach the venue while its response is lost. Repeating a state-changing command is safe only if the venue protocol provides stable request identity/deduplication or idempotent semantics that remain valid for the entire retry window. Otherwise the adapter sends once and retains an unknown outcome until stream/query/reconciliation evidence resolves it.

The reviewed docs identify incomplete adapter conformance: some transient failures can still duplicate commands on specific venues. A framework-level contract does not prove every connector follows it.

Project adaptation: after a network timeout, never classify a submit as rejected merely because the response is absent. Do not send a new replacement while the original could still fill. Retain the original client order ID and query/reconcile it. Same-ID retry is allowed only after venue-specific idempotency is independently proven.

### 4. Local persistence can lag venue transport

The framework docs describe a persistence gap: the cache attempts to enqueue order and origin for persistence, but the write is asynchronous and sending does not wait for durable commit. The venue can receive an order before the local record becomes durable. Startup reconciliation may recover it if the venue reports it, but incomplete venue history can leave insufficient evidence to reconstruct full execution history.

Project adaptation: any future order-intent/outbox record must be durably committed before external send. The send worker must use stable idempotency identity and preserve an append-only attempt/result journal. This is a stricter project requirement, not a claim that the upstream framework is unsafe in every deployment.

### 5. Startup reconciliation must fail closed on explicit mismatches

Startup restores cache and reconciles before actors/strategies start. Explicit position reports, including explicit flat reports, are authoritative. A missing report, null quantity or venue without position reporting is not evidence of flatness. Unresolved explicit position differences prevent strategies from starting. Quantity and entry-average tolerances are checked; matching quantity alone does not clear a material average-price mismatch.

Project adaptation: after restart, no strategy can resume risk-increasing activity until order and position state has been reconciled. "No report" must never be converted into "zero position".

### 6. Fill history and order status are distinct evidence

Reconciliation processes order status, fills and positions in phases. Duplicate trade IDs on an order do not add quantity. Synthetic corrections can align current position quantity/average to an authoritative venue snapshot, but do not prove historical realized P&L. Late fills and incomplete history require explicit handling. FILLED status alone does not prove every execution has been incorporated into the position.

Project adaptation: preserve trade-level fill IDs, fee records and position reconciliation as separate ledgers. Do not reconstruct realized P&L from a status flag or synthetic adjustment alone.

### 7. Runtime retries are bounded, but unresolved does not mean resolved

Runtime reconciliation has separate retry policies for in-flight orders, missing open orders and positions. Under RetainUnresolved, timeouts do not automatically close an ambiguous order; later venue evidence is required. A local timeout resolution is not equivalent to a venue-confirmed cancel/reject. A missing order from one bulk response is not enough to prove a pending cancel/modify outcome.

Project adaptation: keep explicit UNRESOLVED state, surface it to operators, hold dependent risk and preserve recovery budget. Do not turn repeated absence into a fabricated venue outcome.

## Proposed state machine

INTENT_DURABLE -> SUBMIT_ATTEMPTED -> ACKNOWLEDGED | UNKNOWN

- UNKNOWN: hold dependent risk; do not create a replacement; poll/query and reconcile using the same client order ID.
- ACKNOWLEDGED: track order lifecycle and individual trade IDs.
- PARTIALLY_FILLED: retain filled quantity and fees; remaining leaves can still execute.
- CANCELED/REJECTED: only authoritative venue evidence permits a replacement for the verified unfilled remainder.
- FILLED: independently reconcile all fills, fees and resulting position before declaring strategy state consistent.
- Restart: restore durable intent/outbox, fetch venue order/fill/position reports, deduplicate fills, reconcile positions; if material ambiguity remains, do not resume risk-increasing activity.

## Original isolated prototype

- prototypes/reconciliation_guard.py models ambiguity, trade-ID deduplication, overfill rejection, authoritative status resolution and replacement gating using Python standard library and Decimal.
- prototypes/test_reconciliation_guard.py tests the safety invariants.
- This is not a network client, database implementation or production execution component.

## Required tests before any adoption

1. Submit accepted by venue but response lost.
2. Submit rejected locally before wire send.
3. Venue accepted but local persistence fails before commit.
4. Restart with an order present at venue but missing locally.
5. Missing bulk order report with incomplete venue coverage.
6. Duplicate trade ID, duplicate report and same ID with conflicting quantity.
7. Partial fill followed by cancel; replacement must use only confirmed remainder.
8. Cancel request times out while the original order can still fill.
9. Fill arrives after synthetic position correction.
10. Explicit venue flat report vs missing/null position report.
11. Position quantity matches but average entry differs beyond tolerance.
12. Multiple strategies reserve capital concurrently.
13. HALTED vs REDUCING: verify emergency behavior is explicit and not conflated.
14. Adapter-specific idempotency contract expires during retry window.

## Adoption decision

Adopt as design requirements: durable intent before future send, stable client order identity, explicit UNKNOWN/UNRESOLVED state, no unsafe blind retries, no replacement while original may fill, trade-ID dedup, separate order/fill/position reconciliation, atomic capital reservations, and fail-closed restart.

Prototype only: included standard-library state model and test matrix.

Not approved: live order send, automatic cancel/replace, or direct reuse of NautilusTrader code.
