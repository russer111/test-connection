# Compact L2 Evidence Storage — Design

Status: Phase 1 codec/replay prototype and Phase 2 isolated SQLite shadow-persistence tests are implemented on the design branch. CI for the latest changes is pending. No collectors, production persistence, API, Railway or runtime storage behavior is changed.
Base: `feature/public-feed-soak-runner` at `6c59b4f7c2d090e227414874331458b4de6980f8`.
Design branch: `design/compact-l2-evidence-storage`.

## 1. Problem and measured baseline

The successful public-feed soak on 2026-12-24 recorded, for one BTC:USD market and two read-only public feeds:

- 15-minute disposable SQLite database: about 277 MB (264 MiB).
- L2 evidence table: about 209 MB (199 MiB).
- 152,418 L2 rows.
- 35,729 trade rows.
- Both collectors healthy at the end; Coinbase heartbeat cursor confirmed and consistent.

This is a storage-efficiency problem, not evidence that the feeds or failover are production-ready. The soak database was disposable and isolated; no Railway or production database was involved.

## 2. Current implementation findings

At the inspected base commit:

- `VenueSpotL2Evidence.observation_payload` stores a complete normalized `bids` and `asks` image in JSON for every accepted book observation.
- Coinbase adapter applies each `l2update` to an in-memory book, then emits a new bounded full book image (`evidence_depth`, 10 in the soak, 100 by default).
- Kraken adapter applies each `book` update to an in-memory book, validates CRC32, then emits the full bounded book image (10 in the soak, 100 by default).
- Both collectors persist every emitted book observation. The write path therefore repeats unchanged price levels in many rows.
- The row already stores raw payload hash, snapshot hash, previous evidence hash, evidence hash, normalized-book hash, timestamps and venue identity. The current row does not store a replayable compact delta payload; it stores the reconstructed book image instead.
- The API currently validates the latest stored book and, for Kraken, reads up to 5,001 L2 history rows for continuity/integrity checks. A compact design must replace this with an equally strict bounded replay/checkpoint validator; simply deleting old rows or reducing the history query is not acceptable.

Relevant code:
- `src/bot/venue_market_data_storage.py`
- `src/bot/storage.py` — `save_venue_spot_l2_evidence`
- `src/bot/coinbase_exchange_spot_adapter.py`
- `src/bot/coinbase_exchange_spot_evidence_collector.py`
- `src/bot/kraken_spot_v2_adapter.py`
- `src/bot/kraken_spot_v2_evidence_collector.py`
- `src/bot/api.py` — venue selection endpoint and provider integrity gates

## 3. External architecture research

The design follows established patterns, not a direct code copy:

1. NautilusTrader models one book change as `OrderBookDelta`, groups related changes into `OrderBookDeltas`, and maintains the current book separately from the granular update stream.
2. NautilusTrader's data catalog stores historical market data in Parquet with configurable compression (zstd by default), batching and row groups; it is intended for backtesting/research rather than per-message transactional state.
3. NautilusTrader describes event sourcing as an ordered durable message log plus a rebuildable cache/projection. Market data remains a distinct data-catalog concern.
4. Hummingbot's order-book tracker separates incoming snapshots/diffs and updates a local in-memory book.
5. Freqtrade stores historical OHLCV/trades in Feather by default, supports compressed JSON and Parquet for OHLCV, and incrementally downloads only missing history.

Official references:
- https://nautilustrader.io/docs/latest/concepts/data/order_book_delta/
- https://nautilustrader.io/docs/latest/concepts/data/order_book_deltas/
- https://nautilustrader.io/docs/latest/concepts/data/order_book/
- https://nautilustrader.io/docs/latest/concepts/data/catalog/
- https://nautilustrader.io/docs/latest/concepts/event_sourcing/
- https://github.com/hummingbot/hummingbot/blob/master/hummingbot/core/data_type/order_book_tracker_data_source.py
- https://www.freqtrade.io/en/latest/data-download/

Protocol-specific constraints:
- Coinbase documents that `level2` guarantees delivery, while `level2_batch` batches updates every 50 ms. Coinbase's WebSocket overview warns that feeds can drop messages and recommends `level2` when guaranteed delivery is required. The current collector uses `level2_batch`; local hash chaining cannot prove that the upstream feed did not omit a message. Do not silently upgrade claims of completeness. Investigate authenticated `level2` access separately; until then keep Coinbase failover disabled.
- Kraken Spot WebSocket v2 book messages carry CRC32 checksums on snapshots and updates. The checksum covers the top 10 levels regardless of subscribed depth. The current adapter verifies it before persistence. The compact replay path must apply all changes in message order, preserve the exact decimal scale received from the server (trailing zeros matter), truncate to subscribed depth as documented, and validate the checksum after each update, not merely verify a final checksum.
- Kraken's v2 documentation distinguishes the v2 book checksum from the v1 checksum guide. Do not copy v1 formatting rules without verifying v2-specific behavior.

