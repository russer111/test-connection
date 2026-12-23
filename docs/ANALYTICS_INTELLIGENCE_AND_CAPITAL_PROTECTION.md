# Intelligence, Research & Capital Protection Layer

## Purpose
The intelligence layer is the system-wide research and situational-awareness service. It supplies evidence and risk events to every strategy: THORChain BTC accumulation, multi-asset spot trading, stablecoin-quoted strategies, volatility, arbitrage, DEX liquidity/LP management and future modules. The platform-wide objective is risk-controlled growth of the initial capital, not BTC accumulation alone. Only the THORChain BTC accumulator has a dedicated BTC/satoshi accumulation objective. Other strategies retain native quote-currency accounting (for example USDC or USDT), while portfolio-level reference-currency views remain separate. Evidence-based temporary rotation between BTC and stablecoins is permitted when total conversion costs and risks are justified. See [Capital Growth and Multi-Currency Trading Objective](CAPITAL_GROWTH_AND_MULTI_CURRENCY_TRADING_OBJECTIVE.md). It is not an autonomous portfolio manager and does not replace deterministic risk controls.

Core rule: AI may interpret and explain; deterministic policy code decides whether an action is permitted. A model-generated summary, sentiment score or single indicator must never directly authorize a trade, transfer, withdrawal or LP rebalance.

## 1. Fundamental knowledge base
Maintain a versioned, searchable knowledge graph and document store covering:
- Bitcoin: monetary policy, issuance/halvings, mining, hashrate/difficulty, institutional flows where licensed, custody, market structure and major historical events.
- THORChain: architecture, nodes/validators, vaults, liquidity pools, swaps, streaming swaps, fees, incentives, solvency/bonding, network upgrades, incidents and governance.
- DeFi/DEX: AMM designs, concentrated liquidity, impermanent/divergence loss, lending, liquidations, bridges, stablecoins, oracles, MEV, tokenomics, emissions and protocol revenue.
- Each tracked asset/protocol: contract addresses by chain, token supply/unlocks, emissions, treasury, governance, dependencies, audits, admin/upgrade controls, known incidents and official links.
- Macro/regulatory context: central-bank decisions, inflation/jobs releases, major policy/regulatory actions and relevant market calendars.

Every knowledge item stores source URL, publisher, publication/effective time, retrieval time, asset/protocol tags, confidence, version and review status. Keep facts separate from hypotheses and commentary. Prefer primary sources (protocol documentation, governance forums, code releases, audit reports, chain data, regulator/exchange announcements); secondary sources corroborate but should not be the sole authority for critical events.

## 2. Historical data, charts and pattern research
Build a time-series warehouse for:
- OHLCV and trades across venues; spreads, order-book depth and price impact where available.
- Market capitalization, supply, funding/open interest/liquidations where licensed, dominance, volatility and cross-asset correlations.
- Chain activity, fees, active addresses, transfers, DEX volume, pool TVL/depth, LP fee revenue, stablecoin supply/flows, bridge flows and protocol revenue.
- THORChain pool depths, swaps, fees, liquidity changes, network state and quote economics.
- Portfolio/strategy observations, simulated decisions, fills, fees, slippage, exposure, drawdown and benchmark comparisons.

Research methods:
- Multi-timeframe charts: candles, volume, drawdown, realized volatility, ATR, moving averages, VWAP where appropriate, funding/open interest and liquidity overlays.
- Regime classification: trend/range, volatility regime, risk-on/off proxies, liquidity expansion/contraction and correlation breaks.
- Event studies: measure historical market response around halvings, rate decisions, listings/delistings, protocol upgrades, exploits, depegs, major liquidations and regulatory events.
- Pattern library: define each pattern with measurable conditions, sample count, market regime, forward-return distribution, adverse excursion, transaction-cost assumptions and confidence interval.
- Similarity search: compare current conditions with historical windows, displaying analogs as uncertain scenarios, not predictions.
- Backtesting: point-in-time data, no look-ahead or survivorship bias, realistic fees/slippage/latency, out-of-sample and walk-forward validation. Record failed as well as successful hypotheses.

