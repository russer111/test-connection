# BTC quorum risk-policy registry — design and enforcement contract

Status: proposed design for review and implementation planning. It is not a production approval. No numerical risk thresholds are approved by this document. Position-bearing BTC valuations remain blocked unless they are bound to an explicitly approved immutable policy.

## 1. Problem and safety boundary

The current BTC quorum path accepts caller-supplied values for:
- `required_sources`;
- `max_quote_age_seconds`;
- `max_future_skew_seconds`;
- `max_deviation_bps`.

The adapter validates the shape and broad sanity bounds of these values, and downstream valuation/storage code rechecks parts of the evidence. That does not establish that the values themselves were reviewed or authorized. In particular, the existing `50` bps default is a development default, not an approved financial-risk threshold. The 10,000 bps ceiling is only a sanity bound and must never be treated as policy approval.

The canonical upstream-root registry answers *which declared roots resolve to the same lineage identity*. It does not answer *which quorum and freshness limits are authorized*. Keep these as separate immutable registries with separate digests and approval evidence.

This design is limited to read-only BTC paper valuation. It does not authorize trade proposals, order placement, wallet access, signing, transaction broadcast, or live execution.

## 2. Policy record

Introduce an immutable, versioned BTC quorum policy record with at least:

- `policy_id`: stable, namespaced identifier;
- `policy_version`: positive exact integer;
- `policy_scope`: explicit `production` or `test`;
- `required_sources`: exact positive integer;
- `max_quote_age_seconds`: exact positive integer;
- `max_future_skew_seconds`: exact non-negative integer;
- `max_deviation_bps`: canonical finite positive decimal text;
- `approval_status`: `approved`, `pending`, or `rejected`;
- `approved_by`: explicit reviewer/operator identity when approved;
- `approved_at`: timezone-aware UTC timestamp when approved;
- `approval_evidence_refs`: non-empty, auditable references to the review/decision;
- `created_at` and `created_by`;
- deterministic canonical JSON payload and SHA-256 digest.

The digest must cover every policy field, including scope, all thresholds, approval state, reviewer, approval time, and evidence references. Decimal values must be serialized canonically; no float conversion is permitted. Booleans must not pass as integers. Unknown fields and non-canonical payloads must be rejected.

A changed threshold, approval, reviewer, or evidence reference creates a new policy version and digest. Existing versions are never updated in place. Do not silently activate a newer policy; runtime receives an explicit policy ID, version, and digest.

A policy marked `pending` or `rejected` cannot authorize a position-bearing valuation. A production valuation must use a production-scoped approved policy. Test-scoped fixtures must remain visibly test-scoped and must not be promoted or loaded as production policy.

## 3. Persistence and immutable valuation pin

Add append-only storage for policy snapshots and an immutable per-valuation policy pin.

Policy snapshot persistence must:
1. validate and canonicalize the complete policy;
2. recompute the SHA-256 digest;
3. accept exact replay only when identity, digest, and canonical payload match;
4. reject same-version content conflicts and digest collisions;
5. require explicit creator and approval provenance;
6. never infer approval from a default, environment variable, test fixture, or source allowlist.

For each position-bearing BTC valuation, persist a pin in the same database transaction as the valuation snapshot. The pin must bind:
- valuation snapshot identity/key;
- policy ID and version;
- exact policy digest;
- the full set of policy values used by the adapter and valuation;
- a deterministic pin digest.

The transaction must lock/read the exact immutable policy row where supported, reconstruct and revalidate its digest and approval state, compare the pinned values with the valuation/evidence, and only then write the valuation and pin. Missing, changed, pending, rejected, wrong-scope, or mismatched policies abort the transaction. No fallback to current defaults or a different policy version is allowed.

Cash-only BTC portfolios have no market-price quorum and may retain their existing cash-only valuation path; they must not be represented as if a market policy was applied.

## 4. End-to-end enforcement

The same exact policy attestation must flow through every layer:

1. **Runtime/collector:** require an explicit policy object or exact persisted policy reference. Do not accept independent loose threshold arguments as authoritative configuration.
2. **Observation adapter:** derive quorum count, quote-age, future-skew, and dispersion limits only from the verified policy. Include policy ID/version/digest and the canonical policy values in the evidence report.
3. **Valuation function:** verify the policy attestation is present, internally consistent, and matches the quote/evidence values. It may validate structure and arithmetic, but the persistence layer remains authoritative for approval and storage verification.
4. **Persistence transaction:** independently load and revalidate the exact approved policy snapshot, recompute its digest, compare all policy values and evidence attestations, and atomically pin it with the valuation.
5. **History replay:** load the exact policy version/digest pinned to the historical snapshot, revalidate approval and digest, and reapply all policy checks against the historical snapshot's own `observed_at`. A quote fresh for an old snapshot remains valid evidence for that historical snapshot only; it must not be treated as fresh for a later valuation.
6. **Diagnostics:** report the policy identity and precise block reason without exposing a way to bypass the gate.

