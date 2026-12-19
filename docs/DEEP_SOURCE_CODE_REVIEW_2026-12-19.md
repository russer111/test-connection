# Deep source-code review: charting, market data and order-flow terminals — 2026-12-19

## Retrieval method and limits

A full `git clone --depth 1` was attempted for OpenAlgo Charts. The execution container could not resolve `github.com` (DNS/network unavailable), so full repository archives could not be downloaded into the local filesystem. To avoid claiming a clone that did not happen, this report records the alternative actually completed: public GitHub repository trees were enumerated recursively and complete selected source files / test files were fetched through the connected GitHub source interface for code reading.

Repositories and inspected source revisions:
- `marketcalls/openalgo-charts`, master, inspected head `ae9b700a5776e9c64e7fcd1764becd762365262e` (Apache-2.0).
- `dylanpersonguy/OpenCharts`, main, inspected head `0deff156fa11348e8b05c5cc34c772caa05d8060` (MIT; includes TradingView Lightweight Charts under Apache-2.0 attribution).
- `ordercraft-hq/terminal`, main, inspected head `f88164299fb78f038b63d35f394875fca109e533` (MIT).

This was static source inspection only. These external projects were not built or run; no live data session, performance benchmark, security audit, or independent verification of their README claims was performed. No external code was copied into our repository.

## 1. OpenAlgo Charts: feed lifecycle, bar correctness and chart-state boundaries

### Source modules inspected
`src/feed/types.ts`, `src/feed/candle-builder.ts`, `src/feed/openalgo-live.ts`, `src/feed/openalgo-ws.ts`, `src/feed/request-pool.ts`, `src/feed/data-controller.ts`, `src/feed/timeframe-feed.ts`, `src/feed/timeframe-live.ts`, `src/profile/footprint-aggregator.ts`, `src/profile/footprint-classify.ts`, `src/profile/footprint.ts`, `src/profile/volume-profile.ts`, `src/indicators/flow.ts`, `src/indicators/open-interest.ts`; adapter conformance, data-controller repair, hardening live-feed and volume tests; feed/replay reference docs.

### Feed contract and ownership
The core chart depends on a broker-neutral `DataFeed`: history, optional paginated history, optional cache, optional live bar subscription, optional depth subscription and symbol search. Quotes are a separate optional `QuoteFeed`, not silently synthesized from the last candle. Trade/execution interfaces are separated from the market-data contract. This is a sound separation: a renderer should not import broker SDKs or own exchange connection policy.

Subscriptions return explicit unsubscribe functions. The composed live feed reference-counts consumers by symbol/mode so closing one chart pane cannot unsubscribe a stream still needed by another. It negotiates the maximum depth requested by attached consumers and upgrades the remote subscription when a deeper consumer arrives.

### WebSocket lifecycle
The OpenAlgo WS client has a positive authentication acknowledgement gate: it sends no market subscriptions until authentication succeeds (unless a deliberate compatibility override is enabled and warned). It distinguishes transport open from authenticated/live state. It has a liveness watchdog, application ping support, reconnect with exponential backoff and jitter, and resubscribes active subscriptions after reconnection. Client-generated warnings distinguish auth timeout/failure, reconnect exhaustion, heartbeat death and resync/sequence warnings.

**Transferable lesson:** the collector must expose separate transport-connected, authenticated, subscribed, first-data-received and last-data-received states. Our BTC feed logs should never treat socket open as source health.

### History request pool and controller
The request pool:
- defaults to at most four concurrent history jobs;
- coalesces identical in-flight requests using symbol/exchange/interval/range/count/cache flag and data variant as the key;
- allows each consumer to cancel independently; the shared underlying request is cancelled only when its consumers are gone;
- enforces deadlines, copies returned bars and orders queued work by priority.

The data controller:
- validates finite OHLC and OHLC geometry, nonnegative finite volume;
- deduplicates bars by timestamp and sorts ascending;
- uses generation tokens and AbortController to stop old symbol/range requests publishing after a newer request;
- distinguishes idle/loading/ready/empty/refreshing/stale/error/unsupported;
- supports bounded history paging, optional polling, refresh on bar close and refresh on detected bucket gaps;
- during repair buffers live observations and merges them with authoritative REST history, retaining newer live close while allowing closed historical bars to be corrected;
- exposes stale/error state instead of hiding a failed refresh.

This is a strong reference for robust historical/live seam management. It is not a sequence-numbered trade/order-book validator: it solves candle delivery and reconciliation, a different layer.

### Candle builder details and caveat
The pure deterministic candle builder supports:
- fixed or calendar/session-specific bucket starts;
- either last-traded-quantity summation or cumulative-day-volume differencing;
- day counter reset handling;
- historical seeding and reconciliation;
- provisional bars when the builder starts mid-bucket without seeing the true open;
- authoritative correction of a provisional open and union of observed high/low;
- open interest as a level (latest observation), not a sum.

