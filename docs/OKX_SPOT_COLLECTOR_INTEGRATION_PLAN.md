# OKX Spot collector integration plan

Date: 2026-12-22
Scope: engineering audit of the isolated OKX BTC-USDT Spot adapter and the existing market-data collector/storage path on Draft PR #34.

## Decision

Do not connect the current OKX supervisor directly to the Binance order-book collector or save_order_book_sample path. The OKX adapter is protocol-capable but is not yet a persistable, quality-gated source in this application. Keep it isolated and read-only until the provider-specific evidence contract and storage path are implemented and tested.

No source failover, quorum participation, signal promotion, or live execution is enabled by this plan.

## Verified current state

### OKX adapter and stream supervisor

- src/bot/okx_spot_adapter.py parses public BTC-USDT Spot books snapshots and incremental updates, validates seqId / prevSeqId continuity, validates timestamps, prices, quantities, crossed books, and resets its in-memory book after protocol or sequence faults.
- The adapter emits the shared immutable L2BookObservation envelope. It currently carries the latest event's canonical payload hash, but not a persisted checkpoint-chain digest or a provider-specific persisted evidence bundle.
- Trade messages are normalized to AggregateTradeObservation while preserving OKX's taker-order aggregation count and the provider's source flag. This must not be interpreted as one exchange match per observation.
- src/bot/okx_spot_stream.py owns a public unauthenticated WebSocket lifecycle: exact subscription acknowledgements, text ping/pong heartbeat, independent book/trade idle deadlines, bounded callbacks, reconnect backoff, and state invalidation on errors/cancellation.
- The supervisor currently has no collector callback wired in the application startup path. Its LIVE state is a stream/session state, not evidence that data has been persisted or passed the application's execution-quality gate.

### Collector and storage boundary

- src/bot/collector.py starts Binance order-book and aggregate-trade collectors only. There is no OKX collector task or OKX service heartbeat.
- The current run_order_book_symbol callback constructs Binance-specific bridge evidence and Binance provenance before saving.
- MarketStore.save_order_book_sample calls _validate_persisted_l2_observation, which explicitly accepts only source_id=binance_spot_l2, provider_id=binance, the Binance endpoint identifier, and upstream_ids=[exchange:binance]. It then verifies a Binance-specific snapshot seed and previous-evidence link.
- Reusing that path for OKX would be rejected today. Relaxing the Binance validator or changing its expected identity would be unsafe.
- market_data_quality.py and the BTC execution-quality binding remain Binance-specific. A successfully stored OKX sample must not silently satisfy the existing Binance gate.
- The existing OKX adapter declares upstream_ids=(okx.com,). The project lineage convention uses canonical roots such as exchange:binance. Before OKX can enter any source registry or quorum, its root must be reviewed and canonicalized to exchange:okx; the adapter's current declaration is not yet registry-approved.

## Protocol note: OKX checksum deprecation

OKX's official notice published 2026-05-21 states that the checksum field on books, books-l2-tbt, and books50-l2-tbt remains present but is fixed to zero in production from 2026-06-23 and must no longer be used for integrity validation. The current OKX adapter correctly relies on seqId / prevSeqId continuity rather than checksum comparison. Keep this explicit in tests and documentation; do not copy Kraken's CRC32 validation or the old OKX checksum algorithm into this adapter.

Official reference:
- https://www.okx.com/en-eu/help/okx-order-book-channels-checksum-field-deprecation
- https://www.okx.com/docs-v5/en/

## Integration design — additive and provider-specific

1. Keep the protocol adapter independent. The OKX supervisor should continue to emit immutable observations through bounded async callbacks. It must not import Binance collector code or reuse Binance snapshot bridging.
2. Add a separate OKX persistence contract. Define a versioned OKX L2 evidence payload that records provider/source ID, canonical upstream root, instrument and quote asset, endpoint/channel, event and receive timestamps, sequence ID, normalized bids/asks, raw event hash, and an explicit hash-semantics/version field. If checkpoint chaining is used, define its own OKX seed and chain domain separator. Do not populate Binance-only snapshot/bridge fields.
3. Use additive storage semantics. Prefer a provider-aware observation table or a strictly discriminated schema with separate validators and hash rules. Preserve existing Binance rows, constraints, API history, and validation byte-for-byte where practical. Unknown providers and schema versions must fail closed.
4. Persist trade observations separately and idempotently. Use a provider-scoped identity (provider, instrument, trade_id) rather than assuming Binance aggregate IDs are globally unique. Preserve aggregation_count, aggregation_semantics, and okx.source. Never expand one OKX message into fabricated individual fills.
5. Add an independent collector service. Introduce an opt-in OKX BTC-USDT task with its own service heartbeat, startup/shutdown cancellation, bounded persistence callbacks, and reconnect diagnostics. A failed OKX callback or database write must make the OKX service degraded and discard the in-memory book before reconnecting.
6. Keep quality gates explicit. Add a separate OKX quality assessment that verifies persisted lineage, timestamps, sequence freshness, book validity, and trade coverage. Do not make the current Binance report pass by relabeling OKX data. Do not enable automatic failover or multi-venue quorum as part of the first integration.
7. Canonical lineage review precedes quorum. Register exchange:okx only after reviewing the provider root, endpoint, instrument semantics, terms/access, and operational independence. Different venue labels alone are not proof of independent upstreams.
8. Operational evidence is required. A passing unit/CI suite is not proof of external connectivity. Record actual WebSocket handshake, subscription acknowledgements, first fresh snapshot, sequence continuity, persisted observations, heartbeat behavior, reconnect recovery, and region-specific access failures separately.

## Required tests before enabling the collector

- Snapshot creates only OKX-identified evidence and cannot be stored through the Binance-only path.
- Valid update requires exact prevSeqId continuity; gap, reset, malformed update, stale/future timestamp, crossed book, or callback/storage failure invalidates the session book.
- Empty same-sequence heartbeat is accepted without changing depth; non-zero or absent checksum values are never used as a checksum integrity decision (the current provider contract says the field is deprecated and fixed to zero).
- Restart/reconnect requires a fresh snapshot; no REST snapshot bridge may repair an OKX WebSocket sequence gap.
- Trade IDs are unique only within provider + instrument; aggregation metadata survives persistence and replay.
- Two providers with shared/unknown lineage do not count as independent quorum members.
- Existing Binance L2 validator, hash-chain checks, API serialization, and quality tests remain unchanged and continue to pass.
- SQLite and PostgreSQL tests cover persistence, idempotency, concurrent duplicate events, and failure rollback.
- Collector startup/shutdown and cancellation tests prove sockets close and no orphan tasks remain.

## Explicit non-goals

- No Binance-to-OKX automatic failover.
- No OKX contribution to BTC valuation quorum or execution-quality signals yet.
- No cross-quote conversion, no implicit USDT/USD parity, and no inferred exchange identity.
- No credentials, account access, orders, signing, transaction submission, Railway deployment, or infrastructure spend.

## Next implementation slice

The first code slice should be test-first and additive: introduce the OKX-specific persistence schema/validator and storage tests without changing Binance behavior. Only after that contract passes on SQLite and PostgreSQL should the collector task be wired behind an explicit opt-in configuration flag. A separate quality gate and real external-feed smoke evidence come after persistence is proven.
