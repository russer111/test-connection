# Source-code audit — trading, data, execution and research systems

**Date:** 2026-12-24  
**Purpose:** record code-level observations from pinned upstream commits. This is a focused engineering inspection, not a full security audit or profitability validation.

## 1. Freqtrade — modular entry protections

**Reviewed files:** ProtectionManager, StoplossGuard, MaxDrawdown, CooldownPeriod, DataProvider at commit `98b7264b67284b0d5b50d6886e88d46528e5be31`.

### Observed implementation

- ProtectionManager loads named protection handlers through a resolver and exposes both global and per-pair stop checks.
- StoplossGuard queries closed trades in a configurable lookback window. It counts stop-loss, trailing-stop-loss, exchange stop-loss and liquidation exits whose profit is below a configured threshold. Once the configured count is reached, it creates a global and/or pair lock until a calculated time.
- The guard can separate long/short sides and can disable global locking in favor of per-pair behavior.
- MaxDrawdown calculates recent drawdown from closed trades. It supports a legacy ratio mode and an equity mode that reconstructs balance before the lookback window, then calculates account-relative drawdown.
- CooldownPeriod locks a pair after its most recent closed trade for a configurable period.
- DataProvider uses bounded message cache (`PeriodicCache(maxsize=1000)`), caches analyzed frames, separates backtest and live data, and supports external producers.

### Engineering interpretation

This is a useful **entry circuit-breaker layer**. It reduces repeated entries into a pair after repeated stop-outs and can pause the entire strategy after a drawdown event. It does not by itself guarantee that existing positions are closed, that an exchange stop is present, or that a position cannot lose more than the configured stop during a gap.

### Potential adaptation

- Build a central, venue-independent risk gate with independent scopes: strategy, asset/pair, venue, module and whole portfolio.
- Record every trigger with evidence: threshold, lookback, closed trade IDs, realized P&L, time window, reason and unlock time.
- Require explicit operator reset for severe account-wide stops; a time-based cooldown may be sufficient for local pair locks.
- Add a second live-equity monitor. A closed-trade-only protection will not see an unrealized intraday collapse until the trade closes.
- Keep risk-gate decisions auditable and deterministic.

**Do not copy the default thresholds blindly.** The value of these protections depends on strategy frequency, volatility, trade duration and capital allocation.

## 2. Hummingbot — order lifecycle and bounded telemetry

**Reviewed files:** OrderBookTracker, ClientOrderTracker, ExecutorBase, PositionExecutor at commit `3351adad0a09f6a57a202219d3e52fe794672421`.

### Observed implementation

- OrderBookTrackerMetrics counts processed/rejected diffs, snapshots and trades, tracks per-pair message rates and keeps latency summaries.
- LatencyStats uses a rolling deque capped at 100 samples and by default records detailed latency for one in every ten messages, while maintaining message counts and min/max. The average is explicitly approximate when sampling.
- ClientOrderTracker maintains separate active, cached and lost order collections. It can restore in-flight order tracking from serialized JSON state. Recently stopped orders remain in a bounded TTL cache (max 1,000, TTL 30 seconds); missing exchange orders are tracked and only marked lost after the not-found counter becomes strictly greater than the configured limit (default 3, so the fourth consecutive not-found observation in the reviewed path triggers the lost transition).
- PositionExecutor tracks open/close/TP orders, failed orders, cumulative fees, executed quantities and position close type. It uses Decimal for quantities and P&L values in its executor models.
- ExecutorBase wires order-created, fill, completion, cancellation and failure events into the executor lifecycle and exposes a structured ExecutorInfo snapshot.

### Engineering interpretation

This is a strong reference for **order reconciliation and telemetry**, not a substitute for our own ledger. A missing order lookup is not immediately treated as proof that an order disappeared. Active, recently terminal and lost orders are distinct states. Restart recovery is explicit rather than assuming in-memory state survived.

Sampling telemetry is acceptable for latency monitoring; it is not acceptable for raw order-book events, trades, fills or audit evidence.

### Potential adaptation

- Model order states as a persistent finite-state machine: intent → submitted → acknowledged → partial fill → filled/cancelled/rejected/unknown → reconciled.
- Distinguish a terminal order from an unresolved/lost order.
- Use bounded caches only for acceleration; the authoritative state remains persistent.
- Add reconciliation sweeps that compare our journal with venue read-only order/trade/account evidence where the protocol permits.
- Keep full raw market events; sample only derived telemetry and dashboards.
- Add explicit metrics for rejected sequence updates, stale books, feed lag, reconnect count, order status lag, unknown orders and fee reconciliation.

