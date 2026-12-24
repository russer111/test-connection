# GAP-009 — risk authorization is not bound to ledger fill fields at the storage boundary

**Status:** SOURCE-VERIFIED / reproducible gap by code-path inspection; no live or production impact observed.  
**Severity:** P1 for paper-accounting integrity and validity of demo statistics; not evidence of live-order exposure.  
**Scope:** research branch snapshot `a12f673c9140705865cecdaeef7d77636110b946`.

## Finding

`PaperExecutionController.execute_once` calculates a SHA-256 intent fingerprint over strategy, venue, symbol, side, quantity, reference price, estimated fee/slippage, risk event key, fill event key and the market observation. `evaluate_and_record_risk_decision` stores this value as `intent_fingerprint` in the risk-audit payload. The ordinary controller path also checks that the risk event was persisted and that its decision permits a simulated entry.

However, `simulate_and_record_paper_fill` calls `MarketStore.record_paper_fill` with the risk event key and ID plus ledger fields, but does not pass the fingerprint. The storage method then verifies that:
- a risk event exists with the supplied ID and key;
- its state is `NORMAL`;
- its payload strategy matches the fill strategy;
- its decision allows new simulated entries.

It does **not** compare the persisted `intent_fingerprint` with the asset, quote currency, side, quantity, price, fee or fill event key being written. The ledger's `payload_hash` protects idempotent reuse of the *same ledger event key* after its first write; it does not bind a new ledger event to the exact order that the risk event authorized.

Therefore a caller that invokes the storage method directly with a valid NORMAL risk event for the same strategy can submit different ledger fields under a new fill event key, subject only to ordinary portfolio/cash/position checks. This is a storage-boundary authorization gap. The reviewed controller path is stricter, but that restriction is not independently enforced by the persistence boundary.

## Source evidence

- `src/bot/paper_controller.py` — blob `30296f0fc84523a387e5c9ed79cd1627ecd71b9d`: builds `_intent_fingerprint(proposal, market, fill_key)` and passes it into risk evaluation.
- `src/bot/risk_runtime.py` — blob `4291375492486ca8845b574c73e6fa2d30923dcd`: validates digest shape and persists it in risk event payload.
- `src/bot/paper_ledger.py` — blob `3b3c6de77197afcefbdcb89f209d51cc66a969fb`: passes risk event key/ID and ledger fill fields to storage, without the fingerprint.
- `src/bot/storage.py` — blob `4041df2d5db7f4ea1afd2e987ab64d9941886c3b`: `record_paper_fill` checks event ID/key, NORMAL state, strategy and allow flag; no fingerprint comparison is present.
- `tests/test_paper_controller.py` — blob `c061a32cbace4eee1192f8a073528672721e9175`: tests controller-level replay with changed proposal and fill key; these exercise the controller/risk-event-key path, not a direct storage-boundary mismatch.
- `tests/test_paper_ledger.py` — blob `849d2ec81348b08c703e2231ba89e663ddddd438`: tests matching risk authorization, strategy mismatch, insufficient cash/position and ledger event-key reuse. No test binds the risk event's intent fingerprint to the fill fields.

## Why this matters

Paper trading is a measurement system. If ledger fills can be recorded under a risk authorization that was created for a different order, paper P&L, strategy statistics, risk attribution and later acceptance decisions can become invalid even though the controller's normal route currently rejects changed-intent replays. This finding does not establish a live trading vulnerability: the reviewed paper controller has no exchange client, signing capability or live-order path.

## Recommended repair — proposal only, not applied

1. Define a versioned canonical **ledger-fill authorization digest** over fields the storage boundary can independently reconstruct: strategy ID, asset, quote currency, side, quantity, price, fee, risk event key and fill event key.
2. Persist that digest and its schema version in the immutable risk event alongside the broader market-bound intent fingerprint.
3. In `record_paper_fill`, recompute the ledger-fill digest from normalized values inside the transaction and compare it with the persisted authorization before mutating portfolio/position/cash.
4. Reject missing, malformed, legacy-unbound or mismatched digests. Do not silently downgrade to the old strategy-only check.
5. Keep the existing event-key payload-hash idempotency check; it solves a different problem.
6. Add direct-store negative tests that reuse a valid NORMAL risk event while changing, one at a time: asset, quote currency, side, quantity, price, fee and fill event key. Assert rejection and zero ledger/cash/position mutation. Add exact-match replay and concurrent duplicate-key tests.

Do not simply pass the controller's existing full intent fingerprint through as an unchecked argument: if storage cannot independently derive the digest from the persisted authorized order fields, a caller could pair an arbitrary fill with a copied digest. The persistence boundary must compare canonical data it can reconstruct itself.

## Validation limits

This is a source-level finding from the exact research-branch snapshot listed above. The current environment does not have a byte-for-byte repository checkout or PostgreSQL service, and no new executable reproduction or CI run was performed for this finding. The proposed repair has not been implemented. No canonical production code, schema, Railway resource, secret, wallet or live execution path was changed.
