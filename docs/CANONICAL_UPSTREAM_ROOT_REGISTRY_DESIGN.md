# Canonical upstream-root registry — design boundary

Status: registry resolution is wired into the read-only BTC quorum and valuation collector. No production source mapping is approved by this document.

## Why this exists

The project currently stores upstream lineage in multiple contracts. Examples include
legacy domain-style declarations (such as `binance.com`) and typed namespaced IDs
(such as `exchange:binance`). String equality cannot safely establish equivalence,
and treating both spellings as separate roots could manufacture quorum independence.

## Registry contract

The first isolated implementation lives in
`src/bot/canonical_source_registry.py`. It provides:

- immutable, explicitly versioned registry snapshots;
- a deterministic SHA-256 digest over canonical roots, aliases, review metadata,
  and source-version bindings;
- namespaced canonical root identifiers;
- provider-scoped aliases with explicit status, reviewer, review time, and evidence refs;
- exact binding of each declared root to a source ID, source version, provider ID,
  and canonical root;
- fail-closed resolution: unknown roots, missing bindings, wrong provider/version,
  pending aliases, and rejected aliases cannot resolve;
- deduplication when multiple declared spellings resolve to the same canonical root.

Alias targets must be canonical roots directly. Alias-to-alias chains are not supported,
which removes alias cycles and makes resolution deterministic.

## Important boundaries

- A registry mapping is a reviewed lineage assertion, not proof of factual ownership,
  operational independence, data integrity, or price truth.
- A provider label is not an upstream root.
- A source-version entry hash protects the recorded declaration against silent mutation;
  it does not canonicalize or validate the truth of that declaration.
- Raw historical `upstream_ids` remain unchanged. No migration or backfill is performed.
- Legacy Binance market-flow quality checks continue to require their existing
  `binance.com` contract. This work does not rewrite or loosen those checks.
- No production alias mappings are approved by the test fixtures. Test-only example
  mappings must never be copied into runtime configuration.
- The registry is supplied explicitly to the BTC observation adapter and paper
  valuation collector. If it is absent, source observations are excluded and a
  position-bearing BTC valuation cannot be persisted.
- The adapter resolves each source-version declaration before constructing
  `MarketDataObservation`; only canonical roots enter quorum comparison.
- Selected quorum evidence records both the raw declared roots and canonical roots,
  plus the exact registry version and digest. The valuation layer rejects missing,
  malformed, or mixed registry attestations and verifies that the quote's aggregate
  roots equal the union of constituent canonical roots.
- Immutable registry snapshots and source-version pins are stored in dedicated
  append-only tables. Pins reference the exact source-version entry hash and exact
  registry version/digest. BTC quorum requires a valid persisted pin; an in-memory
  registry mapping alone is insufficient.

## Next gated integration steps

1. Define a reviewed, immutable runtime registry configuration and its controlled
   loading/rollback procedure; do not generate mappings automatically from observed data.
2. Persist registry snapshots or immutable registry references and pin the version/digest
   used for each source-version declaration, without rewriting historical rows.
3. Recompute and verify the binding on read; a mismatched registry digest or binding
   must exclude the observation.
4. Add migration, rollback, old-row compatibility, alias-conflict, tamper, and
   SQLite/PostgreSQL tests before enabling any production registry configuration.
5. Keep approved-source allowlists separate from lineage canonicalization. A correct
   alias mapping does not automatically approve a source for use.

The integration changes only the read-only BTC paper valuation evidence path. It does
not alter market collectors, legacy market-data quality gates, execution permissions,
or live-trading behavior.


## BTC quorum integration — 2026-12-21

- `build_btc_quorum_evidence` now requires an explicitly supplied registry to resolve
  each persisted source-version's declared upstream roots. Without one, all affected
  observations are excluded as `canonical_root_registry_unavailable`.
- Unknown, pending, rejected, mismatched provider/source/version declarations are
  excluded as `canonical_root_unresolved`; no pass-through to raw IDs exists.
- Only canonical root IDs are supplied to `assess_independent_quorum`. Original
  declarations remain separately attached to the evidence for audit.