References:
- https://docs.cdp.coinbase.com/exchange/websocket-feed/channels
- https://docs.cdp.coinbase.com/exchange/websocket-feed/overview
- https://docs.kraken.com/exchange/api-reference/spot-websocket
- https://docs.kraken.com/exchange/guides/websockets/book-checksum-v2

## 4. Target architecture

### A. Live state (memory)

Keep one in-memory order book per exact provider + Spot instrument + BASE/QUOTE + connection epoch. Apply every incoming update in its original order. Strategies and read-only analytics consume this projection. Never mix venues.

### B. Compact append-only L2 event log

Introduce a provider-neutral append-only table (working name `VenueSpotL2Event`) containing one record per source book message or logical message batch:

- provider/source/instrument/base/quote/market/endpoint/upstream lineage;
- connection epoch and monotonically increasing local event index (never pretend this is a native venue sequence);
- event type: snapshot or update;
- event and receive timestamps, plus persisted timestamp;
- raw upstream payload SHA-256;
- canonical compact delta payload for updates (price, quantity, side/action; preserve exact decimal strings);
- normalized delta SHA-256;
- Kraken checksum value and validation status where applicable;
- previous event hash and new event hash;
- protocol/sequence semantics version.

For Coinbase, encode each `changes` item as side + exact price + exact size (zero means delete). For Kraken, encode the received bid/ask price-quantity changes in their original order (zero quantity means delete). A snapshot event stores the bounded normalized snapshot needed to start replay.

Do not store a full repeated book image on every update row.

### C. Periodic full checkpoints

Introduce a checkpoint record (or a snapshot event subtype) containing:

- full bounded book image;
- normalized-book hash;
- event-log cursor/index and chain hash at that exact point;
- provider identity and connection epoch;
- source snapshot digest and receive time;
- provider-specific validation metadata.

A checkpoint is only a replay acceleration point. It does not replace the event log between checkpoints. On reconnect, require a fresh provider snapshot and start a new epoch; never bridge an unproven gap.

Checkpoint interval must be selected by measured replay cost and volume, not guessed. Initial experiments should compare every 250, 500 and 1,000 update messages, plus a time-based upper bound. These are test candidates, not production defaults.

### D. Rebuild and verification

To validate a current book:
1. Select the newest checkpoint for the exact provider/instrument/market/asset pair and epoch.
2. Read every following event in strict event-index order.
3. Verify provider lineage, epoch, timestamps, raw digest shape, normalized delta digest, previous-hash link and event hash.
4. Replay each delta exactly, preserving decimal representation and source order.
5. For Kraken, recompute and compare CRC32 after every update event.
6. Recompute the normalized book hash at the resulting state and compare it with the latest checkpoint/advertised projection hash.
7. Fail closed on missing event index, broken hash link, invalid checksum, unknown schema, truncated history, missing checkpoint or replay limit exhaustion.

The API should validate a bounded recent tail from a trusted checkpoint rather than scan an arbitrary 5,001 full-book rows on every request. If the replay tail exceeds the hard limit, report unavailable/incomplete and do not select that venue.

### E. Storage tiers

- SQLite/PostgreSQL transactional store: current state, recent compact event tail, periodic checkpoints, trades, heartbeat/cursor evidence and health state.
- Historical research archive: closed, immutable time partitions of compact events/trades in Parquet with zstd compression; retain hashes, timestamps, lineage, schema version and replay metadata. Archive export must be verified before transactional rows become eligible for retention.
- Aggregates: candles, depth/imbalance summaries and other derived analytics in separate tables/files. Derived data never substitutes for raw evidence.
- Raw WebSocket payload retention: optional separate compressed archive, not mandatory for the first compact implementation. A SHA-256 alone proves identity only if the corresponding payload is available elsewhere; document this limitation clearly.

## 5. Critical correctness rules

- No CEX execution; all CEX feeds remain read-only context.
- No mixing of venues or quote currencies.
- Preserve exact decimal strings; never use binary float for prices or quantities.
- Keep trades and Coinbase heartbeat checkpoints independent from L2 compaction.
- Do not weaken existing freshness, provider lineage, trade continuity, Coinbase cursor, Kraken checksum or hash-chain gates.
- Do not treat local Coinbase hash-chain continuity as proof of upstream delivery completeness.
- Do not delete or rewrite old evidence as part of the migration. Legacy rows remain readable under the legacy validator.
- Do not compact or archive evidence until the archive has passed hash, row-count, time-range and replay equivalence checks.
- No changes to Railway, production database, failover activation, or order execution during this work.

