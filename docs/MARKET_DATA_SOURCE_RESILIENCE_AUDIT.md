# Market-data source resilience audit

Date: 2026-12-21
Scope: read-only audit of the BTC market-data quality gate and persisted-source quorum on PR #34.

## Confirmed findings

### 1. The BTC execution-quality evidence contract is Binance-specific

`src/bot/market_data_quality.py` currently accepts only `BTCUSDT`. Its quote-binding check requires all of the following:

- venue: `binance`
- source: `binance_spot_diff_depth`
- symbol: `BTCUSDT`
- quote currency: `USDT`

The parser also requires the flow order-book sample to identify Binance and the Binance diff-depth source. Consequently, a healthy alternate venue cannot currently satisfy this quality contract, even if it supplies a valid, fresh, synchronized BTC/USDT book and trade flow. The observed HTTP 451 therefore has no implemented order-book failover path in this gate.

This is not a reason to weaken the gate or to relabel an alternate feed as Binance. A source change must retain its actual venue, instrument, quote currency, event time, sequence identity, and provenance.

### 2. A provider-neutral lineage envelope already exists, but is not wired into execution quality

`market_data_sources.py` defines immutable `SourceLineage` and `MarketDataObservation` contracts for persisted spot-price observations. `MarketDataObservation` is price-centric: one positive price plus lineage, event/receive/persist times, raw-payload hash, and optional sequence/trade IDs. `assess_independent_quorum` rejects unknown lineage and overlapping upstream roots.

`paper_btc_observation_adapter.py` uses persisted source-version lineage for direct `ASSET/BTC` valuation quorum. This is appropriate for conservative BTC mark-to-market valuation. It does not establish executable liquidity, synchronized order-book continuity, or trade-flow coverage. In particular, the existing price observation must not be stretched to represent an L2 book or an aggregate-trade window.

The execution-quality gap has two parts. `MarketDataQualityReport` still parses Binance-specific status keys and hard-codes Binance identity when binding the quality-checked book quote. Separately, `api.py` currently labels the latest stored order-book sample as Binance when constructing flow-health output, while the persisted sample itself does not carry a complete immutable provider/endpoint/upstream provenance record. Thus the current source identity is partly inferred at the API boundary rather than proven by the stored observation. The generic price envelope is not yet a suitable source-of-truth contract for this evidence class.

### 3. Current failure behavior is conservative

When the required order-book or aggregate-trade evidence is absent or unhealthy, the quality report is blocked. The BTC valuation adapter also blocks when it cannot form the required independent direct-spot quorum. This fail-closed behavior should remain in place while provider diversity is developed.

## Required design before implementing failover

1. Add a distinct immutable evidence contract for L2 book samples and aggregate-trade windows. It must carry provider/source ID, `SourceLineage`, instrument, market type, quote asset where applicable, endpoint/method/version, event and receive times, sequence/trade identity, and canonical raw-payload hash. Keep the existing price-only `MarketDataObservation` contract for valuation quotes.
2. Persist this identity with each observation at collection time. API serializers must read the stored identity; they must not manufacture provider identity from the configured collector or symbol. Legacy rows without provenance remain readable for history but are ineligible for a healthy execution-quality report.
3. Keep source-specific adapters responsible for protocol details, sequence bridging, reconnects, and native timestamps. Normalize only after validating those source-specific invariants.
4. Bind a quality report to the exact selected observations and their immutable provenance. Validate source ID, provider, upstream roots, instrument, quote asset, endpoint/method/version, event and receive timestamps, sequence/update identity, and payload hash together.
5. Evaluate independent-source diversity using reviewed upstream roots. Two vendor names backed by the same exchange/API must not count as independent. Unknown lineage must not increase quorum.
6. Define explicit policies for each evidence type. A spot quote quorum may support valuation; an executable-liquidity gate additionally requires a fresh, synchronized L2 book and sufficiently complete trade flow. Do not mix the two.
7. On provider failure, timeout, stale heartbeat, sequence gap, crossed book, or lineage conflict: record the collection attempt and reason, mark the relevant evidence degraded, and block dependent signals. Never silently reuse stale samples or downgrade to a weaker evidence class.
8. Add deterministic tests for provider switch, provider outage, shared-upstream exclusion, unknown lineage, sequence gaps, timestamp skew, quote-currency mismatch, and recovery after a clean resubscription.

## Implementation status (2026-12-21)

The first provenance implementation is now present on the Draft PR branch:

- Binance Spot L2 samples receive a persisted provenance object at collection time. It records source ID, provider, venue, market type, instrument, quote currency, endpoint contract, upstream root, observation/receive timestamps, sequence ID, normalized-sample hash, and a separate provenance-metadata hash.
- The API reads provenance from the stored sample. It verifies both hashes, the stored sequence ID, instrument/quote identity, endpoint contract, observation timestamp, and receive-time freshness before reporting the sample healthy. It no longer assigns a healthy Binance identity solely from the requested symbol.
- Aggregate-trade records now have nullable provenance columns. New known Binance WS/REST rows record source ID, provider, spot market type, endpoint contract, upstream root, ingestion timestamp, and a provenance hash bound to the existing normalized trade payload hash. A REST-to-WS replay upgrade refreshes the provenance identity.
- Alembic revisions 0034_trade_source_provenance and 0035_trade_provenance_hash add the aggregate-trade fields. Existing rows are intentionally left NULL rather than backfilled with inferred lineage.
- The quality gate requires fresh, verified L2 and aggregate-trade provenance. Historical rows without provenance remain available for analytics but cannot satisfy the execution-quality gate. The quality report retains the checked provenance fields and binds the L2 quote to the provenance hashes.

Important limits and next checks:

- The only registered microstructure provider is still Binance Spot. No second provider has been integrated or counted as independent.
- binance.com is the declared upstream root for the reviewed Binance WS/REST paths; WS and REST transports are not independent sources.
- The new code and migrations have been committed to the Draft PR branch, but no CI run has yet been observed for the latest implementation commits. Do not treat this implementation as validated until the full GitHub CI, migration upgrade/downgrade checks, PostgreSQL tests, and smoke tests pass.
- Next: verify migration ordering and idempotent trade provenance on PostgreSQL; add tests for metadata tampering, legacy-row exclusion, mixed REST/WS windows, stale ingestion timestamps, and 451/reconnect recovery. Then review the actual API-to-risk call path to ensure the new report is the only accepted execution-quality evidence.
- This remains read-only/Paper Trading work. It does not enable live execution or authorize transaction signing/sending.

## Implementation boundary

- No live execution, exchange-account access, signing, or transaction submission.
- No credentials or Railway deployment/spend.
- No provider should be added to the approved-source registry until its upstream provenance, terms/access conditions, instrument semantics, and failure behavior have been reviewed.
- Do not claim that a second provider is independent until its upstream roots have been verified.
- Keep the existing Binance-specific contract intact until a provider-neutral replacement has equivalent or stronger tests; do not make a permissive fallback as a quick fix.

## Next engineering step

The first provider-specific provenance path now exists for Binance Spot L2 and aggregate trades; it does not yet create a generic multi-provider adapter or establish a second independent source. Next, run the complete CI and migration checks, add database-tampering and legacy-row exclusion tests, and trace the report through the risk/paper-controller call path. Then design a provider-neutral L2/trade evidence contract only where the current report still lacks required semantics. Keep Binance's strict protocol validation as the first adapter. Add a second adapter only after its upstream roots and endpoint behavior have been independently reviewed. The BTC valuation quorum remains separate from executable-liquidity qualification.