- Every selected constituent carries the same registry version and SHA-256 digest.
  BTC valuation validates that all constituents share one attestation, that their
  roots are namespaced canonical IDs, that there is no overlap, and that the
  aggregate quote root set exactly matches the constituent union.
- The paper valuation collector accepts an optional registry, but a position-bearing
  valuation with no registry is blocked before persistence. Cash-only BTC portfolios
  remain valuatable without market-source evidence.
- The implementation does not add a production registry file or approve any real
  source. Test fixtures use synthetic roots only. Registry snapshot persistence and
  immutable source-version pinning remain outstanding.


## Persistent snapshot and source-version pinning implementation — 2026-12-21

The storage audit confirms that `MarketSourceVersion` is already an append-only
source declaration with a unique `(source_id, version)` key and an `entry_hash`.
Its rows must remain unchanged. The next persistence layer is additive and uses
two separate records rather than adding mutable registry columns to that table.

### 1. Immutable registry snapshot record

Implemented table: `canonical_root_registry_snapshots`.

- `registry_version`: positive integer primary key.
- `registry_sha256`: 64-character lowercase digest; unique and also part of a
  composite unique key with `registry_version`.
- `snapshot_payload`: complete canonical JSON snapshot, including canonical
  roots, aliases, review metadata, and exact source-version bindings.
- `created_at`: timezone-aware UTC persistence time.
- `created_by`: explicit operator/service identity; never inferred from an alias
  reviewer field.

Insertion must reconstruct the registry from the supplied payload, validate it
through `CanonicalRootRegistry`, and recompute the digest before writing. A
replayed version is accepted only when both digest and canonical payload match
exactly. A reused version with different content is rejected. No automatic
"latest registry" activation is permitted: runtime must receive an explicit
version and digest.

### 2. Immutable source-version pin

Implemented table: `canonical_source_version_pins`.

- Composite foreign key to `market_source_versions(source_id, version)`.
- Composite foreign key to the exact registry snapshot
  `(registry_version, registry_sha256)`.
- Copy of the source row's `entry_hash`, so a later read can verify that the
  source declaration being resolved is still the exact declaration that was
  pinned.
- Exact declared roots and resolved canonical roots as separate JSON arrays.
- A deterministic `pin_sha256` over source identity/version, source entry hash,
  registry version/digest, declared roots, and canonical roots.
- UTC `pinned_at` and explicit `pinned_by`.
- Unique `(source_id, source_version)`: one immutable registry pin per source
  version. A changed lineage declaration or a reviewed correction requires a
  new source version and a new pin; it must not rewrite the old pin.

Pin creation is one transaction after the exact registry snapshot has already
been persisted: load the source row; recompute and compare its existing
`entry_hash`; load and verify the exact snapshot version/digest; resolve its
exact provider/source/version/root binding; then insert the pin. Snapshot
persistence and pin creation are separate explicit operations. A source must never be pinned from caller-supplied
provider/root values that differ from the stored source row.

### 3. Read-time verification and fail-closed behavior

Before an observation can contribute to BTC quorum:

1. Load the source-version row and its pin.
2. Recompute the source declaration hash and compare it with both the source
   row and pin.
3. Load the exact registry version/digest named by the pin; recompute the
   canonical snapshot digest and reconstruct the registry.
4. Re-resolve the stored source declaration and compare the resulting canonical
   roots with the pinned canonical roots.
5. Verify the pin digest and the registry attestation carried by the observation.
6. Only then pass canonical roots to the quorum evaluator.

Missing pins, missing snapshots, digest mismatches, malformed payloads, stale
source declarations, or changed resolution results exclude the observation.
There is no fallback to raw upstream strings or a newer registry version.
Existing legacy rows remain readable for research but are not silently backfilled
or promoted into BTC quorum.

### 4. Migration and compatibility gates

- Additive migration only; do not alter or backfill
  `market_source_versions`, raw observations, or legacy Binance provenance.
- Both SQLite and PostgreSQL must enforce primary/unique/composite foreign-key
  constraints used by the two tables.
- Downgrade may drop only the new tables; it must not touch source declarations
  or observation history.
