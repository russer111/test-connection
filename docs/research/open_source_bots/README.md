# Open-source trading systems research library

**Status:** research-only reference library. No external bot, package, plugin, image or strategy has been installed or executed by this research task. No production code, runtime configuration, credentials, database schema or deployment was changed.

**Date:** 2026-12-24  
**Project:** THORCHAIN BTC ACCUMULATOR / multi-asset trading and analytics platform  
**Canonical branch:** `foundation/modular-bot`

## Purpose

Collect reusable, source-backed engineering and analytical practices from established open-source trading systems. The goal is not to clone a bot. We should adopt only ideas that improve correctness, capital protection, reproducibility, data quality, storage efficiency or operating cost, after comparing them with our existing implementation.

## Research notes

- [Data storage, database lifecycle and retention](DATA_STORAGE_AND_DATABASES.md)
- [Market-data ingestion, order books and feed integrity](MARKET_DATA_PIPELINES.md)
- [Strategy analytics, backtesting and validation](ANALYTICS_AND_VALIDATION.md)
- [Adoption matrix and project-specific evaluation plan](ADOPTION_MATRIX.md)

## Projects reviewed

| Project | Relevant strengths | Research status |
|---|---|---|
| Freqtrade | OHLCV/trade history formats, incremental downloads, backtesting, lookahead and recursive-indicator analysis, dry-run | Official docs reviewed |
| Hummingbot | Connector architecture, order-book tracker, snapshot/diff sequencing, market-data collection, modular venue connectors | Official docs and source entry points reviewed |
| NautilusTrader | Parquet data catalog, Arrow schemas, streaming writer, deterministic event-driven research/backtest architecture | Official docs reviewed |
| Jesse | Candle research API, canonical 1m candles, backtest result analysis and robustness/statistical validation | Official docs reviewed |
| OctoBot | Same channel infrastructure for live and replay, SQLite historical datasets, atomic collection files, chronological caches | Official developer docs reviewed |
| CCXT | Unified exchange API abstraction; not a strategy engine | Existing project evaluation retained; deeper source review pending |

## Project constraints that remain binding

- CEX venues are read-only market-data and analytics sources; no CEX execution.
- DEX discovery and execution remain separate from CEX market-data ingestion.
- THORChain BTC Accumulator remains one module; the wider platform is multi-asset and multi-currency.
- Live signing, broadcasting and execution remain disabled unless explicitly authorized later.
- No external engine may bypass the platform's own source-quality checks, risk gateway, audit journal or kill switch.
- No third-party code may be installed or executed before exact-version provenance, license, dependency, security, performance and isolation review.
- Preserve exact decimals and financial/audit precision. Reduced-precision floats may be considered only for disposable analytical feature matrices after measurement, never for balances, fills, fees, P&L or ledger records.
- Never delete evidence needed for audit, incident analysis, reproducibility or regulatory obligations merely to save disk space.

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

1. Inspect upstream implementation and tests at pinned commits/releases, not just documentation.
2. Compare our schema, ingestion pipeline, L2 evidence, paper history and CI artifacts against the patterns.
3. Benchmark representative data before selecting a format or retention rule.
4. Produce a separate implementation proposal with explicit risks and rollback plan.
