# Technical Market Intelligence (TMI) — technical analysis and live chart intelligence

**Status:** approved as a future analytics module; design and roadmap only. It does not interrupt the current BTC Paper Observer atomicity gate, start new collectors, add paid data services, or enable any live execution.

## 1. Purpose and operating principle

TMI turns price/volume history and validated live market observations into reproducible technical features, chart overlays, market-regime descriptions and testable Paper Trading hypotheses.

It is not a chart-pattern fortune teller. A moving average, RSI divergence, Fibonacci level or candlestick pattern is a candidate feature, not a trade instruction. Every claimed edge must be tested out of sample after realistic costs and compared with simple baselines.

The system must answer four separate questions:

1. **What does the chart show?** Render candles, volume, levels, indicators and source/quality annotations.
2. **What can be measured?** Calculate versioned features from immutable, timestamped market data.
3. **What has historically happened in comparable conditions?** Report sample counts, distributions, adverse excursions, regimes and uncertainty.
4. **Does it improve the relevant strategy's objective?** Evaluate net expectancy, return, drawdown and risk in that strategy's declared accounting/quote currency after realistic venue-specific costs.

TMI is a shared evidence service for all eligible strategy modules, including—but not limited to—the THORChain BTC accumulator. It does not place orders, sign transactions, hold exchange secrets or override the deterministic risk engine. The platform-wide goal is risk-controlled growth of initial capital; BTC accumulation is the specific objective of the THORChain module only.

## 2. Research evidence and what it does (not) establish

Published results are mixed, which is exactly why the project must test strategies rather than adopt indicator folklore:

- A 2020 Bitcoin study found that some trend-following rules, particularly trading-range breakouts, had forecasting power in its historical sample; performance was strongest in trending subperiods. This is evidence for testing trend and breakout families, not proof that a particular live rule will work now.
- A 2021 cryptocurrency "reality check" found that statistically significant positive excess returns became rare after accounting for data snooping and market frictions. This is a warning against selecting the best-looking result from hundreds of indicators and parameter combinations.
- A 2022 study of 69 moving-average and breakout rules found that bubble regimes and transaction costs affected assets differently. The result argues for regime-specific analysis and asset-specific cost models.
- A 2023 study covering nearly 3,000 cryptocurrencies found price-based trend signals more useful at shorter horizons and volume-based signals more informative at longer horizons; the information in volume was not redundant with price.
- A 2024 Bitcoin study tested 75,360 simple technical rules and reported that selected portfolios could outperform buy-and-hold out of sample after a multiple-hypothesis selection process. This supports systematic research, not indiscriminate deployment.
- A 2021 empirical study of Fibonacci retracements in three equity markets found that Fibonacci support/resistance zones did not outperform randomly selected non-Fibonacci zones and underperformed buy-and-hold in its tested setup. Fibonacci should therefore be a visible, measurable candidate feature, not a privileged source of truth.

The literature is not unanimous and results depend on asset, venue, period, frequency, costs, selection method and market regime. Historical profitability is not a guarantee of future performance.

## 3. Technical feature catalogue

All parameters are versioned and configurable for research. The initial implementation should use a deliberately small, interpretable baseline; additional indicators enter only through controlled experiments.

### 3.1 Trend and moving averages

- SMA and EMA: baseline periods 20, 50, 100 and 200; configurable alternatives only in research runs.
- WMA, VWMA and adaptive averages (KAMA / similar) as later comparisons.
- Price-to-average distance, average slope, average ordering and crossover events.
- Donchian channels and rolling high/low breakouts.
- ADX with +DI/-DI to distinguish directional strength from mere price direction.
- Ichimoku and Supertrend as optional families after their formulas, displacement and look-ahead semantics are unit-tested.

Do not count EMA20/EMA21/SMA20 as three independent confirmations. Correlated variants belong to one trend feature family.

### 3.2 Momentum and oscillator features

- RSI (initial baseline 14), MACD (12/26/9), ROC/momentum.
- Stochastic and Stochastic RSI, CCI and Williams %R as optional alternatives.
- Divergence candidates between price swings and oscillator swings.

An overbought reading is not an automatic sell, and an oversold reading is not an automatic buy. In strong trends oscillators can remain extreme for long periods. Divergence detection must use confirmed pivots and record when the pivot became knowable.

### 3.3 Volatility and range

