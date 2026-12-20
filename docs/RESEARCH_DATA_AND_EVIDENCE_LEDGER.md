# Research Data & Evidence Ledger

**Scope:** BTC spot-only research, read-only persistence and reproducible analysis.  
**Status:** schema and storage primitives; no new collector or runtime is active.

## Purpose

Build a project-owned, auditable record of what the system observed, where it came from, what was inferred and how later reviews changed the interpretation. The ledger complements existing candle, trade, order-book, news, risk and paper-accounting tables; it does not duplicate or silently replace them.

## First implementation

- `market_source_versions`: append-only versions of source identity, declared upstream roots, instrument scope, endpoint, methodology/terms references and licence classification. A source change creates a new version; an old version is not overwritten.
- `raw_spot_observations`: append-only BTC/spot observation envelope with event, receive and persistence timestamps, source version, instrument, price, sequence/trade identity, revision, canonical payload SHA-256 and original JSON payload. A deterministic event key makes exact replays idempotent.
- `market_collection_attempts`: append-only record of each request/collection attempt, including success, partial response, error, timeout and skipped states; stores request windows, duration timestamps, item/gap/reconnect counts and error metadata. Failed attempts are retained, so health statistics do not mistake successful observations for uptime.\n- `market_anomaly_events`: immutable anomaly observations linked to source IDs and evidence references. An anomaly is an indicator, not proof of manipulation or misconduct.
- `market_anomaly_reviews`: append-only reviews; a later verdict does not erase an earlier one.
- `research_evidence_records`: versioned claims with evidence grade, status, source references, counterarguments and conclusion.
- `MarketResearchStore.get_source_statistics`: bounded event-to-receive latency sample and total observation count; reports sample size and whether the percentile sample is truncated.\n- `MarketResearchStore.get_collection_statistics`: bounded request-attempt sample with outcome counts, empty-success count, received items, gaps, reconnects and request-duration quantiles. It does not claim uptime unless a collection schedule/expected-attempt denominator is later defined.

## Safety and correctness rules

1. The first observation store accepts **spot only** and exact `BASE/QUOTE` instruments. Derivatives cannot enter the spot price archive through this interface. Derivatives may later have a separate risk-telemetry schema; they are not tradeable instruments in this phase.
2. Observations require a registered source version and an instrument included in its declared scope.
3. Event time, local receive time and persistence time remain distinct. Negative receive latency is retained and counted as a clock-quality warning rather than silently corrected.
4. Raw payloads are JSON-validated, hashed and stored alongside the hash. Replays are idempotent; source-version changes require a new version.
5. Anomaly records require evidence references and source IDs. Their labels do not imply intent, manipulation or causation.
6. Research entries retain counterarguments. A new conclusion is a new version, not an edit to history.
7. No private keys, account secrets, customer personal data or wallet credentials belong in this ledger.
8. No background collection, API exposure, Railway deployment, Paper Observer, risk runtime or trade execution is enabled by adding these tables.

## Statistics and limitations

The current latency summary computes total stored observations and a bounded sample (maximum 10,000 newest received observations) for average and p95 receive latency. It explicitly reports sample size and truncation. It does not yet measure source uptime, missing sequence IDs, duplicate attempts, payload corrections, venue outage duration, order-book reconstruction quality or predictive signal performance. Those metrics require dedicated ingestion-attempt and feed-lifecycle records and must not be inferred from stored successful observations alone.

Raw payload retention can grow quickly. Before any collector is authorized, define per-table retention, partitioning/archival, storage budget, backup/restore verification and a measured write/read load profile. Do not delete historical evidence automatically until a tested retention policy is approved.

## Next gates

1. Verify migration on both SQLite and PostgreSQL in CI.
2. Add read-only query/report endpoints only after authorization and tenant-access review.
3. Add explicit ingestion-attempt/source-health telemetry before claiming uptime or completeness statistics. The append-only attempt journal is now the first offline primitive; scheduled-coverage denominators and sequence-level completeness remain future work.
4. Integrate one source adapter at a time, beginning with public spot data, only after separate runtime approval.
5. Validate point-in-time replay and compare every proposed spot strategy against BTC buy-and-hold after fees, slippage and risk.