## 3. NautilusTrader — pre-trade risk gateway and book ownership

**Reviewed files:** RiskEngine, DataEngine book subscriptions, execution protection price and execution report reconciliation at commit `d0439428ccd48fc9440e75405822e468923edfcd`.

### Observed implementation

- RiskEngine is a central gateway between strategy commands and execution. Its documented responsibilities include order validation, balance checks, position sizing limits and trading-state controls.
- The engine has per-instrument maximum notional limits, submit/modify throttlers and a reservations collection. This is more robust than leaving all checks inside individual strategies.
- The book DataEngine tracks book-delta, depth and snapshot subscriptions separately, with explicit subscription ownership. A subscription being present is not treated as proof that the upstream feed is active or that the book is complete.
- The book request path imposes an open-event limit (10,000) for sources that do not mark the last event in a request.
- Execution protection price calculation uses checked fixed-point arithmetic and rejects missing bid/ask, unsupported order types, overflow and precision that cannot be represented at the instrument increment.
- Execution report reconciliation is a distinct engine responsibility, rather than a dashboard-only concern.

### Engineering interpretation

This is the best reference in this sample for separating **strategy intent, risk authorization, market-data ownership and execution reconciliation**. The design makes it possible to reject unsafe commands before they reach a connector.

### Potential adaptation

- Create an independent Risk Gateway API that accepts a proposed action and returns ALLOW / REDUCE / REJECT / PAUSE, plus machine-readable reasons.
- Check portfolio/module/asset exposure, max order notional, available capital, stale quote/book, price collars, daily loss, order rate and duplicate intent.
- Reserve capital before allowing an action; release or reconcile the reservation only when the operation reaches a known terminal state.
- Make all arithmetic exact and bounded; reject impossible precision rather than silently rounding.
- Keep feed subscription state, feed health and book completeness as separate fields.

## 4. QuantConnect LEAN — portfolio drawdown and concentration

**Reviewed files:** MaximumDrawdownPercentPortfolio and MaximumSectorExposureRiskManagementModel at commit `b8e3449b351389bdec58cd12b4c8995c02cef98e`.

### Observed implementation

- MaximumDrawdownPercentPortfolio tracks the initial portfolio value and optionally a trailing high-water mark.
- It computes drawdown as current portfolio value / high-water mark minus one.
- When the threshold is breached and there are targets, it cancels insights and emits zero-quantity portfolio targets for the targeted symbols. The code comment says the algorithm needs to be manually restarted after this protection triggers.
- MaximumSectorExposureRiskManagementModel groups securities by sector, sums absolute holdings or pending target notional, and scales target quantities down when the sector exceeds its cap.

### Engineering interpretation

This demonstrates two separate protections: **portfolio drawdown stop** and **concentration limit**. They should not be collapsed into a single “risk score”.

### Important limitation

The drawdown implementation emits liquidation targets for symbols in the supplied target list; it is not a universal exchange-side stop guarantee. The risk layer still depends on the execution system being able to act. A gap, rejected order or venue outage can prevent the target from becoming a fill.

### Potential adaptation

- Track high-water mark and start-of-day equity per portfolio/module.
- Add asset/venue/protocol/quote-currency concentration limits, not only sector limits.
- On a severe breach, stop new actions first, then request controlled exits and verify their completion separately.
- Require a persistent incident state and explicit recovery policy.

## 5. vn.py — event-driven architecture and canonical market objects

**Reviewed files:** MainEngine and core data objects at commit `799f1db7b46e9d71e1362927a0af9eab00c62ae4`.

### Observed implementation

- MainEngine composes an EventEngine, gateways and pluggable function engines/apps.
- It exposes a common interface for ticks, orders, trades, positions, accounts, contracts and active orders across gateways.
- Data objects include the gateway/source name, which is useful provenance.
- TickData carries last trade, five levels of bid/ask price and quantity, and local receive time.
- OrderData and TradeData have venue/gateway-qualified IDs to avoid collisions between connectors.

### Engineering interpretation

A clean event-driven boundary and explicit source provenance are reusable. However, the inspected dataclasses use Python float for price, volume, balance and P&L fields. That is not safe to copy into our authoritative money ledger without a separate exact-decimal representation.

### Potential adaptation

- Keep canonical venue-qualified identifiers and source labels.
- Separate server timestamp from local receive timestamp.
- Preserve exact raw payload and decimal strings alongside normalized numeric analytics fields.
- Use typed event contracts and avoid connector-specific fields leaking into strategy code.