- ATR (baseline 14), normalized ATR and realized volatility over multiple windows.
- Bollinger Bands (baseline 20, 2 standard deviations), Keltner Channels and band-width / squeeze features.
- Range expansion, volatility clustering, gap size and volatility regime labels.
- Volatility-adjusted distances to moving averages and support/resistance zones.

A volatility expansion may signal either a breakout or a dangerous liquidation cascade; direction must be established separately.

### 3.4 Volume and participation

- Raw base/quote volume, relative volume and volume z-score.
- OBV, MFI, Chaikin Money Flow and accumulation/distribution.
- VWAP and anchored VWAP when trade-level volume and a defensible anchor are available.
- Volume profile / point of control / value area only where trade or sufficiently granular volume-at-price data exists.

If only candle OHLCV is available, any inferred intrabar volume distribution must be labelled estimated; never display it as a true footprint or order-flow record. VWAP computed from candles is not silently interchangeable with trade-level VWAP.

### 3.5 Market structure and levels

- Confirmed swing highs/lows, higher highs/lows and lower highs/lows.
- Support/resistance as zones with touch count, rejection/penetration history, age and volume context—not single magical prices.
- Previous day/week/month high-low-close, opening range, pivots, Donchian range and breakout/retest state.
- Trendlines and channels generated from confirmed pivots, with the pivot confirmation time retained.
- Candlestick patterns and multi-candle structures as objectively specified candidates.
- Chart patterns such as double tops/bottoms, head-and-shoulders, triangles, flags and wedges only when their geometry, tolerance, confirmation and invalidation are machine-defined.

ZigZag and pivot-based drawings can repaint while a swing is forming. A historical chart must show when a pivot became confirmed; it must not pretend the final pivot was known earlier.

### 3.6 Fibonacci tools

Support manual chart drawing for a human analyst, and a separate deterministic automatic mode for research:

- Retracement candidates: 23.6%, 38.2%, 50%, 61.8%, 78.6%.
- Extension candidates: 127.2%, 161.8%, and other explicitly versioned ratios.
- Define swing anchors using a documented pivot algorithm and minimum swing size / volatility filter.
- A level is a zone whose width is related to ATR or another predeclared volatility measure; preserve the exact width rule.
- Store anchor IDs, anchor confirmation timestamps, calculation version, zone width, touch/bounce definition and invalidation.
- Compare Fibonacci zones against random or non-Fibonacci zones of the same width, the same pivot selection and the same market regime.

Fibonacci must not receive extra model weight simply because a price touched 0.618. The system should measure whether it adds information beyond ordinary support/resistance and volatility-adjusted random levels.

### 3.7 Candlestick and chart-pattern library

Each pattern definition must specify:
- required bars and timeframe;
- numerical geometry / thresholds;
- whether the current bar must be closed;
- confirmation and invalidation conditions;
- the first timestamp when the pattern was knowable;
- sample count, forward return, maximum favourable/adverse excursion and regime breakdown.

Pattern names from a library (including TA-Lib candle recognizers) are labels for test candidates, not a confidence score. Similar candle shapes can have different meanings in different regimes and locations.

## 4. Multi-timeframe model

Initial research views:

- Weekly / daily: broad trend, long-term levels and market regime.
- 4h / 1h: intermediate structure, momentum and volatility.
- 15m / 5m: timing and local liquidity only when source quality, cost and sampling justify it.

The timeframe set is configurable per strategy. Higher-timeframe values must be aligned using only information available at the simulated decision timestamp. A still-forming higher-timeframe candle cannot be treated as final.

The output should not be a simplistic "all timeframes green" rule. It should report agreement, disagreement and missing coverage by family and timeframe. A daily uptrend with a 15m pullback is different from a weekly downtrend with a short-lived 5m bounce.

For BTC accumulation, evaluate the relevant quote pairs and the asset/BTC relative-strength ratio as well as USD charts. A token rising in USD while losing value against BTC may be a poor BTC-accumulation candidate.

## 5. Live and historical data architecture

Canonical flow:

`provider adapters -> raw immutable observations -> normalization -> quality gates -> canonical candles/trades/books -> feature calculation -> TMI snapshots/events -> research/signal candidates -> central risk gate -> Paper Trading`

### Data classes

Keep distinct contracts for:
- OHLCV candles (open/high/low/close/volume, quote volume where available, trade count, interval, open/close time, final/partial status);
- individual trades and aggressor-side classification;
- best bid/ask and order-book snapshots/deltas with sequence/coverage state;
- funding/open interest/liquidations where a reliable derivatives source exists;
- THORChain pool depth, swap history, fees and quote results;
- source metadata, timestamps, retrieval times, revisions and data-quality state.

