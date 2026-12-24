# Market-data ingestion, order books and feed integrity

**Research date:** 2026-12-24  
**Status:** source-backed engineering findings; no production code changed.

## 1. Hummingbot — explicit separation of source, tracker and normalized book

### Observed upstream practices
- Connector architecture separates venue connector, API data source, order-book tracker and order-book representation.
- The data source retrieves/parses/queues snapshot, diff and public-trade messages; the tracker maintains books per trading pair.
- The documentation emphasizes exchange timestamps/nonces/sequence identifiers. Where sequence data exists, deltas should only be applied when sequence continuity is valid; where it does not, locally assigned receive timestamps and snapshot-relative ordering are used.
- Connectors expose venue-specific details rather than assuming all venues have identical message semantics.

### Lessons for our existing Coinbase/Kraken/Bybit/OKX work
- Keep venue-native parsers and sequence gates at the adapter boundary. Normalize only after validating native semantics.
- Do not silently drop malformed levels or repair invalid sequence chains by guessing.
- Treat snapshot + diff reconstruction as a state machine with explicit states: awaiting snapshot, synchronized, stale, gap detected, resynchronizing, failed.
- Track event time and receive time separately; monitor their skew and monotonicity.
- A heartbeat alone does not prove a valid book. Health should include last valid snapshot, last valid diff, sequence continuity, checksum status where available, and data age.
- Fail closed: invalid/stale/incomplete book means no signal that depends on depth.

### Source-code inspection: bounded and sampled latency telemetry

The upstream Hummingbot `order_book_tracker.py` includes per-pair and global metrics for processed/rejected diffs, snapshots and trades, message rates and processing latency. Its latency accumulator uses a bounded rolling deque (100 recent samples) and samples one out of every ten messages by default, while still counting every message and maintaining min/max. The implementation explicitly aims to reduce overhead on high-frequency streams.

Potential lesson: keep high-frequency operational telemetry bounded and sample detailed latency observations while preserving exact event counters and error counters. Sampling is appropriate for performance telemetry, not for raw market events, fills, order-book evidence or audit records. The current implementation's sampled average is approximate, so any project adoption should label it as sampled/estimated and validate its statistical behavior.

Source: https://github.com/hummingbot/hummingbot/blob/master/hummingbot/core/data_type/order_book_tracker.py

## 2. Hummingbot — configurable sampled market data

Its market-data collector exposes configurable sampling interval and order-book depth and stores snapshot-like records in SQLite. This is useful for liquidity-regime analytics, spread/depth history and broad monitoring.

**Recommended split:** sampled depth for long-horizon analytics; raw snapshot/diff evidence for short-window reconstruction, feed qualification and incidents. Never present sampled snapshots as a complete order-book event stream.

## 3. OctoBot — causal event replay

OctoBot's backtesting package replays historical market/social data through the same channel infrastructure used by live connectors. Its simulated clock advances timestamps and drains data/evaluator/strategy work in priority order before advancing to the next tick.

**Potential lesson:** build one normalized event pipeline with pluggable live and replay sources. The same transformations, source-quality checks and evaluator ordering should run in live-data observation and historical replay, while execution sinks remain separate.

This can reduce divergence between research and live observation, but it requires deterministic event ordering, recorded input versions and controlled clocks.

## 4. NautilusTrader — event-driven catalog and staged writes

NautilusTrader uses typed Arrow schemas and a Parquet catalog; a streaming writer can stage incoming records and periodically promote them to queryable catalog files.

**Potential lesson:** raw events can be validated and staged into bounded segments, then promoted to analytical storage after a segment closes and passes validation. This is a candidate for high-volume L2/trade history, not a replacement for active order-book state or transactional records.

## 5. Recommended canonical market event envelope

This is a proposal for evaluation, not an instruction to rewrite current schemas:

- `venue`, `instrument_id`, `base_asset`, `quote_asset`
- `event_type` (snapshot, delta, trade, ticker, funding, heartbeat, status)
- `exchange_event_time`, `received_at`, `normalized_at`
- venue-native sequence/cursor/checksum fields, preserved without lossy conversion
- `source_connection_id`, `source_session_id`, `collector_version`
- `schema_version`, `payload_hash`, `previous_hash` where hash-chain evidence is used
- `quality_state`, `validation_errors`, `recovery_generation`
- original native payload reference or retained payload where required for audit/replay

Never use a generic cross-venue sequence field if it erases the venue's actual sequence semantics. Keep native fields and map them into a common validation result.

## 6. Multi-source failover lessons
- A source should be eligible only if it matches the same canonical instrument and quote currency, has a fresh valid book, and passes its venue-specific continuity checks.
- Do not splice half a book from one venue with half from another. A venue's book is one coherent state.
- Switching primary source must create an explicit source-generation transition in telemetry/audit.
- If all sources are stale, sequence-broken or invalid, mark the instrument unavailable; do not silently reuse the last good quote indefinitely.
- Compare independent sources for plausibility, but do not assume two venues' prices or liquidity are interchangeable.

## 7. Data-quality metrics to collect
- reconnect count and duration;
- time since last valid snapshot/diff/trade;
- sequence gaps, out-of-order events, duplicate IDs and checksum failures;
- snapshot-to-synchronized duration;
- exchange-event-to-receive latency distribution;
- stale-book duration and failover count;
- depth at fixed bps bands and notional bands;
- spread, mid-price divergence, microprice/imbalance and trade aggressor flow;
- raw bytes/event and bytes/minute by venue/instrument;
- replay equality: reconstructed state from retained data versus recorded checkpoints.

## Primary sources
- Hummingbot connector architecture: https://hummingbot.org/connectors/connectors/architecture/
- Hummingbot order-book sequence handling: https://hummingbot.org/connectors/connectors/architecture/
- Hummingbot connector build requirements: https://hummingbot.org/connectors/connectors/build/
- Hummingbot market-data collector: https://hummingbot.org/client/global-configs/data-collector/
- NautilusTrader catalog: https://nautilustrader.io/docs/latest/concepts/data/catalog/
- NautilusTrader streaming writer: https://nautilustrader.io/docs/latest/how_to/stream_parquet_catalog/
- OctoBot event-driven backtesting: https://oss.octobot.online/developers/packages/backtesting
