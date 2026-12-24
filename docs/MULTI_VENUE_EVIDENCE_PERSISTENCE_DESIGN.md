# Multi-venue evidence persistence design

Status: provider-neutral evidence storage, Coinbase Exchange and Kraken Spot v2 read-only collectors, provider-specific persisted-evidence integrity checks, and API-level fail-closed qualification tests are implemented. Both collectors remain opt-in and both providers remain disabled for automatic failover. A controlled public-feed soak has not yet been run.

## Scope and safety boundary

This design is for read-only public Spot market data from Binance, OKX, Bybit, Coinbase Exchange and Kraken Spot. Each venue has an independent book, trade stream, protocol cursor, heartbeat, provenance chain and persistence status. A strategy may consume exactly one complete venue context at a time. Never merge levels or trades across venues. A failover candidate must match the exact base asset, quote asset and Spot market type.

No API keys, order placement, account access, live trading, Railway deployment or production database migration is part of this phase.

## Trading architecture boundary: DEX-first execution

This multi-venue work expands CEX market-data coverage; it does not change the platform's intended execution architecture.

- **DEX is the primary execution venue class.** Trade discovery and execution research target THORChain and other sufficiently liquid DEXs, pools and supported protocols.
- **CEX venues are read-only market-data and analytics sources** in this phase: Binance, OKX, Bybit, Coinbase Exchange and Kraken provide reference prices, volume, order-book depth, trade flow, imbalance, large-trade context and cross-venue divergence.
- A CEX quote or a CEX failover selection is never an executable DEX quote and must never route an order to a CEX. The venue selector in this document selects a coherent CEX data feed only.
- Before any future DEX execution, independently validate the exact DEX route and quote, pool depth/liquidity, fees, price impact/slippage, expected net result and protocol/transaction risk. If those checks fail, do not trade.
- Never combine CEX books/trades from different providers into one synthetic venue-local book. CEX context may inform a signal, but DEX execution economics must be calculated from the DEX itself.
- The wider platform remains multi-asset and multi-quote-currency. BTC accumulation is the objective of the THORChain BTC Accumulator module, not a restriction on every strategy.

## Findings motivating a new evidence contract

The current typed L2 persistence validator is Binance-specific. The existing independent L2 path is explicitly sequence-less and currently allowlists Coinbase Exchange and Kraken Spot. OKX has a separate sequence-keyed table. Bybit has both an update ID and cross-sequence semantics, so it must not be forced into the sequence-less path. The current aggregate-trade uniqueness key is (symbol, aggregate_trade_id), which is not safe for multiple venues because trade IDs are venue-local. The current market-data quality report also hard-codes Binance source IDs, endpoint IDs and upstream roots.

Consequently, enabling more collectors before storage and quality are generalized could either reject valid evidence or accidentally conflate venue-local identities. Neither is acceptable.

## Target storage contract

Introduce provider-neutral append-only evidence tables in a new migration; do not repurpose the existing Binance, OKX or sequence-less tables in place.

### L2 book evidence

A provider-native L2 observation must retain at least:

- provider_id, source_id, instrument, base_asset, quote_asset, market_type;
- endpoint_id and exact upstream lineage;
- event_time, received_at, persisted_at, snapshot_received_at;
- sequence_semantics and the provider-native cursor fields (opaque sequence_id plus structured metadata where needed);
- snapshot payload digest, latest raw payload digest, normalized-book digest;
- previous evidence digest, evidence digest and explicit hash semantics;
- snapshot/update checkpoint information and normalized bid/ask levels.

Use a uniqueness key scoped to the venue and instrument, e.g. (provider_id, instrument, sequence_id) only when that provider defines a stable unique cursor. For providers without a monotonic cursor, use (provider_id, instrument, evidence_sha256). Provider-specific validators must verify the exact endpoint, source ID, lineage, instrument mapping, market type, cursor semantics, timestamps, digest chain, sorted positive levels and uncrossed book. A generic schema must not mean generic/weak validation.

Bybit must persist both update ID and cross-sequence semantics distinctly. Do not treat cross-sequence as a strictly increasing per-message counter; allow equality where the official stream semantics permit it, reject backwards movement, and force a fresh snapshot after reset/disconnect/protocol uncertainty.

### Trades

Add a venue-aware immutable trade evidence table with a uniqueness key such as (provider_id, instrument, market_type, venue_trade_id). Keep venue trade IDs as strings; do not coerce them into Binance integer aggregate IDs. Persist source ID, endpoint, upstream lineage, event/receive/persist times, side, price, base quantity, quote quantity where derivable, raw digest and normalized payload digest. Validate positive finite values, exact instrument/quote identity, allowed side values, timestamps and venue lineage.

