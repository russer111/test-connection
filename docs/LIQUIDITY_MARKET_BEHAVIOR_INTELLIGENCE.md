# Liquidity & Market Behavior Intelligence

**Status:** mandatory research and implementation specification.  
**Operating mode:** historical research, read-only market-data analysis and paper trading only.  
**Live execution:** not implemented or authorized.

## 1. Objective

Analyze market microstructure and participant behavior in addition to fundamental and conventional technical factors. The objective is to identify changing liquidity conditions, crowded positioning, execution risk and statistically repeatable market events, and to protect simulated portfolios from adverse conditions.

The platform must not presume that every sharp move, wick, order cancellation or liquidation event is deliberate manipulation. It must distinguish:
- directly observed market events;
- derived measurements;
- probabilistic interpretations;
- unknown or unavailable information.

No model may assert a market maker's identity, intent or coordination without independently verifiable evidence. Use neutral labels such as "suspected spoofing pattern" or "liquidity sweep candidate", with confidence and supporting observations.

## 2. Data domains

Collect and timestamp the following where the venue/provider makes them available:

1. **Order book:** L2 snapshots and incremental updates; L3/order-level events only where legitimately available; bid/ask depth at multiple basis-point bands; spread; imbalance; replenishment; cancellation and modification rates; wall lifetime and distance from mid-price.
2. **Executed flow:** trades, aggressor-side estimates, trade size distribution, cumulative volume delta (CVD), signed volume and execution impact.
3. **Derivatives positioning:** open interest and its changes, funding rates, futures/perpetual basis, mark price, index price, available long/short ratios, and venue-specific liquidation events/aggregates.
4. **Cross-market context:** spot versus perpetual/futures divergence, cross-exchange prices and depth, venue-specific spread, latency, outages and liquidity fragmentation.
5. **Volatility and reference levels:** realized volatility, range expansion, prior highs/lows, session levels and volume profile where source data supports it.
6. **On-chain context (where relevant):** exchange flows, large transfers and protocol events. A large transfer is not automatically a trade or directional signal.

Every observation must retain venue, instrument, source/provider, event time, receive time, sequence/version where supplied, sampling method, units and quality flags. Preserve raw events or reproducible normalized records sufficient for replay. Do not merge venue-specific order books into a fictional consolidated book without accounting for latency, fees, contract specifications and transfer constraints.

## 3. Required analytical components

### 3.1 Liquidity Map

Estimate areas of visible resting liquidity and historically significant traded volume. Show bid/ask depth by distance from mid-price, persistence, replenishment and changes over time. Clearly label visible liquidity separately from inferred stop-loss or liquidation concentrations.

Stop locations are generally not observable in full. Liquidation maps and stop clusters are estimates, not exact inventories of market participants' positions. Record model assumptions and uncertainty.

### 3.2 Order Flow and Absorption

Measure aggressive buying/selling, CVD, trade-size distributions and price impact. Flag possible absorption when substantial aggressive flow produces unusually little price progress and opposing liquidity replenishes. Require persistence and corroborating evidence; do not treat one candle or one large trade as sufficient.

### 3.3 Spoofing / Layering Anomaly Monitor

Detect suspicious patterns using order-level data where available: unusually large displayed orders, distance from touch, short lifetime, repeated placement/cancellation, layering across price levels, low execution relative to displayed size, and price response around cancellation.

L2 snapshots can only support weaker inferences because they may not reveal order identity or exact queue events. Label outputs as anomalies, not proven manipulation. Account for legitimate cancellations, quote updates, volatility and feed gaps to control false positives.

### 3.4 Open Interest, Funding and Liquidation Monitor

Track changes in open interest together with price, funding, basis and available liquidation data. Distinguish:
- price rise with rising OI;
- price rise with falling OI;
- price decline with rising OI;
- price decline with falling OI.

These combinations are context, not deterministic long/short labels. Liquidation feeds may be partial, venue-specific or sampled; absence of reported liquidations does not prove none occurred. Never infer exact hidden liquidation levels from aggregate OI alone.

### 3.5 Cross-Exchange and Spot/Derivatives Divergence