Do not label a chart shape as a reliable pattern unless it survives out-of-sample testing and costs. Preserve raw observations and data-quality flags so derived metrics can be recomputed.

### Technical Market Intelligence (TMI) — dedicated submodule

TMI formalizes the technical-analysis part of this layer: live and historical multi-timeframe candles, trend/momentum/volatility/volume features, market structure, Fibonacci candidate zones, candlestick/chart patterns, relative strength across selected assets (including versus BTC where useful), and chart annotations. It is a shared research and evidence service for all eligible strategy modules, not an independent execution strategy. No asset—including BTC—is the universal target or mandatory quote currency.

The feature engine must calculate indicators from server-side canonical data and attach source, venue, pair, timeframe, event/receive timestamps, closed/partial state, calculation version, input coverage and quality. The portal may render those values and overlay controls, but must not calculate authoritative strategy signals from unverified browser data. Correlated indicators are grouped into independent evidence families to avoid false multi-vote confirmation.

Fibonacci and visually identified chart patterns remain hypotheses: use deterministic, time-confirmed pivots, volatility-aware zones, explicit invalidation and comparisons against random/non-Fibonacci baselines. Only point-in-time, out-of-sample results after realistic execution costs may justify a Paper Trading candidate.

The dedicated specification, indicator catalogue, source architecture, chart-renderer evaluation, multi-strategy integration and staged acceptance gates are documented in [Technical Market Intelligence plan](TECHNICAL_MARKET_INTELLIGENCE_PLAN.md). A strategy is evaluated in its own quote/settlement currency; BTC-relative strength is an optional analytical feature, not a required conversion or universal benchmark. Implementation remains deferred until the current core persistence and market-data reliability gates are complete.


## 3. Continuous news and event intelligence
Use a pluggable source registry, not one news API. Source classes:
1. Primary: official protocol blogs/docs, governance forums, GitHub releases/security advisories, exchange listing/status/maintenance notices, chain foundation announcements, regulator and central-bank publications.
2. Security: protocol incident pages, audit/security firm disclosures, bug bounty disclosures, exploit/bridge/oracle monitoring and chain status/RPC health.
3. Market data: exchange market feeds, DEX/pool feeds, derivatives/liquidation feeds and on-chain event providers.
4. Editorial/research: established crypto publications, research firms, market newsletters and analyst reports.
5. Public social signals: verified project accounts and selected public channels only where access is permitted and source identity can be validated. Treat social posts as unconfirmed until corroborated.

Ingestion requirements:
- RSS/Atom, official APIs, webhooks and WebSocket streams where available; use licensed providers for paywalled or rate-limited data. Respect terms, API quotas and copyright. Avoid brittle scraping and private groups.
- Polling cadence and connection health are source-specific. Persist raw payload/reference, canonical URL, publisher, author if available, original timestamp, ingestion timestamp, language and checksum.
- Normalize, translate for display when needed, deduplicate syndicated copies, cluster related reports into one evolving event and preserve original sources.
- Extract entities (asset, chain, protocol, exchange, contract), event type, affected services/markets, severity, certainty and likely transmission paths.
- Label as CONFIRMED, OFFICIAL_BUT_UNVERIFIED, MULTI_SOURCE_REPORT, SINGLE_SOURCE or RUMOR. Never silently promote rumor to fact.
- Rank by source reliability, corroboration, recency, directness, potential market/portfolio impact and uncertainty. Show why an item matters and what evidence supports it.
- Track corrections, retractions and updates. A later correction must update the event timeline and notify users if severity changes.

Portal feed:
- Live feed with filters by asset, protocol, chain, event class, severity and confidence.
- Event detail: concise summary, original source links, timeline, corroboration, affected positions/watchlists, historical analogs and unknowns.
- Separate news from machine-detected market alerts and analyst interpretations.
- Telegram: concise high-severity alerts with source links, timestamp, affected asset/position and explicit confidence label. Batch low-priority updates to avoid alert fatigue.

