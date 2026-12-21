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
