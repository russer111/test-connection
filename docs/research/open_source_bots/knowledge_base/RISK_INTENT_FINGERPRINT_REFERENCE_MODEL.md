# Risk intent fingerprint reference model

**Status:** isolated research prototype; not production code.  
**Priority:** P0 / GAP-002.  
**Branch:** `research/knowledge-base-expansion`.

## Objective

Bind a persisted risk approval to the exact order intent that was evaluated, then verify every persisted fill against that intent at the storage boundary. A risk-event ID, strategy ID, and `allowed=true` flag are not enough if the fill can carry different economic attributes.

## Prototype

- `prototypes/risk_intent_fingerprint.py`
- `prototypes/test_risk_intent_fingerprint.py`

The model creates a canonical, sorted JSON representation and SHA-256 digest for:
- intent, portfolio and strategy identity;
- venue, market, side and base/quote assets;
- exact Decimal quantity, limit price and maximum fee;
- fee asset and quote version.

For each fill it checks identity equality, positive finite Decimal amounts, partial/full quantity not exceeding the authorized quantity, BUY/SELL limit-price direction, maximum fee and quote-version identity. It rejects missing/malformed/denied authorization and boolean/non-finite money inputs.

Decimal values are canonicalized without passing through binary float; equivalent spellings such as `0.0100` and `0.01` hash identically. Hashing provides tamper-evident binding, not authentication: the production design must also protect the risk-event row and authorization creation path.

## Important limits / production requirements

1. The prototype is pure Python and in-memory. It does not prove a database transaction is safe.
2. A SHA-256 digest is not a signature or access-control mechanism. Production must recompute from immutable persisted intent fields inside the same transaction that records the fill.
3. The risk decision, intent row, and fill write need a consistent transactional relationship; a fill must not be accepted against a detached or stale risk event.
4. Production must define venue-specific price semantics, market/limit/marketable orders, fee currencies, rebates, partial fills, rounding and quote expiry. This prototype models a conservative limit-price envelope only.
5. For multiple fills, enforce cumulative quantity and cumulative fee limits under a row lock or equivalent serializable/conditional transaction; checking each fill independently is insufficient.
6. Persist canonicalization schema/version and hash algorithm version. Any schema change must invalidate or explicitly migrate old fingerprints.
7. Idempotency must be enforced by a unique fill identity scoped to venue/account/market as appropriate; the prototype's `fill_id` is only required, not stored or deduplicated.
8. No change to canonical production code, DB schema, Railway, secrets, wallets or execution was made. No live execution is authorized.

## Validation status

Source files were committed to the research branch. Automated execution of this new test module has **not yet been verified** in a local runtime or CI. The test file contains adversarial cases for portfolio, strategy, venue, market, side, assets, fee asset, quote version, quantity, price, fee, tampered intent, malformed authorization and Decimal edge cases. Do not mark the prototype as passing until the test command is run and its output recorded.

## Next step

Design GAP-001 separately: shared capital reservation with PostgreSQL transaction locking and concurrency tests. Do not infer database correctness from a Python mock.


## Canonical implementation comparison (verified 25 Dec 2026)

The canonical controller already computes an intent fingerprint and the risk runtime persists it in the risk event payload. The current PaperBroker and `MarketStore.record_paper_fill` validate risk-event ID/key, NORMAL state, strategy and market evidence, but the storage method does not compare the persisted fingerprint against the attributes being recorded in the fill. The existing controller test for changing an order while reusing an event key is a risk-event idempotency test, not a direct fill-boundary fingerprint test.

Therefore the correct adoption target is **not** to add another fingerprint generator. It is to verify the existing persisted fingerprint at the ledger write boundary, with a negative test that bypasses the controller and attempts a mismatched fill against a valid persisted risk event. This must be implemented only after user approval; canonical branch remains unchanged.
