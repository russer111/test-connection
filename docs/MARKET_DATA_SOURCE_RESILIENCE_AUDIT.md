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

`market_data_sources.py` already defines immutable `SourceLineage` and `MarketDataObservation` contracts, including upstream roots, instrument/market/endpoint identity, event and receive timestamps, raw-payload hash, and sequence/trade identifiers. `assess_independent_quorum` rejects unknown lineage and overlapping upstream roots.

`paper_btc_observation_adapter.py` uses persisted source-version lineage for direct `ASSET/BTC` valuation quorum. This is appropriate for conservative BTC mark-to-market valuation. It does not establish executable liquidity, synchronized order-book continuity, or trade-flow coverage.

The gap is therefore not the absence of a generic envelope: it is that `MarketDataQualityReport` still parses Binance-specific status keys and hard-codes Binance identity when binding the quality-checked book quote. The existing generic envelope and its lineage rules are not yet the source-of-truth contract for the execution-quality gate.

### 3. Current failure behavior is conservative

When the required order-book or aggregate-trade evidence is absent or unhealthy, the quality report is blocked. The BTC valuation adapter also blocks when it cannot form the required independent direct-spot quorum. This fail-closed behavior should remain in place while provider diversity is developed.

## Required design before implementing failover

1. Introduce a provider-neutral, explicit source identity contract for each evidence stream (candles, aggregate trades, L2 order book). Do not infer provider identity from a symbol or a display label.
2. Keep source-specific adapters responsible for protocol details, sequence bridging, reconnects, and native timestamps. Normalize only after validating those source-specific invariants.
3. Bind a quality report to the exact selected observations and their immutable provenance: venue/provider, instrument and quote asset, endpoint/method/version, event and receive timestamps, sequence/update identity, and payload hash.
4. Evaluate independent-source diversity using registered upstream roots. Two vendor names backed by the same exchange/API must not count as independent. Unknown lineage must not increase quorum.
5. Define explicit policies for each evidence type. A spot quote quorum may support valuation; an executable-liquidity gate additionally requires a fresh, synchronized L2 book and sufficiently complete trade flow. Do not mix the two.
6. On provider failure, timeout, stale heartbeat, sequence gap, crossed book, or lineage conflict: record the collection attempt and reason, mark the relevant evidence degraded, and block dependent signals. Never silently reuse stale samples or downgrade to a weaker evidence class.
7. Add deterministic tests for provider switch, provider outage, shared-upstream exclusion, unknown lineage, sequence gaps, timestamp skew, quote-currency mismatch, and recovery after a clean resubscription.

## Implementation boundary

- No live execution, exchange-account access, signing, or transaction submission.
- No credentials or Railway deployment/spend.
- No provider should be added to the approved-source registry until its upstream provenance, terms/access conditions, instrument semantics, and failure behavior have been reviewed.
- Do not claim that a second provider is independent until its upstream roots have been verified.
- Keep the existing Binance-specific contract intact until a provider-neutral replacement has equivalent or stronger tests; do not make a permissive fallback as a quick fix.

## Next engineering step

Wire the existing `SourceLineage` / `MarketDataObservation` envelope into the execution-quality evidence path rather than creating a parallel abstraction. Keep source-specific Binance validation in its adapter, then validate the normalized observation and exact provenance at the quality gate. Preserve Binance's current strict validation as the first adapter. Add a second adapter only after its provenance and endpoint behavior have been reviewed. The BTC valuation quorum remains separate from executable-liquidity qualification.
