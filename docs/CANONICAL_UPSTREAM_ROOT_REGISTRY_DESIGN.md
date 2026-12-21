# Canonical upstream-root registry — design boundary

Status: isolated foundation only; no source is approved by this document.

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
- The registry is not yet wired into `MarketResearchStore`, persisted source-version
  metadata, or quorum selection. Until that integration is separately implemented
  and tested, the existing BTC valuation path must not be described as protected by
  this registry and no new provider may gain quorum eligibility from it.

## Next gated integration steps

1. Decide how registry snapshots are versioned and loaded from reviewed project data.
2. Persist the registry version and digest alongside each source-version declaration,
   without changing historical rows in place.
3. Recompute and verify the binding on read; a mismatched registry digest or binding
   must exclude the observation.
4. Pass only resolved canonical roots to quorum evaluation. Never union raw aliases
   with canonical IDs.
5. Add migration, rollback, old-row compatibility, alias-conflict, tamper, and
   SQLite/PostgreSQL tests before enabling the integration.
6. Keep approved-source allowlists separate from lineage canonicalization. A correct
   alias mapping does not automatically approve a source for use.

No collector, source quality gate, paper valuation output, execution permission, or
live-trading behavior is changed by this isolated foundation.