A chart provider is not a market-data source by itself. TradingView Lightweight Charts renders data supplied by our backend; it does not fetch or validate market data and does not ship built-in indicators. Our backend remains the source of truth.

### Candidate data sources

- Direct exchange public REST/WebSocket feeds for venue-specific OHLCV, trades and books. Binance documents public market-data-only endpoints and kline streams; this is one venue observation, not a universal market price.
- CCXT as an adapter/unification option for supported exchanges. Its documentation distinguishes fast first-order trades/books from slower derived OHLCV/ticker data and warns that candle-based strategies have important limitations.
- THORChain Midgard/THORNode for pool, swap, network and quote context. These data are not interchangeable with centralized-exchange candles; preserve the source and instrument definition.
- Independent price providers and DEX/on-chain sources as corroboration, subject to licence, coverage, latency, API limits and target-host network preflight.

Do not average unlike markets blindly. Normalize base/quote, contract type, venue, quote currency, timestamp, volume units and market status. Exclude stale, halted, illiquid or structurally incomparable venues from a composite. Keep per-venue series available for divergence diagnostics.

### Candle correctness and live updates

- Historical bars are loaded oldest-first with explicit pagination and coverage metadata.
- Live updates to the current candle are provisional; only closed candles may trigger close-based strategy rules.
- Deduplicate by venue + instrument + interval + candle-open timestamp; reject conflicting replays.
- On reconnect, backfill the exact gap before marking continuity healthy.
- Do not silently fill missing candles with fabricated zero-volume bars.
- Store exchange event time, local receive time and persistence time; monitor lag, duplicates, out-of-order events, gaps and stale streams.
- If trades are used to construct candles, persist trade IDs / sequence coverage and reconcile the built bar with the venue's published candle where possible.

## 6. Indicator calculation and chart presentation

### Calculation engine

Evaluate TA-Lib as a candidate calculation library: it documents 200+ functions across trend/overlap, momentum, volume, volatility and candlestick pattern groups. Before adoption:
- inspect its current release, dependency/native build implications and licence;
- compare selected formulas against independent reference fixtures;
- pin versions and indicator parameters;
- test warm-up periods, NaN handling, precision, missing bars and incremental-vs-batch equivalence;
- keep custom Fibonacci, pivot and project-specific features separately versioned.

Do not install a large indicator dependency merely to expose every available function. Start with a narrow tested baseline, then add features when there is a research question.

### Chart renderer

Preferred initial candidate: TradingView Lightweight Charts for responsive, mobile-friendly candle and line rendering with our own backend data. It is Apache-2.0, but requires the specified TradingView attribution notice and link. It is a renderer only: our application must implement indicators, data feeds, drawings and interface logic.

TradingView Advanced Charts has a much richer prebuilt set of indicators and drawing tools, but is proprietary and subject to TradingView's access/licensing conditions; it is not the default assumption for a private prototype or an unapproved commercial deployment. Reassess licensing and eligibility before any adoption.

### Portal views

- Asset chart: symbol / venue / pair selector, candle timeframe, volume pane, crosshair, zoom, date range and data-source status.
- Overlay controls: SMA/EMA, Bollinger, VWAP, Ichimoku, Supertrend, Fibonacci zones, pivots and support/resistance.
- Separate panes: RSI, MACD, ADX, volume/OBV/MFI, ATR/realized volatility.
- Multi-chart layout: BTC benchmark, asset/USD, asset/BTC and relevant THORChain pool/quote context.
- Signal markers show exact creation time, rule version, inputs, source quality, status (candidate / blocked / paper-tested), expiry and invalidation.
- Annotations distinguish algorithmic levels from user-drawn levels and from imported external chart ideas.
- Every series displays venue/provider, pair, units, timeframe, last event time, last received time and stale/partial/estimated warnings.

The web portal is the full chart workstation. The Android app remains a thin client: it displays selected chart views and alerts through the server API, but contains no strategy engine, private data source credentials or direct database connection.

## 7. Signal synthesis: independent evidence families

Avoid counting ten correlated indicators as ten votes. Aggregate into a few conceptually distinct families:

1. Trend / market structure.
2. Momentum.
3. Volatility / range state.
4. Volume / participation.
5. Order flow / liquidity (only when real trades and synchronized books qualify).
6. Relative strength versus BTC and broader market.
7. THORChain execution economics: current quote, pool depth, fees, slip and estimated output.
8. Fundamental / news / on-chain context as separate evidence, not technical indicators.

For each family record direction, magnitude, freshness, data confidence, timeframe and disagreement. A candidate signal should explain which independent families agree and which contradict it. Missing data is UNKNOWN, not neutral and not bullish.

Use regime-conditioned rules: a trend-following breakout should not be evaluated as if it were a mean-reversion setup. Regime classification itself must be point-in-time and independently tested. A composite score may rank research candidates but cannot bypass hard risk gates.

## 8. Validation protocol and anti-overfitting controls

Every feature and strategy experiment must be reproducible and include:

- Point-in-time inputs and data lineage; no future revisions or later-known pivots.
- Chronological development, validation and untouched final holdout periods.
- Rolling walk-forward evaluation; purge/embargo overlapping labels where applicable.
- Multiple-testing / data-snooping controls when searching many indicators, parameters, patterns or assets (for example White's Reality Check, Superior Predictive Ability or false-discovery-rate methods where appropriate).
- A full experiment ledger: all candidates tried, parameter ranges, failed variants, selection decisions and code/data versions.
- Realistic fees, spreads, slippage, price impact, latency, partial fills and venue/pool constraints. For THORChain include swap fees, pool depth, streaming-swap behaviour and quote expiry; do not assume CEX candle prices are executable THORChain prices.
- Benchmarks: use strategy-appropriate baselines under the same time and cost assumptions. For the THORChain BTC accumulator, compare with hold-BTC and periodic BTC accumulation / DCA. For stablecoin-quoted strategies, compare with holding the same quote asset and a simple non-technical baseline. Portfolio-level comparisons may additionally show common reference-currency views.
- Performance in the strategy's native accounting/quote currency: net return, realized/unrealized P&L, drawdown, worst adverse excursion, time underwater, turnover and cost attribution. For the THORChain BTC accumulator this means BTC/satoshis; for a SOL/USDT strategy it means USDT; for a SOL/USDC strategy it means USDC.
- Separately report consolidated portfolio risk in selected reference currencies (such as USD or BTC) using timestamped conversion rates. These are reporting views, not mandatory trade targets or conversions.
- Robustness by asset, pair, quote currency, venue, bull/bear/range/high-volatility regime, timeframe and cost stress.
- Confidence intervals / sample counts; distinguish backtest, paper forward-test and live verified performance.

Report win rate only alongside expectancy, average win/loss, profit factor, drawdown and number of independent trades. A high win rate can conceal rare catastrophic losses. Do not select a system solely by its best Sharpe or highest historical return.

A candidate becomes eligible for Paper Trading only after passing predeclared out-of-sample and cost gates. Paper performance is then compared with backtest expectations for drift, missed fills, latency and quote quality. Any strategy change resets the relevant validation gate.

## 9. Integration with strategy modules

TMI is not a generic "buy whichever coin looks bullish" bot. It is a shared analytical service that helps evaluate opportunities in the context of each strategy's instrument, venue, pair and accounting currency.

- Identify whether BTC, RUNE, SOL, ETH or another tracked asset is in trend, range, volatility expansion or unstable conditions.
- Compare relative strength across selected assets and quote currencies; asset/BTC relative strength is useful where relevant, but is not mandatory for every strategy.
- Detect whether a potential entry, exit or capital rotation has confirmation from independent technical families and actual volume.
- Check whether a signal is near a level with an unfavourable reward/risk profile or thin liquidity.
- For THORChain BTC proposals, estimate whether the current THORChain quote and pool depth leave a positive expected BTC outcome after fees and slippage.
- For USDC/USDT or other quoted pairs, estimate net outcome in the pair's native quote asset after venue-specific fees, spread, depth, gas and slippage.
- Detect when technical conditions deteriorate and suppress new paper proposals; this is not an automatic real-money exit.
- Compare technical signals with Whale Intelligence and future Copy Trading evidence as separate features. Whale positioning is not merged into technical indicators and cannot validate a chart signal by itself.

Every candidate retains its native quote/settlement currency and passes the shared deterministic capital-protection rules. A separate portfolio layer may show USD/BTC-equivalent risk views without forcing a trade conversion. Temporary BTC-to-stablecoin or stablecoin-to-BTC rotation may be evaluated when the complete round-trip economics and risk justify it. If costs or evidence are uncertain, no trade or conversion is a valid result.

## 10. Delivery phases and gates

This plan is deliberately staged so it does not divert work from the current core milestone.

### TMI-0 — specification and data contracts (design recorded)

- Define indicator groups, timestamps, point-in-time pivot semantics, source provenance and signal evidence.
- Keep this document and the research ledger as the specification.

### TMI-1 — after core persistence and market-data reliability gates

- Audit available candle/trade/order-book schemas and existing collectors.
- Define normalized OHLCV and indicator snapshot contracts without adding a new live collector prematurely.
- Build offline indicator calculation fixtures and batch/incremental parity tests.
- Select a small baseline indicator set and document parameter versions.

### TMI-2 — historical replay and research

- Backfill quality-controlled data for BTC, RUNE and a small liquid tracked-asset set.
- Add regime labels, indicator features, pivot/Fibonacci candidate zones and objectively defined patterns.
- Run walk-forward and multiple-testing-aware research with strategy-native quote-currency cost and accounting models.
- Reject features that do not add incremental out-of-sample value.

### TMI-3 — chart workstation

- Add Lightweight Charts after data contracts are stable.
- Implement multi-timeframe views, overlay/pane controls, provenance and quality warnings.
- Connect only to server APIs; do not allow chart code to query providers or databases directly.

### TMI-4 — Paper Trading integration

- Emit explainable technical candidate events to the existing proposal/risk pipeline.
- Compare paper results against frozen backtest expectations.
- Keep all signals advisory and paper-only; require explicit user review for any later scope change.

### Acceptance gates

- Same input dataset + same code/config version reproduces identical feature values and signal events.
- No signal uses an unclosed candle or a pivot before its confirmation timestamp.
- Missing/stale/conflicting market data blocks or degrades the signal visibly.
- Chart and backend agree on candle boundaries, timezone, pair and values.
- Indicator output is checked against reference fixtures; batch and streaming calculations agree within explicitly justified numerical precision.
- Strategy results survive untouched out-of-sample testing, realistic costs, regime splits and multiple-testing controls.
- No technical feature can override the risk engine, position limits, data-integrity checks or paper-only boundary.

## 11. References

Research papers:
- Hudson & Urquhart, *Technical trading and cryptocurrencies* (2019/2021): https://link.springer.com/article/10.1007/s10479-019-03357-1
- *The profitability of technical trading rules in the Bitcoin market* (2020): https://www.sciencedirect.com/science/article/abs/pii/S1544612319303770
- Anghel, *A reality check on trading rule performance in the cryptocurrency market* (2021): https://ideas.repec.org/a/eee/finlet/v39y2021ics1544612320304414.html
- Svogun & Bazán-Palomino, *Technical analysis in cryptocurrency markets: Do transaction costs and bubbles matter?* (2022): https://www.sciencedirect.com/science/article/pii/S1042443122000816
- *Trend-based forecast of cryptocurrency returns* (2023): https://www.sciencedirect.com/science/article/pii/S0264999323001359
- Deprez & Frömmel, *Are simple technical trading rules profitable in bitcoin markets?* (2024): https://www.sciencedirect.com/science/article/abs/pii/S1059056024003010
- Tsinaslanidis, Guijarro & Voukelatos, *Automatic identification and evaluation of Fibonacci retracements* (2021): https://www.sciencedirect.com/science/article/pii/S0957417421012495

Engineering and data references:
- TA-Lib Python wrapper and indicator groups: https://github.com/TA-Lib/ta-lib-python
- TradingView Lightweight Charts documentation: https://tradingview.github.io/lightweight-charts/docs
- TradingView chart-library product/licensing comparison: https://www.tradingview.com/free-charting-libraries/
- CCXT manual (OHLCV, trades and order-book caveats): https://docs.ccxt.com/docs/manual
- Binance public market-data-only endpoints: https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only
- Binance WebSocket market streams: https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams
- THORChain Midgard public API documentation: https://midgard.thorchain.network/v2/doc

## 12. Explicit non-goals

- No claim that technical analysis reliably predicts prices.
- No indiscriminate adoption of every indicator or parameter combination.
- No scraping or copying proprietary TradingView indicators/scripts without rights.
- No synthetic order book, fake real-time candles or unlabelled estimated volume profile.
- No live execution, leverage, shorting, transaction signing, key storage or automated transfer.
- No new paid market-data subscription or collector activation without separate cost, licence, reliability and network review.