Do not rewrite historical AggregateTradeRecord rows or change its existing uniqueness constraint in this phase. New multi-venue writes must use the new table and venue-scoped key.

## Quality and eligibility

Replace the Binance-only assumptions in the quality layer with a provider policy registry. Each policy must define exact source ID, provider ID, endpoint ID, upstream roots, instrument format, sequence/checksum requirements and freshness limits. The quality report must identify the selected provider for both book and trades and reject any mismatch.

A venue is eligible only when all of the following hold for the same provider and exact Spot instrument:
1. book snapshot and subsequent updates are synchronized and protocol-valid;
2. trades are fresh and correctly bound to the same instrument;
3. timestamps pass age and future-skew limits;
4. source lineage and endpoint match the provider allowlist;
5. evidence chain/checksum/cursor checks pass;
6. book and trade evidence are durably persisted and queryable;
7. the book is non-empty, sorted, positive and uncrossed.

If any requirement is missing, the venue is ineligible. If no complete venue is eligible, block new signals/entries. Preserve the existing fail-closed behavior; do not loosen it to make another provider appear healthy.

## Collector orchestration

Run one isolated supervisor per enabled provider/instrument. Keep separate adapters, book state, trade state, reconnect/backoff state and health. A disconnect or protocol fault invalidates that provider's local book until a new authoritative snapshot is applied and persisted. Persist each provider's events independently.

The collector should publish a venue-health snapshot to the failover policy only after the book and trade persistence callbacks have succeeded. A slow or failed venue must not block other venue collectors. Use bounded queues and explicit overflow handling; dropped market events invalidate that venue's current evidence segment.

## Failover consumer

The existing deterministic priority policy remains: Binance, OKX Spot, Bybit Spot, Coinbase Exchange, Kraken Spot. Keep the current venue sticky while it remains fully eligible to avoid flapping. Switch only to another fully eligible venue with the exact same base/quote and Spot market type. Never substitute USDT for USD or Spot for Perpetual. Do not carry book levels, trade windows or sequence cursors across a venue switch; initialize a fresh context for the newly selected venue.

## Required test gates

- Provider-specific fixtures for snapshot, update, reset, duplicate/repeated cursor, backwards cursor, malformed levels, crossed book, stale/future timestamps and wrong instrument.
- Persistence tests for idempotent replay, conflicting duplicate IDs, venue-local trade-ID collisions, missing prior evidence checkpoint and digest tampering.
- PostgreSQL and SQLite migration/round-trip tests.
- Quality tests proving each provider can qualify only with its own exact provenance and persisted book+trades.
- Failover tests for sticky selection, provider outage, stale stream, quote mismatch, market-type mismatch, partial book/trade health and no-eligible-source fail-closed.
- Collector tests proving concurrent venue isolation, reconnect snapshot reset, bounded-queue overflow invalidation and one provider's failure does not stop peers.
- A public-feed soak test before enabling a provider for Paper Trading.

## Rollout order

1. Implement and test new venue-aware L2/trade storage models and additive migration.
2. Add provider-specific persistence validators, beginning with Bybit and the existing OKX/Coinbase/Kraken adapters.
3. Generalize the quality report and its database evidence queries without weakening existing Binance checks.
4. Add independent collector supervisors and persist-before-eligible health publication.
5. Connect the failover policy to the Paper Trading/signal consumer behind a disabled-by-default feature flag.
6. Run isolated SQLite/PostgreSQL CI and public-feed soak tests; only then consider enabling in DEMO.
7. Production/Railway migration or deployment requires separate explicit approval.

## Coinbase Exchange and Kraken Spot protocol implementation notes

These provider rules are based on the official public WebSocket documentation. The Coinbase Exchange and Kraken Spot v2 adapters and read-only collectors are now implemented; the rules below remain their protocol and review contract. Implementation and CI success do not establish live-feed reliability, which still requires a controlled public-feed soak.

### Coinbase Exchange