- Tests must cover exact replay, same-version/different-payload conflict,
  wrong registry digest, wrong source entry hash, altered snapshot JSON,
  missing pin, alias approval/rejection, source-version mismatch, and
  SQLite/PostgreSQL transaction behavior.
- Registry alias review is still separate from source approval. Persisting a
  valid pin does not itself add a source to the BTC approved-source allowlist.
- The first implementation remains read-only and Paper Trading only; no
  collector startup, live execution, or transaction capability is introduced.

This section is an implementation contract, not production approval. No real
provider mapping is approved and no runtime registry is activated by these
storage design decisions.


## Implementation status — 2026-12-21

- Migration `0036_canonical_registry_pins` creates both append-only tables with
  composite foreign keys to the exact source version and registry snapshot.
- `CanonicalRegistryStore.persist_snapshot` validates and stores deterministic,
  immutable registry snapshots. Same-version replay is accepted only for identical
  content; conflicting content and digest collisions are rejected.
- `pin_source_version` requires a previously persisted exact snapshot, validates
  the immutable source entry hash, resolves the exact source/provider/version/root
  binding, and creates one immutable pin per source version.
- `verify_source_version_pin` rechecks source, snapshot, resolution and pin hashes
  at read time. Invalid or missing pins return no attestation.
- BTC quorum now requires this persisted verification in addition to the explicit
  in-memory registry resolution. Missing pin storage, missing/invalid pins, or
  mismatched attestations exclude the source.
- CI migration smoke checks now expect revision
  `0036_canonical_registry_pins`.
- The implementation remains unverified by CI after the latest integration
  changes; do not treat it as complete until SQLite/PostgreSQL tests, lint, backup
  restore, and deployment smoke steps pass on the same commit.
- No production source mappings have been approved. A valid lineage pin does not
  add a source to the separate approved-source allowlist.


## BTC valuation persistence-boundary pin revalidation — 2026-12-21

The BTC valuation collector now performs a second persisted-pin verification
after valuation has been computed and immediately before creating a snapshot.
For every selected source it compares the stored pin digest, registry version
and digest, declared roots, and canonical roots with the evidence used by the
adapter. If a pin is missing, invalid, or has changed between collection and
persistence, the snapshot is not written. This is a second fail-closed boundary,
not a replacement for the adapter's initial verification.

Cash-only BTC portfolios have no quote evidence and remain independently
valuatable without a registry-pin store. Position-bearing valuations still
require both the canonical registry and verified persisted pins.



## Atomic BTC snapshot pin verification — 2026-12-21

The collector's second pin check was not, by itself, an atomic persistence
boundary: it used a separate database session from the subsequent snapshot
insert. A pin could theoretically be changed between those operations.

The final storage method now independently verifies every selected source
version pin inside the same transaction that inserts the BTC valuation
snapshot. It checks the source entry hash, exact registry snapshot digest,
reconstructed source-version binding, declared roots, canonical roots, and
pin digest against the evidence embedded in the valuation. A missing,
malformed, changed, or mismatched pin aborts the transaction and prevents
snapshot creation.

The verification query requests row locks for the pin, source-version, and
registry-snapshot rows on databases that support them (including PostgreSQL).
The collector-level pre-check remains useful for early rejection and clear
diagnostics, but it is no longer the final persistence control.

A regression test mutates the persisted pin digest before the storage call and
asserts that the snapshot is rejected and no history row is written. SQLite
and PostgreSQL CI must pass on the same final commit before this control is
considered verified.

This is still an application-level integrity control, not protection against
a privileged database operator who can alter schema, disable constraints, or
rewrite the database outside the application. No production lineage mapping
is approved by this change.


## Raw BTC quote observation integrity — 2026-12-21

The BTC valuation evidence chain now verifies the persisted spot observation itself, not only its source-version lineage and canonical source pin.

