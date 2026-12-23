# Multi-venue market-data monitoring and failover

Status: first policy milestone implemented on `feature/multi-venue-market-data-failover`; exchange adapters and production startup wiring remain separate, unapproved work.

## Decision

The system should **collect and monitor all configured public Spot venues concurrently**, not wait until Binance fails before connecting another venue. Failover is a separate consumer-selection decision. This gives early warning, warm alternate books, comparative analytics, and faster recovery while avoiding a single-provider blind spot.

Initial venue registry:

| Provider ID | Venue | Spot market-data role | Instrument caveat | Implementation state |
|---|---|---|---|---|
| `binance` | Binance Spot | primary candidate | BTCUSDT | Existing Binance REST/WS path; HTTP 451 still not reproduced from Railway sidecar |
| `okx_spot` | OKX Spot | first USDT fallback candidate | BTC-USDT | Isolated adapter/stream work exists; not wired into the main collector |
| `bybit_spot` | Bybit Spot | additional USDT fallback candidate | BTCUSDT | Candidate; dedicated parser/transport/trade adapter still required |
| `coinbase_exchange` | Coinbase Exchange | USD market source | BTC-USD | Isolated L2 transport/evidence runner exists; not wired into startup |
| `kraken_spot` | Kraken Spot | USD market source | XBT/USD (native) | Isolated L2 transport/evidence runner exists; not wired into startup |

The provider identifiers are not a claim that every adapter is already operational. Bybit is now a first-class planned provider and must receive the same protocol, lineage, test, and soak review as the others.

## Runtime architecture

1. **Parallel collection:** every enabled venue has its own independent read-only connection(s), parser, reconnect supervisor, health record, and append-only evidence. One provider's outage must not cancel or overwrite another provider's collector.
2. **Warm standby:** alternate feeds run continuously. A standby is eligible only after its own snapshot, native sequence/checksum rules, fresh updates, trade coverage, provenance validation, and successful persistence have passed.
3. **Per-venue isolation:** keep order books and trade streams separate by venue, native instrument, quote currency, and market type. Never synthesize one book by merging levels from several exchanges.
4. **Coherent failover package:** execution-quality consumers must select book and trade-flow evidence from the **same venue and exact instrument**. A healthy book with a broken trade stream is not a valid replacement package. Price/candle analytics may independently compare other venues but cannot satisfy this gate.
5. **Explicit quote matching:** BTC/USDT may fail over only to another BTC/USDT Spot instrument. Coinbase BTC-USD or Kraken XBT/USD cannot silently replace it. USD/USDT conversion requires a separately sourced, fresh, independently validated conversion observation and a distinct policy.
6. **Fail closed:** no eligible venue means no new dependent signal/risk. Stale, malformed, unpersisted, unknown-lineage, crossed, or protocol-invalid evidence is excluded; never relabel it as another provider.
7. **No flapping:** retain the current healthy venue while it remains eligible. If it fails, choose the next healthy provider by configured priority. Recovery pre-emption back to a preferred venue requires a separate stable-recovery/hysteresis policy and must not be an incidental side effect of reconnect.
8. **Observability:** report every venue's state, last book/trade event and receive timestamps, freshness, sequence/checksum state, persistence state, quote instrument, lineage, failure reason, active consumer venue, and failover/recovery events. A connection-open event alone never means healthy.

## First policy milestone

`src/bot/market_data_failover.py` introduces a pure, deterministic policy:
- allowlists Binance, OKX Spot, Bybit Spot, Coinbase Exchange, and Kraken Spot;
- requires a healthy, fresh, protocol-validated, persisted book **and** trade stream from one provider;
- checks exact base/quote instrument and expected direct-exchange upstream lineage;
- selects a preferred eligible venue, fails over when the current one is unhealthy, and keeps a healthy active fallback sticky to avoid flapping;
- returns explicit exclusion reasons and never authorizes execution.

This module is not yet called by `collector.py`, `market_data_quality.py`, or signal/risk policy. Its tests prove policy behavior only; they do not prove external connectivity or working exchange adapters.

## Bybit protocol requirements