## 6. Migration plan

### Phase 0 — design and compatibility (this document)
No runtime changes. Confirm schema and API compatibility.

### Phase 1 — pure event codec and replay engine
Prototype implementation added:
- `src/bot/venue_l2_event_codec.py`: versioned snapshot/update event type, exact decimal-string delta representation, raw-payload digest reference, deterministic event hash chain, strict epoch/index/lineage checks and bounded replay.
- Coinbase changes are represented as ordered bid/ask deltas; zero quantity deletes a level.
- Kraken v2 checksum is independently recalculated for the snapshot and after every replayed update, preserving decimal scale/trailing zeros.
- Replay rejects missing/reordered events, tampering, wrong venue/instrument/market, cross-epoch histories, invalid deltas, crossed/empty books, unsupported schema and replay-limit overflow.
- `tests/test_venue_l2_event_codec.py`: focused tests for ordered same-price changes, deletes, decimal scale, identity, gaps, reordering, tampering and Kraken checksum validation.
- Follow-up hardening adds controlled validation for malformed snapshots, timestamps, predecessor hashes, positive replay/depth limits, and fail-closed behavior if replay would exceed the configured depth. It deliberately does not silently truncate levels, which could make later replay incomplete.
- The latest hardening and adapter parity test commit passed both branch and PR CI (runs `51648272461` and `51648280942`).
- This codec remains pure and is not connected to collectors, the application database, API or live feed.

### Phase 2 — isolated SQLite shadow persistence prototype
- Added authenticated canonical JSON serialization/deserialization for compact events. Decoding validates the exact schema fields and event hash before returning an event.
- Added disposable SQLite round-trip tests for Coinbase and Kraken event histories. They persist compact event JSON, reload it in event-index order, verify record equality, replay the book, and independently validate Kraken CRC32 on replay.
- Added a tamper test proving a modified persisted snapshot is rejected during deserialization.
- Adapter parity tests compare compact replay with the actual Coinbase and Kraken adapters after a snapshot and update.
- This is test-only shadow persistence using temporary SQLite files. It does not create application tables, dual-write collectors, read Railway/production databases, or alter existing full-book evidence. It does not yet measure a live feed's storage reduction.
- Latest Phase 2 changes are awaiting CI; only after those pass should we consider a separate disposable-feed soak harness.

### Phase 3 — API shadow validation
Run the new replay validator beside the existing validator; record pass/fail and replay cost. Existing eligibility result remains authoritative until equivalence is demonstrated across reconnects and soak runs.

### Phase 4 — controlled read-path switch
Only after successful parity tests, let the API read compact checkpoints/events for Coinbase/Kraken. Preserve legacy fallback for historical rows, but fail closed on mixed or incomplete epochs.

### Phase 5 — archival and retention
Only after export verification and recovery tests, evaluate Parquet partitioning, compression and retention. Do not introduce automatic deletion until an explicit retention policy and backup/restore test are approved.

## 7. Acceptance criteria

- Same input event sequence produces exactly the same reconstructed bounded book and normalized digest as the current adapters.
- Every Kraken update checksum is revalidated during replay.
- Any missing, duplicated-conflicting, reordered, tampered or cross-venue event causes a fail-closed result.
- Coinbase limitations remain explicit; no false guarantee of upstream completeness.
- API latency and maximum replay length are bounded.
- 4-minute preflight and 15-minute soak remain healthy.
- On identical feed duration/market, L2 storage volume drops materially (target at least 80% reduction versus the measured ~199 MiB L2 table in 15 minutes), without relaxing any quality/integrity gate. This is a target to test, not a claimed result.
- Two-hour soak is considered only after the above passes.
- No production/Railway writes, no real trading, no CEX execution.

## 8. Open decisions

1. Confirm whether Coinbase can use authenticated `level2` in the intended deployment without exposing credentials to the soak runner. Until then `level2_batch` remains explicitly weaker.
2. Choose checkpoint interval from measured replay and disk results.
3. Decide whether Parquet archival belongs in the first implementation or a later phase; keep transactional L2 evidence compact first.
4. Define maximum replay-tail rows/time and behavior when exceeded (must fail closed).
5. Decide how long raw payloads are retained and where; hashes alone are not a substitute for payload recovery.
