# Independent market-data provider plan

Status: design only; no provider integration enabled.

## Why this work is required

The existing live market-data implementation is centered on Binance Spot for order-book depth and aggregate trades. CI #2210's full-stack smoke environment received HTTP 451 from Binance WebSocket connections. The collectors correctly reported the affected streams as degraded and did not manufacture observations. This result is evidence about the GitHub-hosted runner environment only; it does not prove that the selected production host will receive the same response.

The system must not silently treat an unavailable provider as a healthy empty feed. Missing or stale order-book/trade-flow observations must continue to block any dependent signal or new risk.

## Candidate public venues

### Coinbase Exchange

Official Coinbase Exchange WebSocket documentation describes a public market-data feed at `wss://ws-feed.exchange.coinbase.com` and real-time order/trade updates. The `level2` channel provides a snapshot and updates; the `matches` channel provides matched trades. The documented `full` channel can be used to reconstruct a Level 3 book from a REST snapshot plus queued and sequenced stream messages. See:
- https://docs.cdp.coinbase.com/exchange/websocket-feed/overview
- https://docs.cdp.coinbase.com/exchange/websocket-feed/channels

### Kraken Spot

Kraken documents its public Spot WebSocket v2 endpoint at `wss://ws.kraken.com/v2`. Its v2 `book` channel supplies order-book data and its `trade` channel supplies trade events. Kraken recommends v2 for new integrations. See:
- https://docs.kraken.com/exchange/api-reference/spot-websocket
- https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/trade

These are candidates for independent collection, not yet approved production dependencies. Their geographic/network reachability, terms, pair availability, limits, and runtime stability must be checked from the actual target hosting environment before activation.

## Data isolation and normalization rules

1. Keep each venue's book separate. Never merge Coinbase, Kraken, and Binance order-book levels into one synthetic executable book.
2. Keep venue-specific trade flow separate. A trade stream from one venue is not a substitute for another venue's missing events.
3. Normalize into a provider-neutral envelope while preserving original venue, native instrument, native sequence/update identifiers, event timestamp, receive timestamp, snapshot/delta marker, and raw-payload hash.
4. Map instruments explicitly (for example BTC-USDT, BTC-USD, and XBT/USD). Do not assume quote currencies are interchangeable. Any cross-currency comparison must include a separately sourced FX/stablecoin conversion and its own freshness/quality checks.
5. Apply venue-native snapshot/delta sequencing and recovery rules. On a gap, reconnect/resnapshot and mark coverage incomplete until continuity is re-established.
6. Record provider lineage. Different vendor names do not prove independent data if they relay the same upstream venue.
7. Do not promote a collector to healthy on connect alone. Require valid snapshots, fresh events, continuity, and successful persistence.
8. No silent fallback: a provider failure is visible in health and provenance. Another venue may independently continue collecting its own data, but cannot overwrite the failed venue's status.
9. Keep risk gating fail-closed when required venue coverage or independent-source quorum is missing.

## Protocol-specific implementation notes

### Coinbase Exchange L2
- Use the public Exchange feed `wss://ws-feed.exchange.coinbase.com` and the unauthenticated `level2_batch` channel (not the authenticated `level2` channel and not the Advanced Trade API). Coinbase's current authentication reference lists `level2` among channels requiring authentication; its channel reference explicitly says `level2_batch` does not require authentication.
- Coinbase documents `level2_batch` as using the same Level 2 message schema, delivered in 50 ms batches. Process its full snapshot followed by absolute-size changes; a zero size removes a level. Do not silently substitute the authenticated `level2` channel.
- The L2 snapshot/update schema does not expose a per-message sequence field or a snapshot event timestamp. Do not invent either. The parser holds the snapshot as not-yet-publishable evidence until the first timestamped `l2update`; the transport records receive time separately.
- Coinbase documents guaranteed delivery for `level2`; the `level2_batch` reference does not make the same explicit guarantee. Treat batch-channel continuity as unproven: any disconnect/reconnect invalidates the local image, discard it and require a new snapshot, and do not claim sequence-gap detection because this channel's L2 messages expose no sequence cursor. Keep this feed untrusted for signal quorum until a sustained data-quality soak validates its behavior.
- If a future implementation needs explicit sequence continuity, it must be a separately designed Level 3/full-channel reconstruction with the documented REST snapshot bridge, not an assumed property of L2.

