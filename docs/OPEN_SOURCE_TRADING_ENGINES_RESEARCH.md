# Open-source trading engines: architecture research

**Research date:** 2026-12-21  
**Scope:** Read-only study of public source code and official documentation. No third-party code copied or integrated. No live trading, API credentials, deployment, or infrastructure spend.

## Executive summary

The most useful references for this project are complementary rather than interchangeable:

1. **NautilusTrader** — strongest reference for a clean event-driven core: data engine, typed message bus, cache, execution engine, risk engine, portfolio state, and reconciliation. Particularly useful for separating market-data ingestion from strategy and execution.
2. **Hummingbot** — strongest practical reference for exchange connector structure, order-book tracking, user-stream tracking, throttling, order lifecycle, and reusable execution workflows such as grid, arbitrage, TWAP, and position executors.
3. **Freqtrade** — useful reference for strategy/data-provider separation, historical OHLCV management, dry-run, backtesting, strategy protections, and operator-facing controls.
4. **OctoBot** — useful reference for async producer-consumer messaging, plugin isolation, evaluators, external/social feeds, and modular backtesting. Its tentacle/plugin update mechanism deserves security scrutiny before any adoption.
5. **Jesse** — useful research/backtesting reference for candle-based strategy iteration, multi-timeframe routing, performance reports, and visual inspection.

**Recommendation:** study these systems as design references. Do not adopt a complete bot wholesale. The existing project has a different purpose: BTC accumulation with THORChain route/AMM execution economics, independent market-data provenance, strict capital protection, and paper-only operation. CEX order-management code is not automatically suitable for THORChain swaps.

## Comparative architecture

| Project | Core organization | Data collection and state | Strategy / analytics | Execution / risk concepts | Best study target |
|---|---|---|---|---|---|
| NautilusTrader | Event-driven kernel; message bus; ports-and-adapters; Python control plane with Rust-native core | Data clients feed a DataEngine; typed events are cached then published to subscribers; order books and market histories have dedicated state | Strategies/actors subscribe to typed events; common kernel across backtest, sandbox and live | ExecutionEngine, RiskEngine, Portfolio, order-state reconciliation and environment contexts | Component boundaries, deterministic events, risk boundary, reconciliation |
| Hummingbot | Modular strategy framework with exchange connectors and V2 scripts/controllers/executors | Connector owns order-book tracker, user-stream tracker, REST/WS interfaces, throttling and exchange-specific normalization | Scripts and controllers orchestrate reusable executors; market data provider exposes books and venue state | Client order tracker, in-flight order state, order lifecycle, position executor with stop-loss/take-profit/time/trailing barriers | Connector lifecycle, order state machine, reusable executors, market making |
| Freqtrade | Python bot with exchange abstraction, bot loop, strategy interface, RPC/UI | DataProvider provides live/historical candles, ticker and order-book information; CCXT/CCXT Pro integration and cached pair data | Strategy interface, indicators, informative timeframes, hyperopt/backtesting | Dry-run mode, stop-loss configuration, pair/global protections such as StoplossGuard and MaxDrawdown | Dry-run parity, historical data handling, protection rules, operator UX |
| OctoBot | Async modular packages and tentacle plugins | Async channels connect producers and consumers; exchange, evaluator and external-feed producers | Evaluators compose technical/social/external signals into a normalized signal tree; strategies/trading modes are extensions | Trading package owns exchange managers, orders, portfolio and trading modes; backtesting reuses evaluator/trading-mode logic | Async fan-out, plugin contracts, signal normalization, external data ingestion |
| Jesse | Python strategy/research framework | Candle services and pipelines; routed symbols/timeframes; historical candle import | Strategy classes, indicators, multi-timeframe research, optimization and reports | Simulated order/position handling for backtests and paper/live workflows | Research workflow, visual trade review, performance diagnostics |

## Findings by project

### 1. NautilusTrader

Official architecture documentation describes a kernel that owns the message bus, cache, portfolio, engines, trader and clock. Data adapters emit typed events; the DataEngine routes them; the cache is updated before subscribers receive quote/trade/bar events. Execution and risk are separate engines. Live execution includes reconciliation of venue reports and local order/position state.

Useful patterns for this project:
- Keep venue adapters thin: parse, validate, timestamp, normalize, and emit typed observations.
- Use explicit event contracts and stable identities instead of passing loosely structured dictionaries between subsystems.
- Separate market-data engine, signal/strategy engine, risk boundary, portfolio ledger and execution adapter.
- Treat exchange state as external truth that must be reconciled, not as a local assumption.
- Keep backtest, paper and live contexts explicit; shared strategy logic does not make live behavior identical to simulation.

