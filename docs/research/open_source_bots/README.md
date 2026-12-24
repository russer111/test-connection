# Open-source trading systems research library

**Status:** research-only reference library. No external bot, package, plugin, image or strategy has been installed or executed by this research task. No production code, runtime configuration, credentials, database schema or deployment was changed.

**Date:** 2026-12-24  
**Project:** THORCHAIN BTC ACCUMULATOR / multi-asset trading and analytics platform  
**Canonical branch:** `foundation/modular-bot`

## Purpose

Collect reusable, source-backed engineering and analytical practices from established open-source trading systems worldwide. The goal is not to clone a bot. We should adopt only ideas that improve correctness, capital protection, reproducibility, data quality, storage efficiency or operating cost, after comparing them with our existing implementation.

## Research notes

- [Global project catalogue and GitHub popularity snapshot](GLOBAL_PROJECT_CATALOG.md)
- [Source-code audit across bots, quant engines and research tools](SOURCE_CODE_AUDIT.md)
- [Layered risk protection patterns and emergency controls](RISK_PROTECTION_PATTERNS.md)
- [License, security and adoption gate](LICENSE_SECURITY_AND_ADOPTION.md)
- [Exchange data resilience and portfolio-risk tooling](DATA_AND_PORTFOLIO_RESEARCH.md)
- [Data storage, database lifecycle and retention](DATA_STORAGE_AND_DATABASES.md)
- [Market-data ingestion, order books and feed integrity](MARKET_DATA_PIPELINES.md)
- [Strategy analytics, backtesting and validation](ANALYTICS_AND_VALIDATION.md)
- [Adoption matrix and project-specific evaluation plan](ADOPTION_MATRIX.md)

## Reusable knowledge base

A structured, source-provenance-aware knowledge base and isolated original prototypes are being expanded on branch `research/knowledge-base-expansion`: [knowledge base index](knowledge_base/INDEX.md). This branch is intentionally separate from the canonical branch; no production adoption is implied.

## Projects and depth of review

The catalogue records a GitHub stars snapshot fetched 2026-12-24. Stars indicate attention, not safety or profitability.

| Project | Source / documentation inspected | Useful engineering areas |
|---|---|---|
| Freqtrade | ProtectionManager, StoplossGuard, MaxDrawdown, CooldownPeriod, DataProvider | entry locks, drawdown protection, data caching |
| Hummingbot | OrderBookTracker, ClientOrderTracker, ExecutorBase, PositionExecutor | feed metrics, lost-order handling, restart recovery, position lifecycle |
| NautilusTrader | RiskEngine, DataEngine book subscriptions, protection price, execution reports | pre-trade risk gateway, book ownership, exact-price checks, reconciliation |
| LEAN | portfolio drawdown and sector exposure models | portfolio stop, exposure concentration |
| vn.py | MainEngine and core market/order/position/account models | event-driven engine, gateway provenance, normalized events |
| WonderTrader | risk monitor, historical data reader, backtest MatchEngine | intraday/multi-day drawdown, versioned data blocks, replay/fill modeling |
| HFTBacktest | queue and latency models | conservative queue position, historical latency, fill probability |
| StockSharp | risk rules, P&L rule, order frequency, cacheable storage, exposure limit | rule taxonomy and cache invalidation; proprietary license, not open source |
| Qlib | data provider and backtest executor | calendar/cache, provider abstraction, TWAP/VWAP execution-quality indicators |
| vectorbt | Portfolio simulator | vectorized parameter sweeps and portfolio metrics; Commons Clause restriction |
| Backtrader | strategy memory buffer and simulated broker | bounded memory, commission/slippage/volume-fill models; stale project |
| QuantStats | statistics module | drawdown, benchmark pairing and portfolio reporting |
| FinRL | data processor and DRL model wrapper | research-only data pipeline and ML experiments |
| Jesse | candle research API | explicit date bounds, warmup and cache controls |
| QUANTAXIS | data structures and MongoDB adjustment-data query | market data objects and historical factor data; watch DataFrame materialization |
| Hikyuu | StockManager | scoped data loading and lifecycle patterns |
| RQAlpha | system risk module | pre-trade validators; commercial use restricted by custom terms |
| Vibe-Trading | API server security wiring and research skill spec | research-only workflows, auth boundaries and source breadth; AI paused |
| TradingAgents | README and engine exports | specialist research roles and evidence-oriented reports; not execution authority |
| OctoBot | IndependentBacktesting, MinimalDataImporter, DB pruning, process state dump, trading metadata | run-database budget, atomic state snapshot, data-cache and aggregation cautions |
| Superalgos | Trading bot loop, portfolio bot interface, incoming/outgoing signals, DEX wallet module | signal envelope and portfolio boundary; dynamic eval and private-key custody risks |
| EA31337 | README and MQL framework/account entry points | multi-timeframe forex advisor design; GPL and platform-specific |