### Kraken Spot v2 L2
- Use `wss://ws.kraken.com/v2`, `book` channel, and explicit native symbols such as `BTC/USD`.
- Snapshot and update messages carry CRC32 checksums. Verify every received snapshot/update; mismatch invalidates and clears the book.
- Decode JSON floating-point tokens as `Decimal` (for example `json.loads(..., parse_float=Decimal)`) to preserve the scale required by Kraken's checksum. Binary floats are not acceptable.
- Apply all changes in message order, including repeated updates to the same level; zero quantity removes a level. Reconnect requires a fresh snapshot and checksum verification.
- Kraken book messages do not provide a monotonic sequence cursor; checksum validation plus ordered WebSocket processing is the venue-native integrity mechanism. Do not invent sequence IDs.

The parser state machines live in `src/bot/independent_orderbook_streams.py`; isolated transport adapters and the retry supervisor live in `src/bot/independent_orderbook_transports.py`; typed venue-to-evidence adapters live in `src/bot/independent_orderbook_observations.py`. The adapters use the existing `websockets` dependency, explicit subscription acknowledgements, bounded WebSocket receive queues, ping/pong keepalive, event-time freshness checks, callback timeouts, receive timestamps, and raw SHA-256 digests for both the initial snapshot and latest update, plus a provider-domain-separated rolling evidence chain that commits to the snapshot and every applied update. Each sample stores only the previous checkpoint hash, current raw event digest, and update count (maximum 5,000), so checkpoint size remains constant rather than copying the full event history. The transport sample and typed L2 observation verify each link; storage requires the predecessor row for counts above one, verifies the same snapshot digest and count continuity, and requires a new snapshot at the cap. The chain resets on a new snapshot; it records reconstruction provenance, not venue truth or proof of delivery. Each `run_once` owns a fresh parser; disconnect or malformed data ends the run so the supervisor must discard the book and reconnect from a new snapshot. `supervise_public_transport` adds capped exponential backoff with jitter, resets backoff after a stable session, propagates cancellation, and reports only connecting/degraded states; it never marks a source healthy merely because the socket connected. A caller may mark it healthy only after a validated fresh sample has been persisted. The callable runners persist validated observations into the dedicated append-only storage table and report collector health only after persistence. They are not wired into application startup, the existing production health registry, or signal calculations. Coinbase snapshots are not emitted as timestamped observations until a timestamped delta arrives. The transport uses only the unauthenticated `level2_batch` channel; the authenticated `level2` channel is out of scope because the project is intentionally public/read-only and must not introduce exchange credentials. Kraken JSON floating-point tokens are decoded as `Decimal` to preserve checksum scale. Kraken checksum logic is checked against the exchange's published CRC32 test vector. Deterministic tests verify Coinbase snapshot-plus-delta chain construction and Kraken snapshot-plus-checksum-verified-update chaining. The typed evidence contract now allows `sequence_id=None` only when explicit protocol semantics and snapshot metadata are supplied; Coinbase/Kraken do not get fabricated sequence numbers. The adapter preserves provider lineage, native instrument format, raw/snapshot/evidence hashes, ordered update-digest segment, event/receive/snapshot times, update count, normalized book hash, and Kraken CRC32 metadata. This remains an isolated transport/evidence milestone, not a production-ready feed.

## Implementation sequence