The history reader must not use the latest policy or today's policy to reinterpret an old valuation. It must replay the exact policy pinned at write time. If the policy snapshot or pin is missing or corrupted, history verification fails closed.

## 5. Policy values and semantics

- `required_sources` is the minimum number of independently resolved source IDs and canonical upstream roots required by the existing quorum evaluator. It does not override source allowlists or canonical lineage review.
- `max_quote_age_seconds` is evaluated relative to the valuation snapshot's `observed_at`, not the current wall clock during historical replay.
- `max_future_skew_seconds` is applied consistently to event/receive/persistence time checks wherever those timestamps are part of the accepted evidence contract. The exact timestamp semantics must be documented and tested before enabling a policy.
- `max_deviation_bps` is applied to the recomputed median and selected source prices at adapter, valuation, persistence, and history boundaries. A 10,000 bps code ceiling is a parser sanity ceiling only, not a policy default or approval.
- The policy does not approve data sources. The approved-source allowlist and canonical-root registry remain separate prerequisites.

## 6. Migration, compatibility, and tests

Use additive migrations. Do not rewrite existing valuation rows, source-version declarations, canonical-root registry snapshots, or historical raw observations. Existing position-bearing BTC valuation snapshots that predate policy pins must be treated as legacy/unattested: retain raw history for audit, but do not claim they pass the new policy-verification standard.

Required tests include:
- deterministic digest and canonical serialization;
- exact replay accepted; same-version/different-content rejected;
- malformed decimal, float, bool-as-int, naive timestamp, missing reviewer, missing evidence refs rejected;
- pending/rejected/test-scoped policy cannot authorize production valuation;
- changed policy version/digest and tampered snapshot/pin rejected;
- adapter rejects missing or mismatched policy and cannot override thresholds via loose arguments;
- valuation rejects mixed policy attestations across assets;
- storage rejects caller-modified thresholds, missing policy pin, and policy mutation between evidence assembly and write;
- transaction-bound atomic pin verification on SQLite and PostgreSQL;
- history replay uses exact historical policy and historical `observed_at`, not current time/latest policy;
- cash-only BTC behavior remains correct and does not fabricate a market-policy pin;
- backup/restore and migration downgrade/upgrade behavior.

## 7. Implementation order

1. Add the immutable policy value object, canonical serializer, digest, and unit tests.
2. Add append-only policy snapshot and valuation-pin tables plus migration and store operations.
3. Thread one exact policy attestation through adapter, collector, valuation, persistence, and history replay; remove the ability for caller defaults to authorize a position-bearing valuation.
4. Add adversarial/tamper/race tests and SQLite/PostgreSQL coverage.
5. Update project status and CI evidence. Keep PR #34 Draft and unmerged until explicitly instructed otherwise.

No numerical threshold is selected here. The implementation must fail closed until an explicitly reviewed production policy is supplied and persisted.


## 8. Implementation status — 2026-12-22

Implemented on `feature/btc-paper-valuation-history`:
- frozen policy value object with strict integer/decimal/time validation, canonical JSON, and deterministic SHA-256;
- append-only policy snapshot table and immutable valuation-pin table (migration `0037_btc_quorum_risk_policy`);
- exact-version policy persistence/replay checks and transactional pin verification;
- collector requires a persisted, production-scoped approved policy for position-bearing valuations; caller-supplied threshold overrides must match the policy exactly;
- adapter, valuation, persistence, and history replay carry and recheck required-source count, quote age, future skew, and dispersion bounds;
- direct BTC snapshot persistence inserts the valuation and policy pin in one transaction; history replay verifies the same historical policy pin;
- cash-only BTC valuations remain available without inventing a market-policy pin.

Safety limitations retained deliberately:
- No production policy or numerical threshold has been approved or persisted. Existing 50 bps / 180 seconds / 3-source values remain development/test defaults only.
- Approval actor and evidence references are stored as auditable declarations; this code does not yet authenticate the reviewer's identity cryptographically or enforce a separate portal approval role. Production policy creation must remain an operator-controlled action until that approval workflow is implemented.
- Position-bearing writes through the separate BTC observer-cycle atomic writer remain disabled. That path does not yet share the full ledger, quorum, source-pin, and raw-observation transaction-boundary validator used by direct snapshot persistence. Cash-only observer cycles remain supported.
- Existing legacy position-bearing BTC snapshots without policy pins are retained for audit but do not pass the new policy-attested history verification.

CI must pass on the final implementation commit before this status is treated as verified. PR #34 remains Draft and unmerged.