## 6. WonderTrader — dynamic drawdown and replay/fill simulation

**Reviewed files:** WtSimpRiskMon.cpp, WtDataReader.cpp and MatchEngine.cpp at commit `08b230dd05facf6d650d949bfe51054115a2ecb1`.

### Observed implementation

- The simple risk monitor computes current balance/equity against prior dynamic balance/high-water references.
- It includes intraday drawdown and multi-day drawdown branches. Intraday threshold can reduce strategy volume via a configurable scale; the multi-day branch sets volume scale to zero after the configured threshold.
- The data reader stores historical and realtime paths separately, handles a block header with version/compression flags, validates compressed block length and migrates older bar/tick binary layouts into the newer layout.
- The backtest MatchEngine models orders as active, pending cancel or terminal; it checks the current tick and available bid/ask/last-trade volume, uses a queue estimate for passive orders and emits order/fill callbacks.
- Price levels are converted to integer ticks using a fixed multiplier in the inspected code.

### Engineering interpretation

Useful patterns:
- intraday and multi-day drawdown are distinct controls;
- reduce risk progressively before a full stop;
- explicit data-format versioning and backward conversion;
- replay should model partial fills and queue position instead of filling every order at the candle close.

### Caution from source inspection

The inspected MatchEngine's update_lob implementation appears to assign bid-side depth from ask-side quantity in one location. This may be a defect or a context-specific implementation detail; it has not been independently reproduced or tested. Do not copy this code or its book logic. Treat it as a specific item for deeper test/issue review if WonderTrader is studied further.

The fixed 1e4 price scaling is also not a universal precision model; crypto assets have venue-specific tick sizes and quantity increments.

## 7. HFTBacktest — conservative queue and historical latency models

**Reviewed files:** queue.rs, latency.rs and order.rs at commit `5f3ec40b2afb764e0fea112f941ed85523ef4e88`.

### Observed implementation

- RiskAdverseQueueModel assumes queue position advances only when trades occur at the same price level; book quantity cancellations do not automatically improve the simulated queue position.
- ProbQueueModel allows queue position to advance on trades and book-size decreases, using a probability model based on quantity ahead/behind. It subtracts trade quantity before processing subsequent depth changes to avoid double counting.
- LatencyModel separates order-entry and order-response latency.
- IntpOrderLatency can interpolate actual historical request, exchange and response timestamps. Negative latency is used as a signal for technical rejection rather than impossible negative elapsed time.
- OrderBus maintains chronological timestamps for messages between local and simulated exchange; the source explicitly states that out-of-order arrival is simplified in this model.

### Engineering interpretation

For our liquidity and market-making research, queue-position assumptions can change a backtest materially. A conservative model should be a baseline; probabilistic queue advancement should be a sensitivity case, not a guaranteed fill.

### Potential adaptation

- Use recorded venue latency distributions, not one constant delay.
- Include request-to-exchange and exchange-to-client latency separately.
- Compare conservative, probabilistic and optimistic queue assumptions.
- Report fill probability, partial fill ratio, queue wait time, adverse selection and realized slippage.
- Keep this engine as an offline research reference only. Its latest repository push in the metadata snapshot was 2025-12-23, so maintenance freshness must be checked before any dependency decision.

## 8. StockSharp — useful rule taxonomy, but proprietary

**Reviewed files:** RiskManager.cs, RiskPnLRule.cs, RiskOrderFreqRule.cs, CacheableMarketDataStorage.cs and NetExposureLimit.cs.

The source provides a pluggable collection of risk rules and includes rules for P&L, order frequency, order price/volume, position size/time, commission, slippage and order/trade frequency. It persists rule configuration. CacheableMarketDataStorage invalidates cached data by instrument, data type and date after writes/deletes. NetExposureLimit describes both a volume cap and a notional cap.

**License finding:** the repository LICENSE is a StockSharp Custom License Notice. It explicitly states that the repository is proprietary and not under a general-purpose open-source license. Therefore, this is a design reference only; do not copy code or bundle it.

## 9. Research engines and portfolio analytics

### Qlib
- ProviderBackendMixin resolves pluggable storage backends.
- CalendarProvider caches calendars and builds a timestamp-to-index map for efficient lookup.
- Backtest executor exposes trading indicators including price advantage against TWAP/VWAP, order fulfillment rate, and weighted aggregation.
- Potential use: market calendars, feature pipelines, benchmark-relative execution quality, factor research and cache boundaries.
- Caution: feature quality and data leakage remain the researcher's responsibility.

