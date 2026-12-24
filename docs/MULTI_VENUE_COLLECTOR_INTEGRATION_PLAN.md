# Multi-Venue Collector Integration Plan

Status: implementation plan; no production collector or Railway deployment changes are authorized by this document.

## Goal

Collect public Spot order-book and trade data concurrently from each enabled venue, persist each venue independently, and select one eligible venue-local market context for downstream analysis. Fail closed when no venue has complete, fresh, validated evidence.

Initial provider priority (selection preference only):
1. `binance`
2. `okx_spot`
3. `bybit_spot`
4. `coinbase_exchange`
5. `kraken_spot`

## Non-negotiable invariants

- One isolated collector task/session per provider and instrument; no shared mutable order book between venues.
- Persist books and trades with provider, exact instrument, base/quote assets, `market_type=spot`, endpoint, upstream lineage, exchange event time, receive/persist times, protocol sequence/checksum metadata, and raw/normalized payload digests.
- A venue is eligible only when BOTH its own book and its own trade evidence are present, fresh, coherent, integrity-checked, persisted, and match the exact same instrument/base/quote/Spot market.
- Never combine one venue's book with another venue's trades. Never silently substitute USD for USDT, another quote asset, or Spot for Perpetual.
- On reconnect, discard in-memory state and obtain a fresh venue snapshot before publishing new evidence.
- Keep the active venue sticky while it remains eligible. Switch only to the next eligible provider by configured priority; do not flap on transient ordering changes.
- If the active venue fails and no alternative is eligible, report no active source and block dependent actions.
- This collector and selector are read-only. Execution remains disabled; no orders or wallet actions.

## Current implementation inventory

| Provider | Existing capability | Work still required |
|---|---|---|
| Binance | Existing Spot candle, order-book and aggregate-trade collection paths | Adapt its validated book/trade observations to the provider-neutral evidence contract; preserve existing sequence bridge checks. Investigate prior HTTP 451 separately; do not assume a Railway egress block. |
| OKX Spot | BTC-USDT adapter and reconnecting supervisor for books + trades | Generalize instrument mapping only with protocol tests, or explicitly limit first rollout to BTC-USDT. Wire callbacks to provider-neutral persistence and health reporting. |
| Bybit Spot | V5 orderbook.50 + publicTrade parser/state machine | Implement supervised WebSocket transport: subscribe/ack, heartbeat, idle deadlines, reconnect/backoff, clean snapshot reset, bounded callbacks, book + trade evidence persistence. |
| Coinbase Exchange | L2 batch WebSocket transport with snapshot/update evidence chain | Implement independent public trade feed and trade integrity/provenance; supervise both feeds and persist both evidence types. |
| Kraken Spot | L2 v2 WebSocket transport with checksum validation | Implement independent public trade feed and trade provenance; supervise both feeds and persist both evidence types. |

The Coinbase/Kraken transport currently observed is book-only. The Bybit module currently observed is parser/state-machine-only, not a reconnecting transport. Do not mark any of these providers live until the missing pieces are implemented and tested.

## Shared collector contract

Introduce a typed provider-neutral event/sample contract (or equivalent validated mapping) with:
- provider ID and canonical source ID;
- exact normalized instrument, base asset, quote asset, and Spot market type;
- endpoint ID and upstream lineage;
- event time, receive time, persistence time;
- channel kind: L2 book or trade;
- venue-native sequence/checksum metadata without flattening away protocol semantics;
- raw payload SHA-256 and canonical normalized payload SHA-256;
- for L2: snapshot identity, previous evidence hash, evidence hash semantics, and update/checkpoint metadata;
- for trades: venue trade ID, side, price, base quantity, quote quantity, and canonical digest.

Adapters remain responsible for protocol-specific validation. The shared layer validates identity, timestamps, finite positive numeric values, provenance, and persistence result. It must not reinterpret one venue's sequence rules as another venue's rules.

## Lifecycle and orchestration

1. Configuration explicitly enables provider/instrument pairs and defines priority, freshness limits, queue bounds, callback timeouts, and reconnect backoff.
2. Start one supervised task per enabled provider/instrument. Book and trade channels may share a venue socket where supported, otherwise they run as separately supervised channels whose health is combined for eligibility.
3. On session start/reconnect, subscribe and validate acknowledgements; do not publish before a valid initial book snapshot and required channel readiness.
4. Parse and validate each message with the venue adapter. A malformed message, sequence/checksum fault, stale/future timestamp, queue overflow, callback timeout, or idle deadline marks that venue degraded and invalidates the affected session state.
5. Persist each validated sample to the provider-neutral venue evidence tables. A sample is not eligible until persistence succeeds and can be read back through the repository path.
6. Publish per-provider health and evidence ages. The selector consumes persisted evidence only; it does not trust a transport's in-memory healthy flag alone.
7. Recompute the sticky active provider for each exact instrument/base/quote/Spot context. Return explicit reason codes and per-provider diagnostics.
8. On total source loss, expose no active provider and fail closed. Recovery requires fresh snapshots and newly validated trades; stale pre-disconnect state must not revive a provider.

## Rollout sequence

### Phase 1 — Contract and repository tests
- Add typed shared contract and strict validators.
- Add contract tests for identity mismatch, quote mismatch, non-Spot market, stale/future timestamps, invalid numeric values, malformed digests, and provider lineage.
- Add tests proving venue-local book/trade isolation and persistence read-back requirements.

### Phase 2 — Provider adapters and transports
- Wire Binance to the contract without weakening existing sequence checks.
- Complete Bybit supervised transport and trade persistence.
- Complete Coinbase and Kraken trade feeds and supervisors.
- Generalize OKX only behind protocol-level tests; BTC-USDT-only is acceptable for an initial restricted rollout.

### Phase 3 — Collector orchestration
- Add bounded per-provider tasks, independent health/heartbeats, cancellation-safe shutdown, jittered reconnect, and backpressure.
- Ensure one provider failure does not cancel healthy provider tasks.
- Ensure task restart invalidates in-memory state and requires a fresh snapshot.

### Phase 4 — Evidence selector integration
- Use persisted book + trade evidence for the exact same provider and market identity.
- Retain sticky selection and configured priority.
- Add tests for provider failover, recovery, no-eligible-source, quote mismatch, and prevention of cross-venue mixing.
- Keep execution disabled.

### Phase 5 — Isolated validation before deployment
- Run unit, integration, migration-compatibility, lint, and CI checks on this feature branch.
- Use isolated test databases and simulated/fake WebSocket streams first.
- Only after explicit approval consider a separate Railway test service. Do not alter the live API, PostgreSQL service, volume, production collector, or apply migrations to the live database as part of this work.

## Acceptance criteria

- All enabled venues are monitored concurrently and report independent health.
- Each provider's book and trades are independently validated and persisted with auditable lineage.
- Selector never mixes venues or market identities and never chooses stale or partially evidenced providers.
- Failover is sticky, deterministic, observable, and fail-closed.
- Reconnect always starts from a fresh snapshot.
- Tests cover malformed, stale, delayed, disconnected, replayed, duplicated, and cross-provider evidence.
- Execution remains disabled and no live orders are possible through this subsystem.