1. Add provider contracts and typed envelopes for book snapshots, book deltas, and trade events; keep raw payload evidence and lineage.
2. Implement isolated Coinbase and Kraken public read-only clients with deterministic parsers, explicit subscription acknowledgements, bounded receive queues, freshness checks, and strict validation.
3. Add unit tests for malformed messages, duplicate/out-of-order sequence IDs where the venue supplies them, snapshot recovery, stale/future timestamps, disconnects, reconnect backoff/cancellation, symbol mapping, and queue/backpressure limits.
4. A separate append-only table `independent_spot_book_observations` and Alembic migration `0044_ind_l2_books` are now implemented. `MarketStore.save_independent_spot_book_observation` allowlists Coinbase/Kraken lineage, requires explicit sequence-less semantics, revalidates the full bounded event-digest chain and normalized book digest, preserves provider metadata/timestamps, and uses provider/instrument/evidence-chain idempotency. The Binance numeric-sequence path and OKX sequence-keyed table remain unchanged.
5. Direct PostgreSQL persistence and duplicate-idempotency are covered by an isolated-schema integration test; SQLite tests cover both Coinbase and Kraken, while PostgreSQL round-trip currently covers Coinbase.
6. Callable, opt-in runner functions now exist in `src/bot/independent_orderbook_collector.py`. They use the transport supervisor, persist every validated sample through the dedicated table, and report `healthy` only after persistence succeeds. Storage failure is reported as degraded; cancellation propagates. The runners are not imported by application startup and no environment switch enables them.
7. Add restart/resnapshot recovery, concurrent duplicate-write and Kraken PostgreSQL coverage, then a sustained mocked/controlled soak. Only after these pass should an explicit deployment setting and collector startup wiring be considered; no source is promoted to signal quorum by this milestone.
6. Add CI smoke tests with mocked WebSocket servers; CI must not depend on external exchange connectivity.
7. Run a separate opt-in network preflight from the chosen hosting provider. Capture DNS/TLS/connectivity, endpoint response, geographic restrictions, and timestamps. Do not weaken CI or risk gates to accommodate a blocked runner.
8. Compare venue coverage and source lineage over a sustained paper-data soak before using any new source in signal calculations.

## Explicit non-goals

- No trading endpoints, account authentication, API keys, order placement, or withdrawal permissions.
- No cross-venue synthetic order book.
- No assumption that a public venue's book is executable liquidity on THORChain.
- No automatic promotion of a new source to a trusted quorum.
- No production enablement until independent review and target-host network preflight pass.

## Current safety state

The application remains read-only / Paper Trading. Missing market data remains unknown/degraded, not zero. OIDC remains disabled by default. This plan does not authorize deployment, paid services, or live execution.


## Bybit Spot candidate (added 2026-12-24)

Bybit V5 publishes public Spot market data at `wss://stream.bybit.com/v5/public/spot`. The public order-book topic is `orderbook.{depth}.{symbol}` and the public trade topic is `publicTrade.{symbol}`. Use Spot category only; do not substitute USDT perpetual/linear feeds for Spot.

The order-book adapter must implement Bybit-native snapshot/delta semantics:
- First valid book message after subscription is a snapshot; a later snapshot replaces the local image.
- Apply delta levels as absolute quantities; quantity zero removes the level.
- Preserve update ID `u`, cross sequence `seq`, exchange timestamps and local receive timestamps. Do not treat `seq` as a consecutive cursor.
- Treat `u=1` as a reinitialization/reset signal; discard the old image and require a fresh snapshot before publishing healthy evidence.
- Validate symbol/topic/category, sorted positive levels, non-crossed book, freshness, subscription acknowledgement, heartbeat and bounded reconnect behavior.
- Keep the public trade stream separate and preserve native trade IDs, side, price, quantity and event time; duplicate/reordered trade handling must be tested.

Official references:
- https://bybit-exchange.github.io/docs/v5/ws/connect
- https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook
- https://bybit-exchange.github.io/docs/v5/websocket/public/trade

Bybit is a candidate provider, not an already implemented or approved collector. Its source lineage is `exchange:bybit`; it must not count as independent until its direct endpoint provenance and runtime behavior have been verified.