## 4. Analysis and signal synthesis
For each asset, protocol, pool and portfolio, generate an evidence-backed situation report:
- Fundamental state and material changes.
- Market structure and multi-timeframe technical state.
- On-chain and liquidity state.
- Derivatives/leverage state when reliable data is available.
- News/event timeline and source confidence.
- Historical analogs and scenario distributions.
- Exposure and estimated cost/risk of exit.
- Data freshness, missing inputs and model limitations.

Each signal includes stable ID, creation time, inputs and timestamps, rule/model version, affected entities, severity, confidence, expiry/TTL, invalidation conditions, supporting evidence and human-readable rationale. Keep forecast probability separate from confidence in the data. No black-box sentiment score may override hard risk limits.

## 5. Capital protection and emergency controls

### Independent Risk Engine
All strategies and LP managers call one central risk service before proposing or executing any action. Risk checks are deterministic, auditable and fail closed when critical data is stale, contradictory or unavailable.

Monitor:
- Portfolio and per-asset/protocol/chain/venue concentration.
- Price gaps, volatility spikes, spread widening, order-book/pool depth collapse and estimated exit slippage.
- Stablecoin depeg, oracle divergence, bridge pause/incident and chain congestion/finality/RPC health.
- Protocol exploit/critical vulnerability, emergency pause, governance/admin changes, suspicious token contract changes and exchange withdrawal/deposit suspension.
- Abnormal funding, open interest, liquidation cascades and cross-venue price divergence.
- LP out-of-range status, fee generation deterioration, pool TVL/depth decline, token imbalance and exit-cost escalation.
- Data-source outage, stale quote, timestamp skew, abnormal feed divergence and missing risk inputs.

### Risk states and actions
Use a portfolio-wide and per-position state machine:
- NORMAL: monitor and permit paper simulations under configured limits.
- WATCH: anomaly detected; increase sampling, refresh quotes, annotate affected positions and notify.
- DEFENSIVE: reduce new risk; block new entries and LP deposits; tighten strategy limits; require fresh independent data.
- PROTECT: pause affected strategy/venue/protocol; prohibit adding exposure; prepare exit/reduction proposals and require explicit approval for live actions.
- EMERGENCY: global or scoped kill switch; stop all new orders and automated rebalances; disable bot execution credentials where operationally supported; alert through independent channels.
- RECOVERY: no automatic return to NORMAL. Require data integrity checks, incident resolution, cooldown and explicit policy/human review.

Initial implementation is alert + simulation + pause of bot-generated proposals. It must not move funds, sell assets, withdraw liquidity or sign transactions. Any later live protective action requires separate explicit opt-in, user-defined limits, pre-trade simulation, idempotency, transaction verification and a tested rollback/compensation plan where possible.

### Hard safeguards
- Independent kill switch accessible from portal and Telegram (authenticated and confirmation-protected).
- Max portfolio drawdown, daily loss, per-asset exposure, protocol/chain concentration and max slippage/gas limits.
- Stale-data and source-disagreement circuit breakers.
- Cooldowns, hysteresis and multi-signal confirmation to avoid oscillation/false positives; critical confirmed incidents may bypass normal cooldown to block new risk.
- No unlimited token approvals; no seed phrases or raw private keys in application, database, logs, Telegram or GitHub.
- Separate read-only analytics credentials from any future signer. No withdrawal permission for exchange API keys used by analytics.
- Every alert, risk transition, override and attempted action is auditable with actor, timestamp, inputs, rule version and outcome.
- Notifications are not the only safety mechanism; server-side controls remain active if Telegram or the browser is offline.

A composite risk score may prioritize attention, but critical conditions also have direct hard gates. A confirmed exploit or chain halt affecting a position blocks new exposure regardless of aggregate score. Unknown or stale data increases risk; it must not be interpreted as safety.

