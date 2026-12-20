# Independent Market Data & Market Integrity Architecture

**Review date:** 2026-12-20  
**Repository:** `russer111/test-connection`  
**Branch:** `foundation/modular-bot`  
**Scope:** research, read-only data, risk evidence and paper-mode design. No live execution.

## Executive decision

Do not replace one exchange dependency with one data vendor dependency. Build a **source-diverse evidence layer** that keeps raw venue observations, benchmark/reference prices, on-chain measurements, derivatives positioning and network conditions as distinct evidence families.

No vendor is assumed to be perfectly independent or infallible. An aggregator can repackage the same exchange feeds; several dashboards can share one upstream dataset; an on-chain label provider can revise wallet attribution. Source lineage, timestamp semantics, licensing and revision history are part of the data, not documentation trivia.

The current BTC quality gate remains Binance-specific: it requires `binance` and `binance_spot_diff_depth` for its accepted BTC book observation. CoinGecko and DeFiLlama adapters exist, but they currently serve catalogue/quote and stablecoin monitoring roles; they are not independent, tick-level BTC trade or L2 failover feeds. This audit therefore does **not** claim multi-venue BTC failover is already implemented.

## Source families and intended use

### 1. Independent price benchmarks and market-data research

| Source | Useful evidence | Appropriate role | Important limitation |
|---|---|---|---|
| **Coin Metrics** | Reference Rates, market trades, network data; published selection/trust framework | First research candidate for a benchmark comparison and independent market-quality audit | Community API is limited and licensed for non-commercial community use; commercial redistribution/use needs licence review. Reference Rates still derive from selected exchanges. |
| **CME CF Benchmarks** | Regulated reference rates and real-time indices | Independent price sanity check, fair-value/reference-price comparison, daily and intraday context | Aggregates constituent exchange trades; not a separate matching engine or executable order book. Some data access is licensed. |
| **Kaiko** | Exchange ranking, reference rates, normalized trades and order books | Institutional-quality source vetting, liquidity quality, exchange resilience and future paid-data evaluation | Commercial vendor; detailed data/API access and pricing require commercial review. Its benchmarks also aggregate exchange inputs. |
| **CoinDesk Data (formerly CryptoCompare/CCData)** | Normalized tick trades, L1/L2, derivatives, on-chain and historical data | Potential institutional data vendor for multi-venue research/backfill | Commercial access/licensing and upstream venue overlap must be checked. |
| **CoinGecko** (already integrated) | Broad asset catalogue and aggregated market quotes | Discovery, broad market context, asset identity cross-check | Aggregated price/volume is not raw venue-level trade or order-book evidence; not a substitute for independent L2. |

Coin Metrics' published methodology is especially relevant: it describes exchange vetting across transparency, resilience/security, data quality, compliance and API quality, and uses robust price aggregation methods. Its documentation also explicitly recognizes wash trading as a market-selection problem. CME CF describes a transparent calculation using multiple constituent exchanges and volume-weighted medians across time partitions. These are useful reference controls, not proof that the benchmark is immune to manipulation.

### 2. On-chain and entity-flow evidence

| Source | Useful evidence | Appropriate role | Important limitation |
|---|---|---|---|
| **Glassnode** | Exchange balance/flow, entity-adjusted metrics, point-in-time history | Medium/long-horizon exchange-flow context, holder behaviour and supply distribution | Exchange labels are probabilistic and can be revised; address reshuffles can look like deposits/withdrawals. Provider itself documents lower-bound bias and retrospective corrections. |
| **CryptoQuant** | Exchange/miner flows, entity flows, network metrics, market/derivatives metrics | Independent comparison for exchange inflow/outflow and miner behaviour | Label and methodology uncertainty; many granular endpoints are paid. Not a real-time price feed. |
| **Coin Metrics Network Data** | Network activity and asset fundamentals | Cross-check chain activity and long-horizon fundamentals | Some metrics require paid access; metrics do not reveal beneficial ownership with certainty. |
| **mempool.space** | Bitcoin mempool backlog, fee estimates, recent transactions, block and difficulty data | Direct Bitcoin network congestion/fee pressure and settlement context | Public API rate limits; one service endpoint is not itself a consensus oracle. Prefer a self-operated Bitcoin node/indexer for durable critical telemetry. |
| **Artemis / Dune** | Chain activity, stablecoin, protocol and application analytics / queryable on-chain datasets | Research, protocol adoption and cross-chain activity | Methodologies, query definitions and source coverage vary; treat community dashboards as research leads until independently reproduced. |