Caution: the framework is much larger and more complex than this project's current needs. Rust/Python hybrid architecture should not be adopted merely for speed claims.

### 2. Hummingbot

Official connector documentation describes a connector as the exchange boundary. Connector implementations maintain an OrderBookTracker and UserStreamTracker; common base classes coordinate exchange metadata, fees, rate limits, in-flight orders and order updates. Strategy V2 separates Scripts, Controllers and Executors. A PositionExecutor can manage a position with stop-loss, take-profit, time-limit and trailing-stop barriers.

Useful patterns:
- Isolate exchange-specific behavior in adapters; keep strategy logic venue-neutral.
- Track public market data and private account/order updates as distinct streams with independent health.
- Model order lifecycle explicitly (created, submitted, open, partially filled, filled, cancelled, failed/unknown) and reconcile REST snapshots with stream updates.
- Build reusable execution workflows only after their lifecycle and cancellation semantics are tested.
- Treat rate limits and exchange metadata (precision, minimum size, fees) as first-class inputs.

Caution: market-making and cross-exchange arbitrage examples assume CEX order books, exchange accounts and order placement. They do not model THORChain pool depth, swap fees, slippage curves, outbound delay, chain finality, or transaction failure in the same way.

### 3. Freqtrade

The DataProvider offers a common strategy-facing interface for ticker, order-book and live/historical OHLCV data. Its exchange layer uses CCXT and CCXT Pro, with separate synchronous/asynchronous clients and optional WebSocket subscriptions for supported feeds. The framework includes dry-run and backtesting, while protections can lock a pair or the whole bot after stop-loss clusters, drawdown or poor performance.

Useful patterns:
- Strategies should request data through a stable provider interface, not call exchange APIs directly.
- Keep historical data loading/caching distinct from live collection.
- Make protection rules deterministic and testable in backtests (e.g. stop-loss streak guard, drawdown guard, cooldown).
- Keep operator controls, status reporting and emergency stop separate from strategy code.

Caution: candle-based backtests do not automatically model order-book queue position, partial fills, adverse selection, network latency or realistic AMM execution. A good dry-run implementation is not proof of profitability.

### 4. OctoBot

Its architecture uses typed asynchronous channels to connect exchange, evaluator, service-feed and interface producers. The framework is split into packages; strategies, evaluators, exchange connectors and trading modes are tentacle plugins. Evaluators normalize technical and external/social observations into a signal tree. Backtesting uses a synchronized/time-driven mode so the same evaluator/trading-mode logic can be exercised deterministically.

Useful patterns:
- Publish validated observations once and allow independent consumers to subscribe.
- Keep external feeds (news/social/on-chain) as separate producers with provenance, timestamps and quality metadata.
- Normalize raw inputs into typed evidence before signal aggregation.
- Define plugin contracts and compatibility rules instead of allowing strategy extensions to patch core internals.

Caution: third-party plugins and remote auto-updates expand the supply-chain attack surface. Plugin installation, import-time code, update origins, transitive dependencies and secret access would require strict review.

### 5. Jesse

Jesse emphasizes strategy research, multi-symbol/timeframe routing, historical candle import, backtesting, optimization, charts and trade-level diagnostics. Its reports include drawdown and risk-adjusted statistics, not just net profit.

Useful patterns:
- Preserve reproducible datasets and strategy parameters for every experiment.
- Review individual trade entries/exits on charts, not only aggregate performance.
- Compare a strategy against a benchmark and report drawdown, exposure and trade distribution.
- Use optimization as hypothesis generation, not as proof; guard against overfitting and data leakage.

Caution: candle-driven execution simulations are not sufficient for a strategy whose edge depends on deep order-book changes or THORChain route/liquidity dynamics.

## Cross-project design patterns worth adopting conceptually

