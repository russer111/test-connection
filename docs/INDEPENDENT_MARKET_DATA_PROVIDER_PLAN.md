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

## Implementation sequence

1. Add provider contracts and typed envelopes for book snapshots, book deltas, and trade events; keep raw payload evidence and lineage.
2. Implement isolated Coinbase and Kraken public read-only clients with deterministic parsers and strict validation.
3. Add unit tests for malformed messages, duplicate/out-of-order sequence IDs, snapshot recovery, stale/future timestamps, disconnects, symbol mapping, and queue/backpressure limits.
4. Add PostgreSQL integration tests for persistence, restart recovery, idempotency, and health transitions.
5. Add CI smoke tests with mocked WebSocket servers; CI must not depend on external exchange connectivity.
6. Run a separate opt-in network preflight from the chosen hosting provider. Capture DNS/TLS/connectivity, endpoint response, geographic restrictions, and timestamps. Do not weaken CI or risk gates to accommodate a blocked runner.
7. Compare venue coverage and source lineage over a sustained paper-data soak before using any new source in signal calculations.

## Explicit non-goals

- No trading endpoints, account authentication, API keys, order placement, or withdrawal permissions.
- No cross-venue synthetic order book.
- No assumption that a public venue's book is executable liquidity on THORChain.
- No automatic promotion of a new source to a trusted quorum.
- No production enablement until independent review and target-host network preflight pass.

## Current safety state

The application remains read-only / Paper Trading. Missing market data remains unknown/degraded, not zero. OIDC remains disabled by default. This plan does not authorize deployment, paid services, or live execution.