On-chain flows are not a short-term buy/sell trigger by themselves. A large exchange-labelled transfer may be internal wallet consolidation, custody migration, collateral movement or a label correction. Require transaction-level evidence, confirmation depth, label confidence, source revision state and corroboration before escalating it.

### 3. Derivatives and regulated positioning

- **CFTC Commitments of Traders (COT):** official weekly positions for reportable CME futures/options participants, including Bitcoin futures. Use for slow positioning/crowding context, not intraday entries. Data is based on Tuesday positions and is normally released Friday; it is delayed and category labels are not a perfect map of directional intent.
- **CME Group futures/options statistics:** use official volume/open-interest/term-structure data where the relevant public or licensed dataset is available. CME futures are a separate regulated market from crypto-native perpetuals, but not a complete proxy for global crypto positioning.
- **Crypto-native derivatives datasets** (for example CoinDesk Data, Kaiko, Laevitas, CryptoQuant): compare funding, open interest, basis, liquidations, options implied volatility/skew and venue differences. Treat vendor-derived liquidation feeds as estimates unless the methodology and raw source are clear.

Required interpretation: price rise + open-interest rise is not automatically bullish; funding is not a standalone signal; liquidation maps are estimates and may be modelled from public trades/positions. Separate actual exchange-published values from vendor estimates.

### 4. DeFi, stablecoins and protocol state

- **DeFiLlama** (already integrated for stablecoin quotes): protocol TVL, stablecoin supply/flows, fees/revenue and bridge metrics. Its methodology is open and adapter-based; preference is given to on-chain calls, but some adapters use subgraphs or APIs. Its documentation says almost all token valuations use CoinGecko, so DeFiLlama TVL/price values must **not** be counted as an independent price vote against CoinGecko.
- **THORChain Midgard/THORNode:** primary protocol state for pool depths, swaps, fees, liquidity and network-specific events. Cross-check protocol endpoints and on-chain events where feasible; do not treat pool USD valuation as an independent USD oracle if its price inputs share exchange/aggregator sources.
- **DEX Screener** (already integrated for discovery): pair discovery and venue context for long-tail tokens. Do not treat pair-reported volume or a thin pool spot quote as reliable global fair value. Require contract identity, chain, pool age, executable depth and independent swap evidence.

### 5. Macro and event context

Use primary-source macro series (Federal Reserve/FRED, US Treasury, ECB where relevant), official central-bank releases, regulator notices, exchange status/postmortems, protocol governance and security advisories. Macro/event context is a regime/risk input, not a directional oracle. Store publication time separately from the time the underlying event occurred.

## Source independence: mandatory rules

1. **Track lineage.** Every observation must identify provider, upstream venue/protocol, instrument, market type, quote currency, endpoint/feed, event timestamp, provider timestamp, local receive timestamp and retrieval time. Store methodology/version and licence/terms reference.
2. **Do not count mirrors as independent votes.** CoinGecko and DeFiLlama may share price inputs; benchmark vendors may include the same exchanges; vendor A and vendor B may both redistribute the same venue feed. Maintain an explicit source-dependency graph.
3. **Keep evidence families separate.** Spot trades, spot L2, perpetual trades, futures index/mark price, options IV, on-chain transfers, protocol pool state and reference benchmarks are not interchangeable.
4. **Normalize quote currencies carefully.** BTC/USDT is not exactly BTC/USD. Track stablecoin basis/depeg and FX conversion with timestamped inputs. Never silently compare USD and USDT values as identical.
5. **Use robust consensus only when justified.** A reference estimate may use a median or robust weighted estimator over genuinely independent, fresh, liquid venues. Weights must reflect executable depth, spread, freshness, latency, market integrity and venue reliability—not reported volume alone. Publish dispersion and the excluded observations. A minimum independent-source count is required; otherwise mark consensus unavailable.
6. **No source silently overwrites another.** Raw observations are append-only. Corrections, backfills and label changes are new versions linked to the original record.
7. **Fail closed on unresolved conflict.** If the primary venue and independent benchmark/venues materially diverge, or source lineage is unknown, block a trade signal and record the reason. Do not auto-switch to a convenient source without requalification.
8. **Separate price verification from execution quality.** A benchmark can challenge a price; only the intended execution venue's current order book and subsequent fills can describe executable cost. Public data cannot prove how the exchange would fill our order.
9. **Treat manipulation indicators as probabilistic.** Wash-trade size distributions, Benford tests, spoofing/layering patterns and abnormal cancellation rates are forensic/heuristic evidence. Do not declare misconduct or block solely on one statistical anomaly. L2 snapshots cannot reliably reconstruct individual order lifetimes; cancellation analysis needs sufficiently granular event data (ideally L3).
10. **Avoid look-ahead bias.** Historical backtests must use point-in-time provider observations and labels as they were known then, not today's revised entity labels or backfilled history.