### vectorbt
- Portfolio simulation uses a preparation → Numba simulation → construction → analysis pipeline.
- The simulator broadcasts arrays instead of allocating one Python order object per asset/timestamp, reducing memory overhead for parameter sweeps.
- It generates order records and equity/risk metrics.
- Potential use: fast exploratory parameter sweeps, not tick-accurate L2 fills.
- License is Apache 2.0 with Commons Clause; see separate license warning.

### Backtrader
- Strategy.qbuffer provides memory-saving modes for data lines, indicators and observers.
- Broker simulator supports commission, cash/margin checks, order types, volume fillers and configurable slippage.
- Useful as a backtesting design reference; current repository push is stale (2024-08-19 in the snapshot). Do not choose it as a new dependency without a maintenance check.

### QuantStats
- Source contains compounded-return, rolling-rank, distribution, benchmark pairing and portfolio statistics helpers.
- It explicitly drops non-overlapping/missing observations for paired benchmark estimators.
- Useful for reproducible performance reports and benchmark comparisons.
- Not a trading engine and not a substitute for our authoritative P&L calculation.

### FinRL
- DataProcessor separates source-specific download/cleaning/indicator steps.
- DRLAgent wraps algorithms such as A2C, DDPG, TD3, SAC, PPO, TQC and CrossQ with common training/prediction interfaces and TensorBoard callbacks.
- Potential use: isolated offline ML experiments only.
- It does not establish that reinforcement learning creates a durable trading edge. It requires strict out-of-sample, regime, transaction-cost and risk testing.

### Jesse
- Research candle API has explicit date bounds, warmup count and cache control.
- store_candles requires NumPy input and checks the first interval against 1-minute cadence.
- Our stronger validation should check every subsequent timestamp for gaps, duplicates, out-of-order data, invalid OHLC relations and negative volume.

### QUANTAXIS
- Data structures are built around Pandas and MongoDB collection queries.
- One reviewed adjustment-factor retrieval uses Mongo cursor batch_size=10,000 but then materializes results into a DataFrame. This bounds cursor batches but still grows memory with the full returned range.
- Potential use: separate factor/adjustment datasets and explicit market-data structures.
- Caution: inspect all code paths for full DataFrame materialization and database indexes before copying a storage pattern.

## 10. AI research agents — keep separate from trading authority

### TradingAgents
- Current README presents a financial research agent with specialist roles (equity, macro, quant and risk analysis), data/compute tools and evidence-marked responses.
- Source exports separate agent, engine, tools, evidence-store and session components.
- This is useful as a model for structured research reports and citations, not as a source of trade permission.
- It is currently dependent on model/data providers and may incur external API costs.
- Our AI/agent modules remain paused; no integration is proposed.

### Vibe-Trading
- The repository presents a multi-market research/backtesting workspace with many market-data sources, factor research, alpha libraries and paper/shadow trading workflows.
- Its API server has explicit security helpers, authentication dependencies, settings-write authorization, event-stream authorization, secret redaction, path validation and lifecycle-managed background services.
- The SKILL.md is a large feature catalogue, not proof that each advertised market connector has equal quality or availability.
- This is a useful candidate for a future, isolated research-only benchmark after the AI pause is lifted. No agent may directly authorize live orders.
- Do not use any provider keys, paid API, background research or agent runtime while the module remains paused.

## Cross-project conclusions

1. A central risk gateway is more reliable than duplicated strategy-local checks.
2. Persistent order reconciliation is essential; missing order lookup must not immediately be treated as terminal.
3. Drawdown stops, concentration caps, order-rate limits, stale-feed gates and emergency exits are distinct protections.
4. Backtests must model fees, slippage, queue position, latency, partial fills and technical rejections.
5. High-frequency raw events must be kept separate from sampled operational telemetry.
6. Exact decimal/tick/lot semantics must be preserved through data normalization, risk checks and audit.
7. Research assistants should return sourced evidence and uncertainty; they should never be trusted with execution authority.
8. No third-party source code should be copied until the exact license and intended distribution model are reviewed.


## 11. OctoBot — run-database pruning and crash-safe state snapshots

**Reviewed files:** IndependentBacktesting, MinimalDataImporter, db_databases_pruning, process_bot_state_dumper and trading_metadata at commit `55dbd2f48ae2613445cec85cf0efe4a01627bd3a`.

### Observed implementation