- Use the Coinbase Exchange public market-data endpoint `wss://ws-feed.exchange.coinbase.com`; do not confuse it with Coinbase Advanced Trade or Coinbase Prime.
- Subscribe to the public `level2_batch`, `matches` and `heartbeat` channels for the same exact product ID (for example `BTC-USD`). Use the documented public Exchange endpoint `wss://ws-feed.exchange.coinbase.com`; keep product IDs in Coinbase's native `BASE-QUOTE` format and map them explicitly to canonical base/quote fields.
- Use `level2_batch` for the current unauthenticated public-feed implementation. Apply snapshot and batched absolute-size updates in receive order; zero size removes a level. This channel does not provide a native per-book sequence cursor in the batch messages. A local hash chain proves only the sequence of messages received by this client; it does not prove that no upstream messages were omitted. Reconnect, malformed data, queue overflow or uncertain state invalidates the local book and requires a fresh snapshot.
- The `matches` channel may drop messages. Preserve native trade ID, product ID, maker side, price, size, exchange timestamp and the exact raw frame digest. Normalize taker side as the opposite of Coinbase's reported resting maker side. Do not assume the feed is a complete trade tape solely because the WebSocket remains connected.
- Subscribe to `heartbeat` and persist its native sequence and `last_trade_id` cursor as separate immutable evidence. Compare heartbeat cursor with received match IDs; any gap requires REST reconciliation and the current session must remain degraded until the persisted trade run and cursor are reconciled. A heartbeat confirmation held only in process memory is not sufficient for API failover eligibility.
- The Coinbase Exchange public market-data channels used here are unauthenticated. Do not introduce API keys, private channels or order-entry methods for this read-only collector.
- Persist book, trade and heartbeat/cursor evidence independently. Report healthy only after current-session book and trade rows are durable and the heartbeat cursor confirms the latest persisted match. Coinbase remains disabled for failover until the API independently verifies raw/normalized digests, a contiguous persisted trade-ID window and the persisted heartbeat cursor.

### Kraken Spot WebSocket v2

- Use the Kraken Spot v2 public endpoint `wss://ws.kraken.com/v2`; do not use Kraken Futures endpoints or mix Spot v1 and v2 payload semantics.
- Subscribe to the v2 `book` channel and `trade` channel for the exact native symbol (for example `BTC/USD`). Preserve the native `BASE/QUOTE` symbol and map it explicitly; do not convert USD into USDT.
- A book snapshot initializes the local book. Apply every update in the exact message order, including multiple changes to the same price level in one message. Remove levels whose quantity becomes zero. The v2 book payload includes CRC32 checksum information for snapshots and updates; verify the provider-defined checksum over the required top levels after applying the complete message. Any mismatch invalidates the entire local book segment and requires a fresh snapshot.
- Implement the Kraken v2 checksum algorithm from the v2 book-checksum specification, not the legacy v1 algorithm. Do not assume the checksum algorithm or payload field layout is interchangeable between versions.
- Preserve the native trade identifier, symbol, side, price, quantity and RFC3339 timestamp from each trade message. Treat the trade ID as a Kraken-local identifier; do not require Binance-style contiguous IDs.
- The v2 public market-data channels require no account authentication. No order-entry or private channel is in scope.
- As with other providers, publish healthy only after a checksum-valid book and fresh persisted trade evidence both exist in the current connection session. A reconnect resets readiness.

### Kraken Spot v2 implementation checkpoint