Compare normalized prices, basis, funding and executable depth across venues. Flag dislocations only after checking instrument identity, contract multiplier, quote currency, timestamps, fees, withdrawal/transfer constraints and stale feeds. A displayed spread is not an executable arbitrage opportunity.

### 3.6 Market Regime and Dislocation Detector

Classify regimes such as trend, range, volatility expansion, liquidity drought, crowded positioning and liquidation-driven dislocation. Use explicit feature definitions and calibrated thresholds. Permit an UNKNOWN regime when inputs conflict or coverage is inadequate.

## 4. Scenario hypotheses

The system may detect and evaluate these hypotheses:

- **Liquidity sweep / failed breakout:** price trades beyond a reference high/low, then returns inside; validate with executed flow, depth changes and follow-through.
- **Liquidation cascade:** abrupt price/volatility change accompanied by OI and liquidation-feed changes and deteriorating depth; account for feed completeness.
- **Suspicious displayed-liquidity behavior:** large orders repeatedly appear and cancel without meaningful execution; distinguish from ordinary quote management.
- **Absorption:** aggressive flow is met by replenishing opposing liquidity and reduced price progress.
- **Liquidity withdrawal:** depth falls materially near the touch, increasing expected impact and gap risk.
- **Crowded positioning:** extreme funding/positioning metrics combined with vulnerable liquidity; not a standalone reversal signal.

For every hypothesis persist event time, observation window, raw/derived evidence references, feature values, threshold/model version, confidence, alternative explanations and invalidation conditions.

## 5. Strategy integration and protective behavior

The intelligence module is an input to, not a replacement for, the central Risk Gateway.

- **Momentum:** require evidence of executable liquidity and follow-through; reduce confidence or block entries during suspected failed breakouts or severe liquidity withdrawal.
- **Breakout:** do not accept a price crossing or displayed wall alone; require point-in-time trade-flow/depth confirmation and realistic execution assumptions.
- **Mean reversion:** distinguish normal range extension from a possible cascade or structural liquidity gap; block catching falling knives when risk gates are breached.
- **Accumulation / DCA:** consider spread, depth, volatility and execution impact when scheduling virtual purchases, while respecting fixed exposure and drawdown limits.
- **Market making:** evaluate adverse selection, queue position, inventory risk, cancellation behavior, latency and toxic flow before any paper experiment.
- **Arbitrage:** require executable depth on both legs, fees, slippage, gas, latency, settlement and failure risk; indicative price differences are not proof of profit.

If critical market data is stale, incomplete or contradictory, mark the relevant feature UNKNOWN. When a configured risk threshold is breached, block new simulated entries or pause the affected strategy. A strategy may choose not to trade. No automatic live order, liquidation or wallet action is permitted.

## 6. Scoring and evidence quality

Every signal must carry:
- source and venue coverage;
- event time and receive time;
- freshness and sequence/gap status;
- observed versus inferred classification;
- confidence/calibration version;
- reason codes and supporting feature values.

Do not combine incomparable venues or instruments without normalization. Do not treat unknown values as zero or neutral. Do not let a high strategy return compensate for a failed liquidity, data-quality or risk hard gate.

## 7. Historical research and validation

- Obtain data through documented, authorized public/provider interfaces and respect venue terms and rate limits.
- Pin data snapshots, schema versions, venue/instrument metadata and feature code.
- Use point-in-time event reconstruction; prevent look-ahead from later order-book snapshots, revised candles or future liquidation reports.
- Model sampling limitations, dropped messages, sequence gaps, timestamp skew and exchange outages.
- Backtest with spread, fees, market impact, slippage, latency, partial fills and queue-position uncertainty. If a cost cannot be estimated, label it unknown and block profitability claims.
- Use chronological train/validation/untouched test splits and walk-forward evaluation.
- Evaluate separately across venues, assets, liquidity tiers and market regimes.
- Report precision/recall or false-positive rates for anomaly detectors, calibration, coverage and performance under missing feeds.
- Compare each feature/model against a baseline without that feature to establish incremental value.
- Preserve failed hypotheses and negative results; do not tune thresholds solely to maximize historical returns.