One default late-tick policy, `foldIntoBar`, folds an older tick into the currently active bar. This may be acceptable for some chart presentation policies but is not appropriate for our validated market-data evidence or trade sequencing: a late/out-of-order trade must not be made to look like a current-bar trade. For our collector, preserve event timestamps and sequence identity, reject/quarantine late events from continuity evidence, and let an explicit repair/replay path rebuild history.

The volume builder carefully distinguishes trade quantity from cumulative day volume. This is useful because adding cumulative totals to a candle repeatedly double-counts volume.

### Higher timeframe aggregation
The timeframe wrapper derives only compatible whole bars, respects exchange session calendars and native interval aliases, pages source history under declared retention and per-call limits, and refuses unbounded loops (512 page calls / 100,000 observations). Live aggregation bootstraps the active bucket, buffers while loading, marks provisional coverage, and requests resync on reconnect. This is more robust than blindly flooring Unix timestamps into all calendar periods.

### Footprint and profile honesty
Footprint aggregation requires classified bid/ask trade-by-trade events. The classifier can use quote-at-trade (at/above ask = buyer-initiated, at/below bid = seller-initiated) and falls back to tick rule inside spread or when quotes are absent/crossed. Tick rule itself infers side from price movement and carries previous side on unchanged prices; it is not exchange-reported aggressor truth. First print of a fresh classifier is assumed buy by that implementation, which should be surfaced as an initialization limitation if adopted.

Volume Profile from OHLCV explicitly spreads a bar's volume uniformly across its high-low price buckets; this is approximate. Exact price distribution requires trades. This distinction must be visible in our future statistics UI.

Open interest is treated as an observed level; missing observations break the line rather than becoming zero. OI change is calculated only between adjacent valid observations. The long/short buildup heuristic combines price direction and OI direction, but remains a heuristic regime label, not a directly observed long-vs-short account count.

## 2. OpenCharts: UI adapter boundary and demo realism

### Source modules inspected
`src/adapter/types.ts`, `src/adapter/conformance.ts`, `src/adapter/demo.ts`, `src/services/demo/feed.ts`, `src/components/MarketDataBridge.tsx`, `examples/binance-adapter/binance-adapter.ts`, plus adapter, Binance adapter and live tests.

The adapter contract separates `marketData`, optional `trading` and optional `storage`. Market data defines symbol list, historical candles oldest-first with from/to pagination, optional quote, live tick/candle subscription, connect/disconnect, connection-state changes and symbol-interest hints. Without a trading adapter the terminal is read-only. This is a clean boundary for a future terminal UI that we should preserve.

Conformance tests check:
- oldest-first candle order and finite OHLC;
- second precision timestamps (not accidental milliseconds);
- requested limit and historical from/to window;
- live tick shape and connection lifecycle;
- subscription cleanup;
- trading checks disabled by default, because enabling them submits and closes orders and must only be done against paper/sandbox.

The example Binance adapter is explicitly a top-of-book quote stream (`@bookTicker`), not a trade tape. It uses public klines for history, maps milliseconds to seconds, caps REST requests at 1,000 bars and adjusts the exclusive upper boundary for Binance's inclusive endTime. It hardcodes symbols/tick sizes for the demo. This is suitable to drive a quote/chart example, but does not produce actual trade delta, footprint, or a full depth book.

The bundled demo feed is especially instructive about simulation: it replays actual historical one-minute closes at 600ms intervals, walking backwards and ping-ponging through the past. It emits synthetic bid/ask around each historical close with a synthetic spread and current wall-clock timestamp. Thus the price values originated in real history, but the apparent live event timing and quote spread are simulated. The source comments say this explicitly. Do not equate historical prices replayed as current-time ticks with a connected live exchange feed.

The global MarketDataBridge keeps the market-data WebSocket subscriber above the page-level ErrorBoundary so an ordinary route/panel failure does not silently tear down all market subscriptions. It coalesces REST query invalidations and batches position updates to reduce UI churn. This is a presentation/state-management lesson, not feed validation.

## 3. OrderCraft: server-side L1/L2 normalization, delta and provider routing

### Source modules inspected
`internal/datafeed/provider.go`, `internal/datafeed/types.go`, `internal/datafeed/coordinator.go`, `internal/datafeed/aggregator.go`, `internal/datafeed/cache.go`, Binance provider, DataBridge provider, tests for aggregation, DataBridge and adversarial synthetic series, `frontend/src/components/ChartPane/liveCandleMerge.ts`, volume profile calculator, and provider guide.

### Provider capability model
OrderCraft defines a base L1 provider for symbol search, historical candles and candle subscription, then an L2 extension for trade ticks, order-book depth, footprint history and footprint subscriptions. Tick records include timestamp, optional nanoseconds, price, quantity, side, symbol and trade ID. Depth has its own timestamp and levels. Delta bars preserve total volume, bid/ask volume, delta, CVD and intra-bar min/max delta.

This capability-tier approach is useful: do not advertise footprint or depth heatmap just because a provider returns OHLCV.

### Coordinator and cache
The coordinator routes `EXCHANGE:SYMBOL` to an explicitly named provider and deliberately does not silently fall back when a user explicitly names a provider that is not configured. Bare symbols may use a documented default. It owns timeframe aggregation, pagination/backfill, symbol routing, a bounded in-memory candle cache and SingleFlight deduplication.

