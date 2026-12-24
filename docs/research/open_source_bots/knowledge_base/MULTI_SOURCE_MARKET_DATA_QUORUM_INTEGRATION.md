# Independent market-data quorum: integration gap analysis

**Status:** source-verified design and isolated fail-closed wrapper.  
**Priority:** P1 / GAP-006.  
**Canonical files reviewed:** src/bot/market_data_sources.py blob f5c5062d6ce0eacff5969b1596fcd0b66765ccaf; tests/test_market_data_sources.py blob c31280e93ebe33e86caf57ba0aa606a10b1dea2d; src/bot/market_data_quality.py blob 74d81448a8676e04873dc23f3fa73c43524c55da; src/bot/risk_runtime.py blob 4291375492486ca8845b574c73e6fa2d30923dcd; src/bot/paper_controller.py blob 30296f0fc84523a387e5c9ed79cd1627ecd71b9d.

## Positive implementation already present

The canonical source module already contains:
- SourceLineage with explicit upstream root IDs;
- MarketDataObservation with event/receive/persist times, Decimal price, raw payload SHA-256, sequence/trade IDs and revision;
- pairwise-disjoint upstream-root independence checks;
- freshness and future-skew exclusions;
- deterministic source selection and median/max-deviation reporting;
- tests that prevent aggregators sharing the same upstreams from inflating quorum, exclude unknown lineage/stale/future data, and report dispersion.

Do not rewrite this module from scratch.

## Integration gaps and edge cases

1. **Not connected to the active risk path:** the reviewed MarketDataQualityReport carries one bound MarketObservation and selected candle/trade/order-book health fields. The reviewed PaperExecutionController and risk_runtime do not call assess_independent_quorum or persist a quorum assessment. The helper is currently a standalone capability with unit tests, not an end-to-end risk gate.
2. **Dispersion is reported but not gated:** QuorumAssessment.eligible only checks whether independent_source_count meets required_sources. A set of independent sources can be widely divergent and still return eligible. The caller must enforce a maximum deviation policy before allowing new risk.
3. **Duplicate source IDs are input-order dependent:** assess_independent_quorum uses setdefault, keeping the first observation for a source_id. If the iterable contains an old and new revision for the same provider, input order determines which one is freshness-tested and selected. It should deterministically choose the newest valid observation by event_time/revision/received_at, or reject conflicting duplicates.
4. **Float price inputs are accepted:** MarketDataObservation converts Decimal(str(price)) but does not reject a float input. Upstream adapters should provide raw decimal strings/Decimal values; float-derived prices can already have lost precision.
5. **Lineage is declared, not independently authenticated:** upstream_ids are adapter metadata. Maintain a versioned source registry with review/provenance; do not treat a vendor assertion as cryptographic proof.
6. **Quorum does not establish executability:** median price is an analytics/reference signal. CEX execution simulation still needs the target venue's synchronized book; THORChain requires a fresh protocol quote. Do not execute at the quorum median.
7. **MarketDataQualityReport integration:** the quorum result, policy version, selected/excluded sources, dispersion and observation hash should be bound to the exact MarketObservation and risk intent. If quorum is missing/stale/conflicting, fail closed for new risk.

## Isolated wrapper prototype

- prototypes/market_data_quorum_gate.py
- prototypes/test_market_data_quorum_gate.py

The wrapper takes the canonical QuorumAssessment shape and requires:
- eligible upstream quorum and required independent source count;
- finite positive median price;
- finite non-negative max deviation within an explicit Decimal threshold.

It blocks missing dispersion rather than silently allowing it. Eight test cases passed in a local Python 3.13 harness. Combined with the other isolated prototypes, the current reconstructed local test harness now reports 47/47 passing tests. The repository could not be cloned because outbound DNS was unavailable; local test harness was reconstructed from fetched committed content, not a byte-for-byte checkout and not CI.

## Recommended integration sequence

1. Fix duplicate-source selection semantics and reject float price inputs in a future approved canonical change.
2. Version and review provider lineage mappings; document aggregator roots and fail closed on unknown lineage.
3. Add source observation persistence with raw payload hash and provenance; keep raw payload evidence separate from sampled metrics.
4. Integrate the independent quorum into MarketDataQualityReport with explicit policy version, required count and max dispersion.
5. Bind the report to the exact market observation and intent fingerprint.
6. Use quorum only for reference price/market confidence. Target CEX book or DEX quote remains the executable economics source.
7. Add integration tests for provider failover, correlated aggregators, stale duplicate revisions, outlier prices, source outage and quorum recovery.

No canonical code, DB schema, Railway, secrets, wallets or live execution changed.


### Follow-up audit (25 Dec 2026): instrument comparability and source-tree integration

A complete scan of all 60 `src/bot/*.py` modules found no import or call of `assess_independent_quorum`, `MarketDataObservation` or `QuorumAssessment` outside the helper module itself. The helper is exercised by `tests/test_market_data_sources.py` only. The active paper controller/risk_runtime instead validate one `MarketDataQualityReport` bound to one BTC observation from a Binance Spot BTCUSDT depth sample; they do not consume independent-source quorum.

Additional source-level gap: `SourceLineage` carries `instrument` and `market_type`, but `assess_independent_quorum` does not enforce that all selected observations match. It computes a single median across selected prices without normalizing quote currency or distinguishing spot from derivatives. This can produce an uninterpretable reference if a caller mixes BTC/USD, BTC/USDT, other base assets or spot/perpetual observations. Duplicate source IDs also remain first-item-wins via `setdefault`; existing test repeats the same object and does not cover conflicting revisions. Quorum `eligible` still checks count only; dispersion must be gated by the caller.

Added `MARKET_DATA_QUORUM_COMPARABILITY_GAP.md` with source evidence, risk boundary, repair proposal and integration tests. No production code change; this remains a standalone helper and must not be used as execution authorization until comparability, duplicate selection and dispersion are enforced.