## 6. Portal information architecture
Add an Intelligence area with:
- Market overview: BTC, market breadth, dominance, volatility, stablecoin/liquidity indicators and selected chain metrics.
- Live news/event stream with source and confidence labels.
- Asset/protocol research pages: fundamentals, tokenomics, history, governance, risks, source library and event timeline.
- Interactive charts with synchronized timeframes, technical/volume/liquidity/on-chain overlays and annotations.
- Historical patterns and event-study explorer with sample counts and uncertainty.
- Portfolio risk cockpit: exposures, drawdown, stress scenarios, liquidity/exit estimates, active warnings and risk state.
- LP intelligence: pool ranking, net-yield scenarios, range status, fees, divergence loss and exit simulation.
- Alert center and audit trail: acknowledged/unacknowledged, rule, severity, affected position, evidence and action history.
- Data health page: source status, last update, latency, coverage gaps and quota status.

Every chart and metric shows provider, unit, timeframe, last updated time and missing-data markers. Users can inspect the raw source behind an important number or alert.

## 7. Proposed service architecture
Keep ingestion and analysis asynchronous and independently restartable:
1. source_registry: provider configuration, credential references, quotas, health and reliability metadata.
2. market_ingestor: REST/WebSocket/webhook adapters for CEX, DEX, THORChain and on-chain data.
3. news_ingestor: RSS/Atom/API/webhook and permitted public-source adapters.
4. normalizer: canonical asset/protocol/chain IDs, timestamps, units, deduplication and data-quality checks.
5. event_store: append-only raw events and normalized event timeline.
6. timeseries_store: OHLCV, market, derivatives, on-chain, pool and portfolio series.
7. knowledge_base: versioned documents, entity graph, source citations and retrieval index.
8. analytics_engine: indicators, event studies, regime detection, historical analogs and scenario calculations.
9. risk_engine: deterministic limits, circuit breakers, state machine and kill switch.
10. alert_router: portal/WebSocket, Telegram and fallback notification channels.
11. api_gateway + portal: authenticated query and control plane; read-only by default.
12. audit_log: immutable record of data lineage, signals, risk decisions and user approvals.

Suggested initial technology choices: PostgreSQL + TimescaleDB for relational/time-series data; object storage for raw payloads and historical files; Redis only for ephemeral cache/queues if needed; a task queue/event bus for ingestion fan-out. Keep provider adapters behind interfaces so vendors can change without rewriting strategies. Validate choices with deployment and load tests.

## 8. Provider strategy
Use multiple independent providers and direct primary sources. Candidate integrations (availability, coverage, pricing, licensing and rate limits must be validated before implementation):
- CoinGecko / GeckoTerminal: broad market metadata, historical price/OHLCV and on-chain pool data; paid WebSocket options for streaming.
- DefiLlama: protocol TVL, yields, fees/revenue, stablecoins, bridges, DEX and derivatives metrics; confirm current endpoint and plan requirements.
- Direct exchange APIs: venue-specific trades, order books, funding, open interest and status notices.
- THORChain Midgard/THORNode: network, pool, swap and quote data.
- Chain explorers / RPC / indexed-data providers: contract events, balances, transfers and protocol-specific on-chain facts.
- Official protocol/exchange/regulator feeds and GitHub security/release channels for primary events.
- Established crypto news APIs/RSS as discovery and corroboration, never as the only source for critical incidents.

Do not assume any provider is free, unlimited, complete or real-time. Store provenance and plan-specific limitations. Critical prices and incidents should be cross-checked with independent sources where possible.

## 9. Delivery plan and acceptance criteria

### INTEL-0 — contracts and data model
- Typed schemas for source, article, event, entity, observation, signal, risk state and audit record.
- Source registry, provenance and freshness contracts.
- Unit tests for deduplication, timestamp normalization, stale-data rejection and event confidence labels.

### INTEL-1 — market history and charts
- Historical BTC, THORChain and tracked-asset OHLCV plus selected market/on-chain metrics.
- Chart API and data-health indicators.
- Reproducible backfill with rate-limit handling and gap detection.

### INTEL-2 — news MVP
- RSS/Atom and official API adapters; canonical URLs, deduplication and event clustering.
- Portal feed and Telegram high-severity alerts.
- Every item links to its original source and displays timestamp/confidence.

### INTEL-3 — research engine
- Fundamental profiles and versioned knowledge base.
- Event taxonomy, event studies, historical analogs, multi-timeframe indicators and walk-forward evaluation.
- Forecasts and confidence calibrated separately; no unsupported predictive claims.