1. **Typed data contracts:** normalized quote, trade, order-book, candle, venue-status and source-health observations with explicit event time, receive time, source identity and raw-payload hash.
2. **Independent stream health:** book, trades, account/order stream and REST reconciliation each need their own freshness and continuity status.
3. **Event-driven internal flow:** validated observations -> durable raw evidence -> derived features -> signal candidate -> risk decision -> paper intent -> simulated fill -> reconciliation.
4. **One authoritative owner per state:** one component owns each order book, paper ledger, signal state and risk authorization; consumers read or subscribe rather than mutate shared state.
5. **Explicit order state machine:** idempotent client IDs, partial-fill accounting, cancel/replace races, unknown outcomes and restart reconciliation.
6. **Risk before execution:** hard caps, stale-data veto, spread/depth/slippage limits, daily loss and drawdown guards, cooldown, kill switch and fail-closed behavior.
7. **Backtest/paper/live separation:** explicit environment modes and capability boundaries; no accidental path from a research strategy to live API calls.
8. **Reproducible research:** immutable source data, versions, configuration hashes, cost assumptions, benchmark, drawdown and complete experiment records.

## THORChain-specific gaps in generic CEX bots

CEX bot patterns cannot be transplanted directly to THORChain. The project needs to model:
- pool reserves and depth curves, not only a central limit order book;
- route selection and multi-hop path effects;
- swap, network, protocol and outbound costs;
- price impact and slippage under the actual trade size;
- pool state age and block/chain observations;
- transaction lifecycle, finality, failed/refunded swaps and delayed outbound settlement;
- BTC-denominated net result after every cost, not USD profit alone.

Therefore, the CEX bot study should primarily improve the project's architecture, telemetry, risk controls, research discipline and paper execution simulation. THORChain-specific pricing and execution semantics remain independently implemented and tested.

## Security and supply-chain review checklist

Before considering any third-party code:
- Verify official repository owner, license, release provenance, tags and commit history.
- Pin exact commit SHAs; do not install moving branches or unreviewed binaries.
- Inspect dependency manifests, lockfiles, install scripts, post-install hooks, Dockerfiles and CI workflows.
- Search for subprocess/shell execution, dynamic imports, eval/exec, remote code loading, obfuscated payloads and unexpected network destinations.
- Trace all secret/key reads and outbound network calls; reject any unnecessary wallet, withdrawal or transfer permissions.
- Review API-key permission recommendations; use read-only keys for market research and paper mode.
- Check logging for credentials, tokens, signed requests and private account data.
- Run static analysis, dependency vulnerability checks, tests and isolated container tests with no secrets and restricted network access.
- Keep a software bill of materials, license record, source URL, exact commit SHA, review notes and test evidence.
- Never merge a third-party component directly into the core without a threat review and explicit architecture decision.

## Proposed study sequence

1. NautilusTrader: architecture, cache, DataEngine, RiskEngine, ExecutionEngine and reconciliation.
2. Hummingbot: connector base, order-book tracker, user-stream tracker, in-flight order tracking and PositionExecutor.
3. Freqtrade: DataProvider, exchange abstraction, dry-run, protections and backtest assumptions.
4. OctoBot: async channels, evaluator chain, plugin lifecycle and backtesting synchronization.
5. Jesse: candle pipelines, multi-timeframe routing, backtest reports and trade-level visualization.

For each study, record: component responsibility, input/output contracts, state ownership, failure modes, retry/reconnect behavior, persistence model, test coverage, license and security findings. No source code is to be copied into the project unless a later, separate review approves a specific component.

## Primary sources and repositories

- Hummingbot source: https://github.com/hummingbot/hummingbot
- Hummingbot strategy docs: https://hummingbot.org/strategies/
- Hummingbot connector architecture: https://hummingbot.org/connectors/connectors/architecture/
- Freqtrade source: https://github.com/freqtrade/freqtrade
- Freqtrade DataProvider: https://github.com/freqtrade/freqtrade/blob/develop/freqtrade/data/dataprovider.py
- Freqtrade protections: https://www.freqtrade.io/en/stable/plugins/
- NautilusTrader source: https://github.com/nautechsystems/nautilus_trader
- NautilusTrader architecture: https://nautilustrader.io/docs/latest/concepts/architecture/
- NautilusTrader cache: https://nautilustrader.io/docs/latest/concepts/cache/
- OctoBot source: https://github.com/Drakkar-Software/OctoBot
- OctoBot architecture: https://oss.octobot.online/developers/architecture/overview
- Jesse source: https://github.com/jesse-ai/jesse
- Jesse backtesting: https://docs.jesse.trade/docs/backtest/

## Status and scope

This is an architecture research note, not a security audit or profitability assessment of the listed bots. Repository contents, licenses, dependencies and security posture change over time and must be rechecked at the exact commit before any adoption. No live trading code was enabled or added by this research.