The following read-only implementation is now present on \`feature/multi-venue-market-data-failover\`:

- \`src/bot/kraken_spot_v2_adapter.py\` parses the exact Kraken v2 \`book\` and \`trade\` channels, preserves Decimal precision, maintains a venue-local L2 book, applies all level changes in message order, removes zero-quantity levels, and validates the provider CRC32 checksum over the top 10 asks followed by the top 10 bids.
- \`src/bot/kraken_spot_v2_evidence_collector.py\` supplies the public WebSocket v2 session supervisor, reconnect/reset handling, provider-scoped L2/trade evidence conversion, and persist-before-healthy callbacks.
- \`src/bot/collector.py\` wires independent per-symbol sessions behind \`KRAKEN_SPOT_COLLECTOR_ENABLED=false\` by default; \`KRAKEN_SPOT_MARKETS\` accepts explicit \`BASE:QUOTE\` values (default \`BTC:USD\`). Native USD is preserved and never substituted with USDT.
- Parser, checksum, evidence-bridge and opt-in configuration tests are included.

This checkpoint is not a failover qualification. The Kraken quality policy remains \`enabled=False\`; no API-side independent re-computation of Kraken raw trade and book checksum evidence has been added in this step, and no public-feed soak has been completed. Do not enable the collector in Railway or production. First pass CI, then add persisted-row integrity verification, run isolated local/public-feed tests, and complete a soak before considering DEMO eligibility. No credentials, private channels, order-entry methods, CEX execution or Railway changes are part of this work.

### Shared adapter acceptance gates

- Protocol version, endpoint, channel names, native symbol, and message type must be explicit configuration/constants and covered by tests.
- Parse numeric prices and quantities with `Decimal`; reject non-finite, zero/negative values and malformed timestamps.
- Preserve raw provider messages and recompute raw and normalized digests from persisted fields in the API eligibility check.
- Test snapshots, ordinary updates, multiple updates to one price level, zero-quantity deletion, duplicate/replayed events, invalid sequence/checksum, reconnect, malformed payloads, wrong symbols, stale/future timestamps and trade-ID collisions across venues.
- Neither provider becomes eligible merely because its WebSocket is connected. Both book and trade evidence must be protocol-valid, fresh, persisted and independently verifiable.
- Keep both collectors disabled by default until the full CI suite and isolated public-feed soak tests pass.

Official protocol references:
- Coinbase Exchange WebSocket overview: https://docs.cdp.coinbase.com/exchange/websocket-feed/overview
- Coinbase Exchange WebSocket channels (including level2 and matches): https://docs.cdp.coinbase.com/exchange/websocket-feed/channels
- Kraken Spot WebSocket v2 reference: https://docs.kraken.com/exchange/api-reference/spot-websocket
- Kraken Spot WebSocket v2 book channel schema: https://docs-legacy.kraken.com/api/docs/websocket-v2/book/
- Kraken Spot WebSocket introduction and v1/v2 distinctions: https://docs.kraken.com/exchange/guides/websockets/introduction

## Current implementation status

- The DEX-first execution / CEX-read-only analytics boundary above is mandatory. The CEX selector is data-source failover only and is not an execution-venue selector.
- Deterministic failover policy and tests exist on this feature branch.
- Binance Spot L2 now dual-writes the native snapshot/diff-depth checkpoint into `VenueSpotL2Evidence` while retaining the legacy order-book write. Its native checkpoint digest is verified separately from the generic Bybit/OKX snapshot/update hash scheme.
- Binance Spot aggTrade now dual-writes immutable venue-scoped trade evidence before the legacy aggregate-trade write. WebSocket and REST-recovery rows retain their parsed provider payload, canonical payload digest, event/receive/persist timestamps, aggressor side, exact Spot instrument and venue-local aggregate-trade ID.
- The read-only selector now checks the Binance trade payload digest and requires a recent persisted run of at least two consecutive aggregate-trade IDs for the exact instrument; it also checks event-time freshness. A single row, a sequence gap, a payload mutation or stale trade evidence is ineligible.
- The legacy aggregate-trade table and analytics flow remain intact. Venue evidence is written first so a later legacy-write failure can be repaired by the existing REST ID recovery without skipping missing venue evidence.
- Binance Spot L2 and aggTrade now both dual-write into the venue-aware evidence tables while retaining legacy writes for compatibility. Binance L2 checkpoint and trade payload/sequence integrity are verified separately. End-to-end public-feed soak and actual persisted selector qualification remain unverified; do not describe failover as operational yet.
- Bybit Spot book/trade parser and read-only public WebSocket transport exist; CI passed for commit 7d3d60d.
- Bybit Spot now has an opt-in main-collector integration on this feature branch. It starts one isolated supervisor per configured instrument and records per-instrument service heartbeats only after both book and trade evidence have been persisted. Unexpected fatal errors are retried per instrument so one market's storage/callback failure does not intentionally cancel peer markets.
- The Bybit collector remains disabled by default. To enable it in an isolated test environment only, set `BYBIT_SPOT_COLLECTOR_ENABLED=true` and optionally set `BYBIT_SPOT_MARKETS=BTC:USDT,ETH:USDC`. Markets use explicit `BASE:QUOTE` notation; the parser never guesses or substitutes quote assets and limits one collector to 20 markets.
- Enabling the collector does not select Bybit for strategies, activate failover, or enable trading. The evidence selector remains a separate read-only endpoint and execution remains disabled. It is CEX data-source observability only; DEX-first execution remains unchanged.
- OKX Spot now has an opt-in main-collector integration on this feature branch. It starts one isolated supervisor per configured `BASE:QUOTE` instrument, persists provider-native `seqId`/`prevSeqId`/`action` book evidence with those fields cryptographically bound into the v2 evidence chain and independently recomputed by storage and API, plus raw trade evidence, and reports healthy only after both channels have persisted in the current WebSocket session. Reconnect resets readiness; the collector remains disabled by default (`OKX_SPOT_COLLECTOR_ENABLED=true` is required in an isolated test environment). Enabling it does not select OKX for strategies, activate failover or enable trading.
- An end-to-end CI test now feeds native OKX book/trade messages through the adapter, collector bridge and real SQLite evidence store, then calls the read-only API selector and verifies that the persisted OKX source is eligible with both integrity checks valid. This is a deterministic fixture test, not a live-feed soak test.
- Coinbase Exchange has an opt-in public Spot transport and evidence collector using `level2_batch`, `matches` and `heartbeat`. Migration `0047_venue_spot_stream_checkpoints` adds immutable heartbeat/cursor evidence with raw payload digests and a chained evidence hash. The collector persists confirmed and unconfirmed heartbeat observations, including a heartbeat that exposes a missing-match gap before disconnecting. The read-only API independently recomputes checkpoint and raw-match digests, validates Coinbase product/trade identity, maker-to-taker side normalization, a contiguous persisted trade-ID window, and exact equality between the latest heartbeat cursor and latest persisted trade. Heartbeat proof expires after 3 seconds without a new checkpoint. The database readiness gate now requires the checkpoint table.
- Coinbase remains disabled for failover. Its `matches` channel may drop events, and REST trade backfill/reconciliation is not implemented. The new heartbeat proof detects and rejects a gap; it does not repair it or turn the channel into a complete historical trade tape. A real public-feed soak and end-to-end live persistence qualification are still outstanding.
- Kraken Spot v2 remains design-only. Its book checksum and trade channel require a separate native adapter/transport, persisted evidence, API integrity checks and isolated soak tests before it can qualify for failover.
- This document is a design checkpoint, not a claim that multi-venue failover is operational.


## Current Coinbase/Kraken soak readiness and rollout gate

### Implemented and covered by CI

- Coinbase Exchange: public `level2_batch`, `matches` and `heartbeat` transport; exact product binding; persisted heartbeat checkpoints; trade-cursor confirmation; fail-closed behavior on confirmed trade gaps; API validation of checkpoint chain and persisted trade evidence.
- Kraken Spot v2: public book/trade transport; native CRC32 book checksum validation; persisted snapshot/update evidence chain; reconnect snapshot roots; API validation of the complete bounded persisted L2 history and trade evidence.
- Both collectors persist book and trade evidence independently and are opt-in. The collector flags default to false:
  - `COINBASE_EXCHANGE_SPOT_COLLECTOR_ENABLED=false`
  - `KRAKEN_SPOT_COLLECTOR_ENABLED=false`
- Coinbase and Kraken automatic failover quality policies remain disabled. Their data cannot become the active failover source merely because a collector is running.
- The API venue selector is read-only and reports `execution_enabled=false`. It does not route orders.

### What remains unproven

No live public-feed soak has been completed yet. CI exercises deterministic fixtures and simulated transport behavior; it does not prove that the real endpoints remain connected, that persisted evidence stays fresh over time, or that reconnects and transient network failures behave correctly under real-world conditions.

### Safe soak requirements

Before starting a soak, create a dedicated isolated runner and disposable database. Do not reuse Railway, production databases/volumes, user funds, exchange credentials, or the normal trading/signal execution path. The runner must start only the Coinbase and Kraken public read-only collectors, keep their evidence stores separate by provider, and expose no order/execution capability.

Use the same canonical market only where both venues support it (initial candidate: BTC/USD, with Coinbase product `BTC-USD` and Kraken symbol `BTC/USD`). Do not map USD to USDT or merge venue-local books/trades.

Record, per provider and per market:
- connection uptime, reconnect count, time spent in starting/healthy/degraded states;
- latest book/trade event, receive and persistence ages;
- Coinbase heartbeat sequence, last-trade cursor, cursor confirmations and any detected gaps;
- Kraken checksum failures, snapshot resets and L2 history continuity failures;
- persisted book/trade row counts, database errors, callback timeouts and process restarts;
- CPU, memory, database growth and bounded-history behavior.

Suggested staged observation windows are 15 minutes (smoke), 2 hours (short soak), then 12–24 hours (extended soak). Any checksum/cursor failure, unexplained gap, stale feed, persistence error, repeated reconnect loop, resource growth without bounds, or API integrity rejection resets the qualification clock and requires investigation. A clean soak is evidence for DEMO consideration only; it does not authorize automatic failover or production/Railway activation.

### Next safe step

Implement and test the isolated soak runner and its bounded telemetry first. Only after that review should an explicitly approved local public-feed soak be started. Keep both collector flags off in shared/production environments until then.
