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
- Registry snapshots are not yet stored in a dedicated database table or pinned
  directly onto `market_source_versions`. The valuation evidence snapshot records
  the registry version/digest used. A dedicated immutable registry persistence and
  source-version pinning layer remains a separate future hardening step.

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


## Persistent snapshot and source-version pinning design — 2026-12-21

The storage audit confirms that `MarketSourceVersion` is already an append-only
source declaration with a unique `(source_id, version)` key and an `entry_hash`.
Its rows must remain unchanged. The next persistence layer is additive and uses
two separate records rather than adding mutable registry columns to that table.

### 1. Immutable registry snapshot record

Proposed table: `canonical_root_registry_snapshots`.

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

Proposed table: `canonical_source_version_pins`.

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

Pin creation is one transaction: load the source row; recompute and compare its
existing `entry_hash`; resolve its exact provider/source/version/root binding
through the supplied registry; persist or verify the immutable registry
snapshot; then insert the pin. A source must never be pinned from caller-supplied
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