- IndependentBacktesting exposes an `enforce_total_databases_max_size_after_run` option, keeping run-database size enforcement explicit in the backtest lifecycle.
- `db_databases_pruning.py` checks a feature flag and a maximum total run-database size, explores the run database collection and prunes the oldest run databases when the limit is exceeded.
- `process_bot_state_dumper.py` periodically serializes a process/account snapshot including update time, next update time and process ID. It writes to a unique temporary file, then uses `os.replace` to atomically replace the previous state file. Failed writes attempt to remove the temporary file and leave the previous snapshot intact.
- `MinimalDataImporter` creates an in-memory cache of candle arrays by timeframe and symbol and uses explicit timestamp filters for reads. The inspected minimal importer holds its imported candle set in memory; that is a trade-off, not a general large-history streaming solution.
- `trading_metadata.py` combines several exchange managers and calculates summary profitability, win-rate and drawdown fields. The inspected aggregation uses averages across exchange-level values for some metrics.

### Engineering interpretation

Useful:
- explicit run-database size budgets and age-based pruning for disposable backtest/run history;
- crash-safe periodic state snapshot via temporary file + atomic replace;
- state snapshots with update time and PID, so stale snapshots can be detected;
- explicit data timestamp interval and time-range filters.

Cautions:
- only prune disposable run/backtest databases. Never use an oldest-database policy on authoritative fills, balances, fees, audit evidence or portfolio ledger.
- averaging individual exchange drawdowns is not mathematically equivalent to calculating drawdown from the combined portfolio equity curve. Recompute combined portfolio equity from aligned time series before reporting a global risk metric.
- a full in-memory candle cache may be unsuitable for long, high-resolution, multi-asset histories; bound it, partition it or stream it.
- OctoBot is GPL-3.0; this is a design reference unless a license review authorizes reuse.

## 12. Superalgos — visual trading workflow and social signal transport

**Reviewed files:** SingleMarketTradingBot, SingleMarketPortfolioBot, PortfolioManagerTradingBotsInterface, IncomingTradingSignals, OutgoingTradingSignals and Decentralized-Exchanges Wallets module at commit `9f0fb59edd4bae7afa08d06c366e0bcb48103aec`.

### Observed implementation

- The single-market trading and portfolio bot modules initialize a session, validate required upstream task nodes, initialize data/log path roots and run a process loop.
- The process loop publishes heartbeats, assigns a process timestamp and rotates the main-loop log module per loop.
- PortfolioManagerTradingBotsInterface defines a message boundary between portfolio management and managed trading bots, including check-in/check-out candle messages and event/formula confirmation.
- IncomingTradingSignals resolves referenced signal definitions, validates that references exist and gathers incoming signals against the current candle.
- OutgoingTradingSignals packages a signal with unique ID, timestamp, formula value, optional context, candle OHLC/time and signal-definition metadata before broadcasting it.
- The DEX Wallets module can create a wallet or import one from a mnemonic/private key using ethers.

### Security finding

OutgoingTradingSignals evaluates the configured signal-context formula using JavaScript `eval`. This is a code-execution boundary. It is not safe to run untrusted workspace content or third-party visual plugins without isolation and explicit trust controls.

The Wallets module handles private keys and mnemonics directly. That is not a pattern to copy into our current platform. No private-key import, seed phrase storage or signing service is authorized by this research; live signing and transaction broadcast remain disabled.

### Engineering interpretation

Potentially useful:
- a clear signal envelope with unique ID, source formula, candle context and timestamp;
- explicit portfolio-manager ↔ trading-bot check-in/check-out boundary;
- process heartbeat and loop-scoped logging.

Not suitable to copy without redesign:
- dynamic eval of workspace-provided code;
- in-process private key/mnemonic handling;
- any signal bus that can directly trigger an execution action without the platform's risk gateway and human authorization.

Superalgos has Apache-2.0 repository metadata, but all module dependencies and any included plugins/data have to be checked independently.

## Additional cross-project cautions

- A storage pruning policy must know the semantic class of the data. A maximum-size cap is reasonable for reproducible disposable run databases, but not for an authoritative transaction ledger.
- Atomic state snapshots protect against partial-file replacement; they are not a full backup. A snapshot needs checksum, schema/version, freshness and a separate restore test.
- Cross-venue aggregate risk must be calculated from combined, time-aligned equity/exposure data. Averaging per-venue drawdown percentages can hide concentration and correlation.
- Signal transport and wallet custody are separate trust domains. Signals may be portable; private keys must remain isolated from research, data and strategy processes.