## Proposed architecture for this repository

### Evidence layers

1. **Raw source adapters** — one adapter per provider, read-only, strict schema validation, bounded timeout/rate limits, no hidden retry loops, no credentials unless required.
2. **Canonical observation envelope** — source lineage, venue/protocol, instrument, market type, base/quote, event/receive/persist times, sequence/trade IDs, freshness, revision, licence class and raw-payload hash.
3. **Source quality registry** — per-source availability, latency distribution, gap/duplicate rate, timestamp drift, historical revision rate, market coverage, API incidents and lineage dependencies.
4. **Independent price/reference panel** — venue-level spot observations plus benchmark indices; calculates dispersion and source quorum without merging unlike markets.
5. **Cross-market stress panel** — spot/perpetual basis, funding, open interest, liquidations, options IV/skew, CME positioning, stablecoin basis and liquidity.
6. **On-chain/protocol panel** — exchange flows, miner flows, mempool pressure, stablecoin supply/flows, THORChain pool depth and protocol events.
7. **Integrity decision** — explicit `healthy / degraded / blocked`, reasons, evidence IDs, confidence and missing-source list. Unknown is never healthy.
8. **Research journal** — append-only observations and anomaly records; every derived signal links to the exact input versions.

### Signal policy

- **Green / eligible for research:** enough independent, fresh sources; price dispersion within a historically calibrated band; no unresolved integrity incident; book/flow continuity verified.
- **Amber / observation only:** a secondary source is stale, source quorum is marginal, derivatives/on-chain evidence conflicts, or a market event is being investigated.
- **Red / blocked:** source outage, sequence gap, stale/future data, material cross-venue divergence, stablecoin depeg affecting quote conversion, uncertain instrument identity, or broken provenance.

Thresholds must be learned from historical distributions and stress-tested out-of-sample. No arbitrary fixed basis-point limit should be introduced as a production truth.

## Adoption order under the project's cost and safety limits

1. **Now, no new spend:** document source lineage; use public Coin Metrics Community data only for non-commercial research within its terms; CFTC COT; DeFiLlama; mempool.space; official CME public information; public THORChain state. Respect rate limits and cache responsibly.
2. **Next engineering phase:** add a provider-neutral envelope and a read-only reference-price comparison test harness. First candidates for BTC price corroboration: Coin Metrics reference data and CME CF reference data where access/terms permit. Neither is an L2 failover.
3. **Later, only after cost/licence approval:** evaluate one institutional feed (Kaiko or CoinDesk Data) against our own capture for raw trades/L2, historical coverage and source lineage. Do not subscribe to multiple overlapping vendors by default.
4. **On-chain depth:** compare Glassnode and CryptoQuant definitions on a fixed sample before paying. Start with public node-derived Bitcoin network telemetry; avoid paying for duplicate dashboards.
5. No provider subscription, Railway deployment, production collector, Paper Observer or strategy runtime is authorized by this document.

## Known caveats and evidence quality

- Coin Metrics, CME CF, Kaiko and CoinDesk Data are specialist providers, but their market prices ultimately depend on selected exchanges and/or upstream feeds. They improve transparency and comparison; they do not make the market source-free.
- CFTC is a regulator and its COT is primary data, but the report is weekly, delayed and covers CME positions only.
- Glassnode and CryptoQuant are analytics providers, not custodians or omniscient wallet registries. Address attribution is uncertain and can be revised.
- DeFiLlama is open and useful, but its own methodology notes that most token prices come from CoinGecko. Do not count those prices as a second independent vote.
- Mempool.space provides useful Bitcoin network telemetry, not exchange price discovery.
- Research papers on wash trading are sample- and period-specific. Use their detection ideas as diagnostics, not blanket claims about every venue.

## Public references reviewed