See GLOBAL_PROJECT_CATALOG.md for repository popularity, license metadata, exact source links and pinned revisions. See SOURCE_CODE_AUDIT.md for observations and limitations.

## Project constraints that remain binding

- CEX venues are read-only market-data and analytics sources; no CEX execution.
- DEX discovery and execution remain separate from CEX market-data ingestion.
- THORChain BTC Accumulator remains one module; the wider platform is multi-asset and multi-currency.
- Live signing, broadcasting and execution remain disabled unless explicitly authorized later.
- No external engine may bypass the platform's own source-quality checks, risk gateway, audit journal or kill switch.
- No third-party code may be installed or executed before exact-version provenance, license, dependency, security, performance and isolation review.
- Preserve exact decimals and financial/audit precision. Reduced-precision floats may be considered only for disposable analytical feature matrices after measurement, never for balances, fills, fees, P&L or ledger records.
- Never delete evidence needed for audit, incident analysis, reproducibility or regulatory obligations merely to save disk space.
- AIH and AI Model Intelligence/Orchestration remain paused. Researching agent systems does not authorize API keys, provider calls, expenses, background agents or integration.

## Evidence standard

Each proposal must distinguish:
1. **Observed upstream practice** — supported by official documentation or source.
2. **Potential project benefit** — reasoned but not yet measured locally.
3. **Adoption decision** — adopt, prototype, defer or reject.
4. **Validation required** — tests, benchmark, before/after storage measurement and failure cases.

A feature is not considered adopted because it appears in this folder. It becomes adopted only after a separate implementation decision, code review, CI, measured results and verified backup.

## Primary sources

- Freqtrade data download: https://www.freqtrade.io/en/latest/data-download/
- Freqtrade configuration: https://www.freqtrade.io/en/stable/configuration/
- Freqtrade lookahead analysis: https://www.freqtrade.io/en/2026.7/lookahead-analysis/
- Freqtrade recursive analysis: https://www.freqtrade.io/en/stable/recursive-analysis/
- Freqtrade backtesting: https://www.freqtrade.io/en/latest/backtesting/
- Hummingbot connector architecture: https://hummingbot.org/connectors/connectors/architecture/
- Hummingbot market-data collector: https://hummingbot.org/client/global-configs/data-collector/
- NautilusTrader data catalog: https://nautilustrader.io/docs/latest/concepts/data/catalog/
- NautilusTrader streaming Parquet writer: https://nautilustrader.io/docs/latest/how_to/stream_parquet_catalog/
- Jesse candle research: https://docs.jesse.trade/docs/research/candles
- Jesse backtesting: https://docs.jesse.trade/docs/backtest/
- OctoBot backtesting package: https://oss.octobot.online/developers/packages/backtesting

## Next research passes

1. Inspect upstream tests and additional modules at pinned commits/releases, especially deeper connector/reconciliation and OctoBot/Superalgos implementations.
2. Compare our schema, ingestion pipeline, L2 evidence, paper history, risk checks and CI artifacts against the patterns.
3. Benchmark representative data before selecting a format or retention rule.
4. Produce a separate implementation proposal with explicit risks and rollback plan.
5. Verify independent backup coverage for this new research material and all relevant project branches.