## 13. Freqtrade — strategy contract, backtest safeguards and FreqAI

**Reviewed files:** IStrategy, Backtesting and IFreqaiModel at commit `98b7264b67284b0d5b50d6886e88d46528e5be31`.

### Strategy contract

The strategy interface makes key risk/behavior choices explicit:
- minimal ROI, stoploss, trailing-stop parameters and custom stoploss callbacks;
- maximum open trades and long/short capability;
- entry/exit order type and time-in-force;
- `process_only_new_candles` to avoid recalculating every candle when not needed;
- `startup_candle_count` for indicator warmup;
- position adjustment disabled by default and bounded by a configurable max adjustment count;
- data provider and wallet access are explicit strategy dependencies.

This is useful because strategy assumptions are declarative and can be validated before the strategy starts. Position adjustment should not be enabled without a separate exposure cap and test plan.

### Backtest contract

The backtesting class sets `dry_run = True`, builds per-pair tick-size data, stores strategy run IDs and result content, and contains paths for rejected signals, exited trades and analysis results. It also updates liquidation prices for leveraged modes.

Potential adaptation:
- make every strategy's warmup, order type, max positions, stop rules, adjustment policy and data dependencies visible in the registry;
- record rejected signals, not just filled trades;
- pin tick/lot rules over time;
- treat dry-run as a distinct runtime mode with explicit guardrails.

### FreqAI

IFreqaiModel wraps feature transforms/pipelines, model metadata, training queues, correlation dataframes, train/inference timing and model persistence. This is a useful offline research pattern, but model persistence and continual learning can create storage and reproducibility issues. For our project, AI remains paused; no FreqAI component or provider is being introduced.

## 14. RQAlpha — pre-trade price and cash validators

**Reviewed files:** PriceValidator and CashValidator at commit `4384c20ad791a2b72491eff3b8abfeefefb13b1f`.

Observed:
- PriceValidator checks limit orders against instrument limit-up and limit-down values before submission.
- CashValidator computes cash occupation from instrument, frozen price, quantity, position direction and trading date, then adds estimated transaction costs and compares against available cash.
- The validators return explicit rejection reasons instead of silently adjusting orders.
- The price validator rounds price limits to four decimal places and contains a TODO about moving rounding into the data source.

Interpretation:
- Pre-trade affordability should include estimated commissions/transaction costs and instrument-specific rules.
- Reject with a reason when the proposed order violates a price collar or capital limit.
- Do not copy the four-decimal rounding into crypto. Our instruments have venue-specific tick size and lot size, and exact decimal precision must be used.
- RQAlpha's custom commercial-use restriction remains binding; this is design analysis only.

## 15. vn.py — pluggable historical database boundary

**Reviewed file:** BaseDatabase at commit `799f1db7b46e9d71e1362927a0af9eab00c62ae4`.

Observed:
- The database layer is an abstract interface for saving/loading bars and ticks, deleting ranges and retrieving bar/tick overviews.
- A configured database driver is dynamically imported by name; if the driver is missing, the code falls back to a SQLite driver.
- Database timezone is explicit; incoming datetimes are converted to configured DB timezone and stored without timezone metadata.
- Load methods return Python lists of BarData/TickData for the requested time range.

Interpretation:
- A pluggable storage-driver boundary and data-overview APIs are useful.
- The fallback-to-SQLite behavior should be explicit in operational health so an unexpected driver failure does not silently change storage performance.
- Returning a full list can use large memory for high-resolution history; prefer paginated/streaming reads for long time ranges.
- Converting aware datetimes to naive database timestamps can create ambiguity unless the configured timezone and normalization contract are persisted with the dataset.

## New source links

- [Freqtrade strategy interface](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/strategy/interface.py)
- [Freqtrade backtesting](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/optimize/backtesting.py)
- [FreqAI model interface](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/freqai/freqai_interface.py)
- [RQAlpha price validator](https://github.com/ricequant/rqalpha/blob/4384c20ad791a2b72491eff3b8abfeefefb13b1f/rqalpha/mod/rqalpha_mod_sys_risk/validators/price_validator.py)
- [RQAlpha cash validator](https://github.com/ricequant/rqalpha/blob/4384c20ad791a2b72491eff3b8abfeefefb13b1f/rqalpha/mod/rqalpha_mod_sys_risk/validators/cash_validator.py)
- [vn.py database abstraction](https://github.com/vnpy/vnpy/blob/799f1db7b46e9d71e1362927a0af9eab00c62ae4/vnpy/trader/database.py)