## 8. Portal and operational monitoring

The portal should provide:
- order-book depth and imbalance history;
- trade flow/CVD and absorption candidates;
- OI, funding, basis, mark/index divergence and available liquidation events;
- cross-venue dislocations with freshness and executable-depth caveats;
- suspected liquidity sweeps, spoofing-like anomalies and withdrawal events;
- confidence, evidence, data gaps and alternative explanations;
- strategy decisions affected by each signal and corresponding Risk Gateway reason codes.

Alerts must distinguish observation from inference and include source timestamp, venue and confidence. The system must never display inferred stop/liquidation levels as exact known positions.

## 9. Phased implementation

1. **Foundation:** source inventory, licensing/terms review, normalized event schemas, timestamp and data-quality monitoring.
2. **Core feeds:** spot/perpetual trades, L2 order books, OI, funding, basis, mark/index and available liquidation streams for BTC/ETH on selected venues.
3. **Replay and features:** immutable historical storage, order-flow metrics, liquidity maps and event reconstruction.
4. **Detectors:** liquidity withdrawal, absorption, failed-breakout and liquidation-cascade hypotheses; spoofing-like anomaly detection only where data granularity supports it.
5. **Strategy integration:** feed signals into the central Risk Gateway and strategy evaluation as hard gates or contextual features.
6. **Validation:** historical out-of-sample tests, false-positive analysis, stress tests and long-duration paper observation.
7. **Expansion:** broaden to liquid top-100 assets only when source coverage and data quality are adequate.

No paid data subscription or paid infrastructure is to be enabled without explicit user approval. All third-party feeds, SDKs and code are subject to the project's mandatory third-party security and license intake process.

## 10. Acceptance criteria

The module is not accepted merely because a chart or alert renders. Acceptance requires:
- documented source and data rights;
- reproducible event replay and quality flags;
- tests for stale, missing, duplicated, reordered and contradictory events;
- explicit observed/inferred separation;
- measured false-positive rates and confidence calibration;
- no future leakage in backtests;
- evidence that features add value beyond simpler baselines;
- tested Risk Gateway behavior on dislocation and missing-data cases;
- paper-only operation and auditable decisions.

The module is research and risk-control infrastructure, not proof that market manipulation occurred and not a promise of predictive accuracy.


## 11. Initial BTC/ETH Spot depth rollout

The default Binance Spot depth collector subscribes independently to `BTCUSDT`, `ETHUSDT` and the existing `RUNEUSDT` market. The configured symbol list is normalized to uppercase, preserves first-seen order, removes duplicates and rejects malformed symbols before collector startup. Operators may override it through `ORDERBOOK_SYMBOLS`.

Each instrument has its own sequence-bridged local book and service heartbeat. A sequence gap or stream failure discards that local book and triggers a fresh snapshot bridge; samples are persisted only after synchronization. The 15-second persisted samples are sampled summaries, not a complete tick-by-tick event archive. They must not be presented as L3 data or used to claim exact order-level intent. Historical replay and raw trade/depth event storage remain later acceptance gates.

## 12. Initial historical flow/liquidity analytics

The read-only `/v1/market/flow-analytics/{symbol}` endpoint aggregates normalized Binance Spot aggTrade records into UTC one-minute buckets. Each bucket reports aggressor buy/sell quote volume, bucket and cumulative quote CVD, trade count, average trade notional, first/last observed trade price, and descriptive first-to-last price change in basis points.

A sampled order-book observation is attached only when its timestamp is not later than the bucket end. The selected sample must be sequence-synchronised and no older than 20 seconds at that bucket boundary to be marked fresh. Missing samples remain unknown; old or unsynchronised samples are stale. This is a point-in-time alignment rule intended to prevent historical look-ahead.

Trade-ID gaps, truncated query windows and future-dated trades are surfaced as incomplete coverage. A contiguous ID range is only contiguous within the stored sample and does not prove complete exchange coverage. The price-change field is descriptive and is not attributed causally to trade flow. Sampled L2 data is not L3 order history; this release does not claim spoofing detection, absorption, or market-maker intent. The endpoint is read-only and never authorizes execution.