### INTEL-4 — defensive risk cockpit
- Central risk gate, circuit breakers, scoped/global pause, stale-data fail-closed behavior.
- Simulated protective proposals, portfolio stress tests and exit-liquidity estimates.
- Fault-injection tests: provider outage, stale feed, price gap, depeg, chain halt, exploit alert, Telegram outage and conflicting feeds.

### INTEL-5 — controlled live protection review
- Only after paper/dry-run evidence, security review and explicit user approval.
- Define exactly which actions are allowed, max amounts, assets, venues, slippage, gas, cooldowns and confirmation policy.
- Default remains no live execution; user can disable it globally at any time.

Acceptance criteria:
- A source outage or stale critical feed is visible and cannot silently produce a green/normal risk state.
- A high-severity event is traceable to original evidence and its confidence classification.
- Similar news from multiple publishers is clustered without losing source links.
- Historical studies are reproducible and prevent look-ahead leakage.
- Every risk transition explains triggering inputs and policy version.
- Kill switch blocks new bot actions even when the news feed, portal or Telegram is unavailable.
- No automated transfer, withdrawal, signing or live trade exists in the initial intelligence release.

## 10. Non-goals and limitations
- "All sources" cannot literally be guaranteed: coverage, API access, latency, language and licensing vary. The goal is broad, redundant, auditable coverage with explicit blind spots.
- Historical similarity does not mean the future will repeat.
- News sentiment and AI summaries can be wrong, delayed, manipulated or spoofed.
- Alerts cannot guarantee capital preservation; gaps, illiquidity, chain failures and protocol exploits can make exits impossible.
- This module is decision support and risk containment, not a promise of profit or loss prevention.


## 9. Future research module: Whale Intelligence (deferred)

**Status: planned for a later phase; not part of the current core-engine implementation.** This module will study publicly observable large-wallet and venue-account behaviour as an additional evidence source for market analysis. It is not a standalone trading strategy and must not independently authorize risk or simulated/real orders.

Planned capabilities:
- Discover and maintain a provenance-backed registry of candidate wallets/accounts across supported chains and venues.
- Reconstruct observable spot, DeFi and derivatives positions only where source data supports it; keep these exposure types separate.
- Measure realized and unrealized PnL, net ROI, win rate, expectancy, profit factor, drawdown, leverage, funding, holding time, concentration and sample size.
- Track current long/short exposure and changes in positions, distinguishing new entries, additions, reductions and exits.
- Evaluate groups of independently evidenced entities, synchronized activity and concentration without assuming that linked addresses are necessarily one owner.
- Test whether wallet cohorts add out-of-sample predictive value at defined horizons after fees, funding, slippage, latency and data-coverage limitations.
- Preserve inactive and unsuccessful candidates and apply point-in-time ranking, look-ahead/survivorship/multiple-testing controls.

A 75–90% historical win rate may be used as an initial discovery filter only. It is not a qualification rule or proof of skill. Ranking must emphasize risk-adjusted net performance, persistence, drawdown, sample size and independently validated data quality. The system must not infer or claim insider information or real-world identity from wallet activity.

### Relationship to Copy Trading

Keep **Whale Intelligence as a distinct analytics module**, but design its wallet registry, entity-resolution evidence, position reconstruction and performance ledger as reusable foundations for the future Copy Trading module. The two modules have different purposes:
- Whale Intelligence asks whether observed wallet behaviour contains reliable, incremental information for market analysis. Its outputs are evidence/features with confidence and freshness, not instructions to copy trades.
- Copy Trading, if resumed in a later phase, evaluates whether a user could safely and realistically follow a trader, including execution delay, capacity, slippage, fees, funding, drawdown, risk limits and operational constraints.

A high Whale Intelligence score must never automatically make an account eligible for Copy Trading. Copy Trading requires its own independent suitability, risk and execution validation. No wallet tracking collector, copy execution, paid provider or subscription is authorized by this roadmap entry.

Detailed research design and source assessment: [Whale Intelligence research plan](WHALE_INTELLIGENCE_RESEARCH_PLAN.md).
