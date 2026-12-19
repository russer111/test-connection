# Open-source market terminals and charting architecture audit — 2026-12-19

## Scope and method

Reviewed public source code and project documentation for chart rendering, market-data adapters, realtime delivery, order-flow aggregation, trading statistics, history pagination, feed health and replay. This was a targeted source review through public GitHub files; repositories were not cloned or run, and no benchmark or live-feed conformance test was performed. Findings below distinguish code inspected from README claims.

Repositories inspected:
- TradingView Lightweight Charts: https://github.com/tradingview/lightweight-charts
- OpenAlgo Charts: https://github.com/marketcalls/openalgo-charts
- OpenCharts: https://github.com/dylanpersonguy/OpenCharts
- Order Flow Tracker: https://github.com/zadescoxp/order-flow-screener
- TradeX: https://github.com/saifullahshafin/open-source-tradingview
- OpenBB Platform: https://github.com/openbq-org/OpenBB

## Findings by project

### 1. TradingView Lightweight Charts — rendering engine, not a market-data service

The library accepts caller-provided series data (for example `setData`) and renders it efficiently on HTML5 canvas. Plugins extend rendering and interaction. It does not itself fetch Binance data, maintain an exchange connection, validate exchange sequence numbers, or calculate a trustworthy trading ledger. Those responsibilities belong to the host application.

**Use in our project:** a strong lightweight chart renderer for OHLCV, volume, indicator overlays and synchronized views, once our backend exposes validated historical and live data. The repository is Apache-2.0 and requires the TradingView attribution notice/link described in its README.

### 2. OpenAlgo Charts — modular chart engine with clear host/feed boundary

Inspected its README and architecture document. The host supplies market data; chart code owns rendering, studies, drawings, alerts and replay. Its architecture is split into feed, model, indicators, profile, replay, trade, transform, rendering and widget modules. The documented data-feed interface supports historical and live data; the host retains responsibility for broker capabilities and source snapshots. Recent releases explicitly describe history/live candle continuity, session-aware higher-timeframe aggregation and order-flow footprint analytics.

**Useful ideas:** keep data acquisition outside the chart engine; make history and live updates share one canonical candle model; treat market sessions and missing intervals explicitly; isolate indicators/transforms from rendering; make replay use the same event/data path as live mode.

**Caution:** this is a chart library, not proof of feed quality. The README's test-count and release claims were not independently run here.

### 3. OpenCharts — adapter contract and conformance testing

Inspected `src/adapter/types.ts`, `demo.ts`, `provider.tsx` and `conformance.ts`.

The adapter contract separates:
- instrument catalogue;
- historical candles with explicit `fromMs`/`toMs` pagination;
- optional current quote;
- realtime tick/candle subscription with unsubscribe;
- connection-state callbacks;
- optional trading gateway and separate storage driver.

Its conformance suite checks oldest-first candle order, finite OHLC, seconds-vs-milliseconds timestamp units, requested limits, historical pagination boundaries, subscription cleanup and tick shape. Trading checks that submit/close orders are explicitly opt-in and intended only for paper/sandbox.

**Important demo caveat:** the README and demo adapter distinguish genuine historical Binance OHLC from simulated forward replay; bid/ask and depth ladder are derived/synthetic. Therefore a convincing moving chart is not evidence of a real live feed or real order-book depth.

**Useful ideas:** adopt a similarly explicit read-only market-data contract and adapter conformance tests. Keep trading methods absent from the production market-data interface until separately authorized.

### 4. Order Flow Tracker — normalized multi-venue trades, books and statistics

Inspected `lib/adapters/base.ts`, Binance adapter, `lib/aggregation/marketAggregation.ts`, `lib/engine/orderFlowEngine.ts`, `hooks/useMarketData.ts` and `components/MarketStatsBar.tsx`.

Architecture in the inspected code:
1. Exchange-specific adapters parse vendor messages into common trade, order-book, liquidation and derivatives structures.
2. A session manager subscribes according to symbol, venue, market type, timeframe, tick size and selected venues.
3. The order-flow engine buckets individual trades into timeframe candles and price levels. It maintains bid/ask executed volume, total volume, trade count, delta, per-level imbalance and high-volume z-score.
4. Aggregation combines same-price book levels across selected venues and calculates best bid/ask, mid, spread and band depth imbalance.
5. The stats strip derives session change/range, VWAP distance, buy/sell share, trade rate, realized volatility, volume z-score and open-interest changes from the same normalized session state.
6. README documents one-second depth sampling, a bounded two-hour heatmap history, recording/replay, and venue-specific depth source differences.

**Important limitations to preserve:** a trade-side label is only as good as the exchange's aggressor-side field and adapter mapping. A venue's partial depth stream is not a full book. The inspected Binance adapter combines a top-20 stream with a separately polled 1,000-level REST snapshot for deeper visualization; do not mistake this for the strict sequence-synchronized local-book algorithm we require. Derivatives statistics also have different polling cadences and provenance from trade ticks. Cross-venue sums must not silently imply identical contract units or equivalent liquidity.

**Useful ideas:** canonical normalized events, independent per-source status, explicit actual-vs-estimated labels, price-level footprint, bounded depth history, and recording/replay that preserves the same snapshots.

### 5. TradeX — pluggable sources, REST polling fallback and operational feed telemetry