- On retrieval, the research store recomputes the raw JSON payload SHA-256 and the deterministic observation event key from source ID/version, normalized instrument, spot market type, UTC event time, sequence/trade identity, revision, exact lossless price text, and payload digest.
- The stored base/quote asset fields must agree with the instrument. The query-friendly fixed-scale numeric price is checked for positive finiteness; price_exact remains authoritative so database numeric scale cannot silently round the evidence used for valuation.
- BTC quorum excludes observations whose raw payload digest or event identity does not verify. Selected evidence carries the event key, instrument, event time, exact price, and raw payload digest.
- Immediately before a BTC valuation snapshot is inserted, the storage layer locks and re-verifies every selected observation in the same transaction as the snapshot write. It compares source identity, instrument, event time, exact price, and payload digest against the valuation evidence. Any mismatch aborts the transaction.
- Regression tests cover tampering before quorum selection and after selection but before snapshot persistence. These checks detect inconsistent or partial out-of-band mutation; they do not claim protection against an administrator who can rewrite the database and all associated hashes coherently.


## BTC portfolio accounting reconciliation at persistence boundary — 2026-12-21

The final BTC valuation snapshot guard now independently recomputes each valued position before accepting its source evidence and writing the immutable snapshot. It requires exact positive integer position counters, unique non-empty asset identities, finite positive quantity/price/market value/cost basis, and checks:

- `quantity × price_btc = market_value_btc`;
- `market_value_btc − cost_basis_btc = unrealized_pnl_btc`;
- sum of position market values equals portfolio `market_value`;
- sum of position unrealized P&L equals portfolio `unrealized_pnl`;
- `cash_balance + market_value = equity`.

All recomputation uses Decimal arithmetic at precision 80. The persistence boundary does not trust aggregate totals supplied by the valuation caller. Regression tests cover independently inconsistent per-position market value and P&L, and existing transaction-boundary fixtures now carry complete reconciled position records. This remains a paper-only BTC valuation path; no execution capability is added.

## BTC valuation bound to the persisted paper ledger — 2026-12-21

A BTC-denominated valuation snapshot is now checked against the actual paper portfolio inside the snapshot transaction. The guard locks the portfolio row, requires an active BTC account and exact cash-balance agreement, then compares the submitted position set, quantities, and average-cost basis against persisted `PaperPosition` rows. A caller cannot turn a portfolio with open positions into a cash-only report by submitting zero positions.

The paper-fill path also locks the same `PaperPortfolio` row before it changes cash or positions, so concurrent fills for one strategy serialize with the valuation boundary on databases that support row-level locks. Position average cost is required to remain positive by the fill accounting path; malformed or duplicate ledger positions fail closed.

The position arithmetic reconciliation (quantity × BTC price, cost basis and unrealized P&L, and portfolio totals) is evaluated before the separate canonical-market-evidence completeness check. This keeps independent accounting failures observable in their own tests; it does not relax the subsequent requirement for complete, pinned, transaction-verified source evidence before a position-bearing BTC snapshot is persisted. Cash-only BTC snapshots must explicitly report an empty position list and zero position counts.

Regression coverage includes a cash-only report rejected when the ledger contains an open position, and independent arithmetic mismatch cases. These controls remain paper-only and do not authorize order execution.


## Cash-only BTC snapshot boundary — 2026-12-21

A BTC portfolio with no persisted open positions is accepted as cash-only only when
its position metadata is exactly zero/empty and both market value and unrealized
P&L are exactly zero. The equity equation alone is insufficient: without this
guard, a caller could submit nonzero market value while claiming an empty position
list and still produce a self-consistent cash-plus-market-value total. Regression
tests cover fabricated market value, fabricated unrealized P&L, and inconsistent
position counts. The check is performed in the same transaction that locks and
reads the BTC paper portfolio ledger.


## BTC quorum-median persistence boundary — 2026-12-21

The BTC valuation calculation already derives the median from selected source
prices and checks the reported dispersion against the configured basis-point
limit. The persistence boundary now independently repeats that calculation
from the exact `selected_evidence` attached to each valued position.
It requires a consistent eligible report, unique selected source identities,
matching source counts, a valid required-source threshold, and finite positive
source prices. It recomputes the median and maximum absolute deviation in basis
points, checks both against the report and its allowed limit, and requires the
position's `price_btc` to equal that median exactly.