- Coin Metrics, [Prices Methodology](https://docs.coinmetrics.io/market-data/methodologies/coin-metrics-prices-methodology) and [Community Data](https://docs.coinmetrics.io/access-our-data/community-data).
- Coin Metrics, [Market Trades collection and normalization](https://docs.coinmetrics.io/market-data/market-data-overview/market-trades).
- CME Group / CF Benchmarks, [Cryptocurrency Benchmarks](https://www.cmegroup.com/markets/cryptocurrencies/cme-cf-cryptocurrency-benchmarks), [methodology overview](https://www.cmegroup.com/education/lessons/cryptocurrency-reference-rates-and-real-time-indices-overview) and [FAQ](https://www.cmegroup.com/articles/faqs/cme-cf-cryptocurrency-benchmarks-faq.html).
- Kaiko, [Exchange Ranking methodology](https://www.kaiko.com/exchange-ranking) and [Reference Rates](https://www.kaiko.com/indices/reference-rates-crypto-markets).
- CoinDesk Data, [institutional market data coverage](https://data.coindesk.com/).
- Glassnode, [Exchange Data Transparency Notice](https://docs.glassnode.com/further-information/exchange-data-transparency-notice).
- CryptoQuant, [Data API coverage](https://www.cryptoquant.com/apis).
- CFTC, [Commitments of Traders](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm) and [report timing/method](https://www.cftc.gov/MarketReports/CommitmentsofTraders/AbouttheCOTReports/index.htm).
- DeFiLlama, [methodology](https://docs.llama.fi/) and [API documentation](https://api-docs.defillama.com/).
- Mempool.space, [REST API](https://mempool.space/docs/api/rest).
- NBER, Cong et al., [Crypto Wash Trading](https://www.nber.org/papers/w30783).
- Schwenkler, Shah & Yang, [Aggregate Confusion in Crypto Market Data](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4673905).

---
This document is an architecture and research decision record. It does not claim that any new provider has been connected, that live failover exists, or that any market signal has been validated for profitability.


## 2026-12-20 implementation increment: provenance envelope and conservative quorum

Added `src/bot/market_data_sources.py` as a pure, read-only foundation:
- immutable source lineage and observation contracts;
- timezone-aware event/receive/persist timestamps, positive decimal price and raw-payload SHA-256 validation;
- explicit upstream-root identifiers (for example `exchange:binance` or `chain:bitcoin`);
- conservative pairwise-disjoint upstream quorum: an aggregator that overlaps direct venue roots cannot add another independent vote;
- stale, future-dated and unknown-lineage observations are excluded;
- median and maximum price dispersion are reported as diagnostics, not treated as proof of truth or as an automatic trade signal.

The initial exchange-source target is Binance, Coinbase, Kraken, OKX and Bybit. This is an architecture target, **not a statement that five live adapters have been connected**. The production collector and accepted BTC book/flow quality gate remain Binance-specific. No failover, multi-venue runtime, new API credentials, Railway work, paper runtime or execution path was activated.

### Bybit-specific feed caveat

Bybit public spot and linear market streams are separate market types. Its standard order-book stream provides snapshots/deltas and update identifiers; the full-depth channel has its own snapshot-bridge and sequence rules. The standard public book excludes RPI liquidity; a separate RPI feed exists and must not be silently mixed with the standard book. Adapter work must validate reset markers, update-ID continuity, matching-engine timestamp (`cts`), transport receive time and the exact REST snapshot bridge before marking a local book synchronized.

Official references reviewed:
- Bybit [public WebSocket connection and heartbeat](https://bybit-exchange.github.io/docs/v5/ws/connect)
- Bybit [spot/linear order-book stream](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook)
- Bybit [full order-book synchronization procedure](https://bybit-exchange.github.io/docs/v5/websocket/public/full-ob)
- Bybit [RPI order-book stream](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook-rpi)
- Bybit [REST order-book snapshot and RPI exclusion](https://bybit-exchange.github.io/docs/v5/market/orderbook)

### Next implementation gates

1. Build separate read-only adapters for each venue and market type; never reuse Binance sequence assumptions for another exchange.
2. Persist raw payload hash, source ID, upstream roots, exchange event time, local receive time, sequence/trade identity and revision metadata before normalization can discard details.
3. Add source health/lineage endpoints and cross-venue divergence diagnostics; do not make a composite price tradable yet.
4. Add aggregator observations as corroboration with explicit upstream dependency sets, not extra votes by provider name.
5. Test disconnects, duplicate/out-of-order updates, sequence resets, stale/future clocks, snapshot races, symbol metadata changes, rate limits and regional/API outages with deterministic fixtures.
6. Only after a long read-only observation period, calibrate quorum and divergence thresholds from measured distributions. Unknown lineage or insufficient independent sources remains blocked.

This increment does not establish that the five exchanges are honest, fully independent in every operational respect, or continuously available. It establishes a code contract for not overstating independence.