Inspected `hub/feeds/base.py`, `hub/feeds/__init__.py`, `hub/server.py`, `hub/feedlog.py`, `hub/orderflow_trades.py` and `hub/orderflow_api.py`.

The plugin contract defines symbols, history (oldest-first), self-test and an optional realtime stream. If a provider has no stream implementation, the shared helper fetches history and polls the newest bars every two seconds, with retry/backoff and explicit status/error messages. The server sends an initial history message followed by bar updates.

The feed logger wraps outgoing chart WebSocket messages and maintains per-provider counts for live updates, history bars, HTTP bars, reconnects and errors. It reports ticks/s, median and p95 lag, active streams and last-data age every minute; a stream with no data for 120 seconds is flagged as silent. This is a practical observability pattern: connection-open alone is not treated as proof that useful data is arriving.

The inspected order-flow implementation distinguishes:
- **real delta:** Binance USD-M futures taker-buy volume from lower-timeframe klines / trade data for supported instruments;
- **estimated delta:** candle-direction classification when true aggressor-side trades are unavailable.

It labels the source and units in its API description. The separate historical trade store documents daily exchange archive downloads, REST gap-filling, cached NumPy/NPZ chunks, exact covered time ranges, bounded request-weight budgeting and retry handling for 429/418 responses.

**Cautions:** polling the newest candle is not equivalent to a tick stream or a sequence-checked order book. Candle-direction delta is an estimate, not actual buyer/seller aggressor volume. Its order-flow history implementation and storage design are useful references, but its license is AGPL-3.0; do not copy code into our project without a separate license decision.

### 6. OpenBB Platform — data-provider integration layer, not a turnkey terminal

Inspected the repository README and provider abstraction. OpenBB separates a runtime/core from installable provider extensions and routers. Providers register fetchers; results can be consumed through Python, FastAPI REST API and MCP. This is a useful pattern for adding multiple external data sources behind consistent interfaces. The Workspace UI is described separately and is not the same thing as the fully open data platform.

**Use in our project:** borrow the provider-extension boundary and standardized result model where it reduces coupling. It is not a replacement for our low-latency Binance WebSocket collectors or our persistence/quality gates.

## Architecture recommendations for THORCHAIN BTC ACCUMULATOR

1. **Keep one source of truth:** exchange adapters -> normalized immutable events -> validation/sequence checks -> persistence -> derived analytics -> API/WebSocket -> chart renderer. UI must never invent missing market data.
2. **Separate data classes:** trades, quotes, order-book deltas/snapshots, candles, funding/open interest/liquidations each need their own timestamps, freshness, sequence/coverage rules and health state.
3. **History/live seam:** load historical candles oldest-first with bounded pagination; subscribe to live events; merge by canonical event/bar key; reject duplicates and out-of-order data; explicitly mark missing intervals. Reconnect must backfill the gap before declaring continuity restored.
4. **Statistics provenance:** each statistic carries source, calculation version, input window, units, observed/estimated flag, sample count, last event time and coverage. Never present candle-direction estimates as true trade delta.
5. **Order-flow analytics only when inputs qualify:** footprint and CVD require correctly classified trades; order-book heatmaps require a valid synchronized local book; open interest/funding are separate slower sources. A chart must display unavailable/warming/stale states instead of plausible-looking zeroes.
6. **Feed observability:** per stream track connect/open, subscription acknowledgement, first message, received/applied/rejected/duplicate counts, last exchange event time, last local receive time, persistence time, reconnects, lag median/p95, sequence gaps and current coverage. Alert on silence independently of socket state.
7. **Replay and testing:** persist enough raw/normalized event evidence to replay analytics deterministically. Add adapter conformance tests for timestamps, ordering, pagination, duplicates, reconnect/backfill, unsubscribe, stale streams, malformed messages and actual-vs-estimated labels.
8. **Chart renderer later:** evaluate Lightweight Charts or OpenAlgo Charts after the feed/data contracts stabilize. Do not spend infrastructure budget on a rich terminal UI before the market-data gate passes.

## Decision

Adopt the **engineering patterns**, not entire terminals:
- Lightweight Charts/OpenAlgo Charts as possible presentation layer;
- OpenCharts-style market-data adapter contract and conformance tests;
- Order Flow Tracker's normalized multi-source analytics concepts, with stricter book sequencing and provenance;
- TradeX-style independent feed health telemetry, bounded REST backfill and explicit estimated-data labelling;
- OpenBB-style provider extension boundary where useful.

No external repository was copied into the project. No dependency, service, Railway configuration, API runtime, collector, strategy, paper execution or trading path was changed or launched by this audit. No live or paper orders were placed.


## Deep source-code review addendum — 2026-12-19

A deeper static source review is recorded in docs/DEEP_SOURCE_CODE_REVIEW_2026-12-19.md. It covers concrete OpenAlgo Charts feed lifecycle and candle builder code, OpenCharts adapter/demo implementation, and OrderCraft Go L1/L2/DeltaAggregator/DataBridge source. It explicitly distinguishes inferred trade side, approximate OHLC volume profiles, synthetic demo replay and real exchange evidence. The review also records that full local git clone was blocked by the container's inability to resolve GitHub DNS; selected source files were fetched through the connected GitHub integration instead. No external code was copied or run.