The inspected cache is an LRU/TTL cache with copies returned to callers, reducing accidental mutation of shared cached arrays. In this implementation the coordinator's default candle cache is 1,000 entries with 10-second TTL. Useful for chart request efficiency; it is not a durable market-data archive.

### DeltaAggregator behavior
The Go `DeltaAggregator` updates OHLC, volume, bid/ask volume, delta, cumulative delta, intra-bar min/max delta and per-price footprint cells incrementally. It quantizes prices by tick size and groups trades into price tiers. Unknown aggressor side is inferred with a tick rule from the previous price; unchanged prices inherit previous side; the first unknown print defaults to buy. Time-based bars reject ticks whose bucket is older than the active bar. Range bars use price movement thresholds and monotonic time keys.

**Important review point:** `TickData` carries a `TradeID`, but the inspected aggregation routine itself does not deduplicate by that ID. Deduplication may occur upstream in a provider or bridge; that must be verified before trusting exactly-once volume/CVD. Our own persistence path should enforce a unique exchange/source+symbol+trade-id key (or another explicit identity) before aggregation.

### DataBridge as an external L2 dependency
The DataBridge provider is a separate service integration, not a self-contained exchange websocket adapter. It reads REST/WS URLs and credentials from environment, maintains multiple subscriber registries (candles, ticks, depth, footprint), owns reconnect/supervisor channels and has a live-candle polling supervisor for times when the WS stream is inactive. This is a useful separation of the exchange/bridge process from the chart server, but introduces an extra dependency whose health must be surfaced independently. Its integration tests skip live checks when the bridge is not running, so those skipped tests are not proof of a working connected feed.

### Session aggregation and front-end merge
The session bucketer has CME-specific 18:00 America/New_York logic for intraday, daily, weekly and monthly bars. This is a reminder that UTC-flooring is not sufficient for session-based instruments. The front-end live candle merge sanitizes finite OHLC and sorts/deduplicates timestamps before handing data to Lightweight Charts, because the renderer expects strictly ascending unique time keys. This last sanitization is a UI guard, not a replacement for server-side validation or event continuity.

### Volume profile
The inspected OrderCraft frontend volume-profile routine distributes candle volume across overlapping price bins in proportion to overlap between each candle's high-low range and each bin; it divides an up/down candle's estimated volume based on candle direction. This is still a bar-range approximation, not observed volume-at-price. It must not be labelled as true footprint or tape-derived profile.

## 4. Cross-project conclusions for our system

### Patterns worth adopting
1. Strict interfaces: separate market-data contracts from trading/execution contracts.
2. Independent source lifecycle: connecting, authenticated, subscribed, first event, last event, stale, reconnecting, failed.
3. Explicit history/live reconciliation: bounded history paging, request deadlines, cancellation, stale-state retention, live buffering and authoritative repairs.
4. Distinguish event time, receive time and persistence time; preserve source IDs and sequence cursors.
5. Deduplicate trades before aggregation; make exactly-once semantics explicit.
6. Treat aggressor side as source-reported or inferred; preserve confidence/provenance and do not silently promote tick-rule guesses to exchange truth.
7. Mark footprint/volume-at-price exact only when sourced from trade-level data; mark OHLC-based profile as approximate.
8. Keep OI/funding/liquidations as independent slower data sources, not synthetic fields on candle streams.
9. Make chart renderer consume normalized backend data; no chart-side source inference.
10. Adapter conformance tests should include timestamp units, sort/unique, pagination, duplicate IDs, reconnect/backfill, stale/no-data, unsubscribe, malformed OHLC and synthetic-vs-live labels.

### What we should not copy blindly
- OpenAlgo's late-tick fold-into-current-bar display policy for our strict evidence path.
- Tick-rule inferred aggressor side as if it were exchange-provided truth.
- Any demo replay that stamps historical prices with current timestamps as a live-feed qualification.
- Top-of-book quote feeds as a substitute for trades or full depth.
- OHLC range-distributed volume profiles as exact volume-at-price.
- OrderCraft's DataBridge integration as a direct replacement for our Binance collectors without verifying bridge health and trade deduplication.

### Recommended THORCHAIN implementation order
A. Finish and validate BTCUSDT read-only data collection and persistence with independent trades/depth/candle evidence.
B. Add explicit event identity/deduplication and separate exchange-event, receive and DB-write timestamps where absent.
C. Add a normalized analytics read model with provenance/quality metadata.
D. Add read-only API endpoints and replay fixtures for candle/volume/delta/coverage.
E. Only then evaluate Lightweight Charts or OpenAlgo Charts as the UI layer. No trading panel or execution API is required for the first analytics terminal.

## Decision and non-actions

This report is research only. No source from the reviewed repositories was copied into our codebase; no dependency was added; no Railway service/config was touched; no collector, Paper Observer, Risk Runtime, strategy or execution path was launched; no orders were placed. The external repositories were not locally cloned because the container could not resolve GitHub DNS. Selected full source files were instead retrieved via the connected GitHub source interface for static reading.