Official Bybit V5 public Spot endpoint: `wss://stream.bybit.com/v5/public/spot`. Public order-book topic is `orderbook.{depth}.{symbol}`; public trades topic is `publicTrade.{symbol}`. Use Spot category only for this Spot feed, not linear perpetuals. The order-book stream emits snapshots and deltas; quantity zero removes a level, a new snapshot replaces the local book, and update ID `u=1` signals reinitialization. Preserve `u`, `seq`, exchange event timestamps, and receive timestamps. On reset, discontinuity, malformed message, crossed book, or reconnect, discard the local image and require a fresh valid snapshot before healthy status. Do not confuse the matching-engine `seq` (not necessarily consecutive) with the update ID. Trade events must preserve each trade's native ID, side, price, quantity, and event time; duplicate/reordered trade handling must be tested independently.

Official references:
- https://bybit-exchange.github.io/docs/v5/ws/connect
- https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook
- https://bybit-exchange.github.io/docs/v5/websocket/public/trade

### Bybit Spot adapter milestone (in progress)

- Added `src/bot/bybit_spot_adapter.py`: strict Spot L2 snapshot/delta parser and public-trade parser with bounded trade-ID deduplication.
- Added `src/bot/bybit_spot_transport.py`: read-only public WebSocket transport subscribing to the depth-50 Spot book and public trades on one connection; validates subscription acknowledgement, sends application-level JSON ping every 20 seconds, enforces pong timeout, freshness, callback deadlines, and evidence-chain checkpoints.
- Added mocked transport tests; they do not depend on live Bybit availability.
- Parser treats `u=1` delta as a reset requiring a new snapshot. It requires the update ID to advance, but allows gaps because this standard depth-50 stream contract does not establish a consecutive-update guarantee. The cross-sequence may repeat; it is used for ordering comparisons and is rejected only if it moves backwards.
- The transport is not yet wired to the common collector, persistence allowlist, health report, or failover consumer. It must not be considered production-eligible until those contracts and sustained read-only soak tests are complete.

## Implementation sequence

1. Complete provider-neutral L2 and trade evidence contracts for every venue without weakening the Binance path.
2. Implement Bybit Spot book and public-trade adapters using Bybit-native snapshot/update and trade semantics.
3. Add a common concurrent supervisor that starts/stops each configured provider independently and persists per-provider heartbeats and observations.
4. Wire existing Coinbase/Kraken/OKX isolated runners into that supervisor only after their matching trade adapters and persistence contracts exist.
5. Replace the Binance-only execution-quality binding with a venue-coherent evidence package. The package must bind provider, instrument, quote, book snapshot/update evidence, trade window/coverage, lineage, event/receive times, and persistence identity.
6. Run deterministic mock-server tests for all adapters and failover; no CI test may depend on live exchange availability.
7. Run read-only network preflight and sustained multi-venue paper-data soak from the chosen hosting provider. Check regional availability and rate limits without using credentials.
8. Only after independent review and soak evidence, consider enabling providers in the application runtime. No Railway deployment, database migration, live trading, or source-quorum promotion is authorized by this milestone.

## Required acceptance tests

- All configured providers connect and collect concurrently; failure of one does not cancel the others.
- Binance unavailable while OKX/Bybit are healthy -> select the highest-priority eligible USDT venue.
- Binance recovers while fallback remains healthy -> keep fallback until explicit stable-recovery policy promotes primary.
- Active fallback fails -> switch to next eligible venue without mixing books or trade streams.
- Book healthy but trades stale/missing -> provider is ineligible for execution-quality failover.
- Snapshot reset, sequence gap, checksum failure, duplicate trade ID, timestamp skew, persistence failure, unknown lineage, and quote mismatch all block that provider.
- USD books never satisfy a USDT request without a separately validated conversion path.
- If no coherent venue remains -> block dependent signals and new risk.
- Every failover and recovery transition is persisted and visible in health/status APIs.

## Safety boundary

Public read-only market-data only. No account authentication, private channels, orders, withdrawals, API keys, or live execution. This milestone changes source code/docs on an isolated feature branch only; it does not deploy to Railway or alter PostgreSQL.