This closes a distinct accounting bypass: previously a caller could retain
authentic selected quote evidence but substitute another position mark, then
recompute market value, unrealized P&L, and portfolio equity so the accounting
still balanced. A regression test exercises that internally consistent but
evidence-inconsistent snapshot; persistence must reject it without writing a
history row. This remains paper-only and does not enable execution.


## BTC valuation history read-boundary integrity — 2026-12-21

BTC valuation history is now fail-closed when read. Before a stored point contributes to the equity curve or drawdown calculation, the reader recomputes the SHA-256 digest of the canonical JSON payload and checks its strategy, snapshot key, currency, and observation timestamp against the database row. It also checks that the nested valuation detail agrees with the canonical top-level accounting values and that equity equals cash plus market value.

The canonical decimal strings in the payload remain the accounting source for history calculations because SQLite NUMERIC affinity can round high-precision values. The separate numeric columns are not treated as an alternate high-precision source. A corrupted, partially rewritten, or internally inconsistent row raises an error; the reader does not silently omit it and thereby understate drawdown.

This detects accidental or uncoordinated payload/row mutation. A plain SHA-256 digest is an integrity check, not an authentication mechanism against an actor able to rewrite both payload and digest. Source lineage and raw quote evidence are independently pinned and checked at snapshot-write time; this history-read guard does not claim to re-run the full market-data quorum against live source records.


## BTC valuation history source-evidence revalidation — 2026-12-21

For BTC-denominated snapshots with open positions, history reads now go beyond the snapshot JSON digest. Before a point contributes to the equity curve or lifetime drawdown, the reader rechecks each selected source observation against the append-only raw spot observation record, recomputes its raw payload/event identity, and verifies the exact source-version pin and canonical registry snapshot again. It also recomputes each asset's quorum median and price dispersion from the selected constituent prices and checks the position mark against that median. Evidence timestamps later than the valuation timestamp are rejected.

This is a historical integrity/reproducibility check against the retained evidence and registry records. It does not claim that a historical quote remains fresh relative to the present, nor does it re-run a provider's original network request. Historical freshness remains relative to the valuation timestamp and its configured collection policy; persisting that policy alongside each valuation is a separate follow-up if it is not already represented in the evidence metadata. If any retained evidence or pin no longer verifies, the history read fails closed rather than silently dropping the point.

## BTC valuation freshness revalidation at persistence and history boundaries — 2026-12-22

The collector already evaluates quote age relative to the requested valuation timestamp. The storage boundary previously checked source observation identity and rejected event times later than the snapshot, but did not independently enforce the configured maximum quote age. The history reader likewise checked that evidence was not from the future, but did not reapply the historical age limit.

Both boundaries now require the valuation's exact positive-integer `max_quote_age_seconds` and independently validate every selected constituent event time against the snapshot's own `observed_at`. A quote is rejected if it is in the future or older than the configured window. This is intentionally snapshot-relative: an old quote can remain valid evidence for an old snapshot if it was fresh at that snapshot time, while it cannot be reused as fresh evidence for a later valuation.

A shared validation helper is covered at the exact age boundary, one second beyond the boundary, the snapshot timestamp, future timestamps, invalid policy values, and naive timestamps. The collector's normal freshness checks remain in place; this adds independent persistence and replay checks rather than replacing them.

## BTC quorum dispersion policy authentication remains outstanding — 2026-12-22

The current `max_deviation_bps` value is caller-configurable (bounded by a hard 10,000 bps sanity ceiling) and is recorded with each quorum report. Storage and history recompute the actual dispersion and verify it does not exceed the recorded limit. However, that proves arithmetic consistency, not that the chosen limit was authorized by a reviewed risk policy. A caller able to select a wider threshold can currently choose a value below the ceiling.

Do not treat the 10,000 bps ceiling as an acceptable trading policy or as authentication. Before position-bearing BTC valuations are enabled beyond controlled development/testing, bind each valuation to an immutable, versioned, reviewed quorum-dispersion policy (policy ID, version, canonical digest, allowed threshold, and approval/provenance). The adapter, collector, persistence boundary, and history replay must all verify the same policy attestation. Do not silently hard-code a new financial threshold or infer approval from the existing default of 50 bps. Until that work is complete, this remains a documented limitation and the system stays paper-only.
