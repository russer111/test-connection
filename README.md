# Modular Crypto Research & Trading Bot

An extensible Python platform for market monitoring, research and (initially) paper trading. The first strategy family is THORChain BTC accumulation; later modules can add volatility scanning, scalping, arbitrage and DEX liquidity management without coupling them to execution.

## Safety-first defaults
- Paper trading / read-only market data only. No live order execution is implemented.
- Public market data only; no exchange credentials are required.
- Every strategy emits a proposal. A central deterministic risk gate decides whether it may be simulated.
- AI may summarize evidence, but cannot authorize transactions or override risk limits.
- Secrets belong in environment variables, never in Git.

## Planned modules
1. Market data adapters: THORNode/Midgard, exchange WebSockets/REST, DEX and on-chain data.
2. Normalization and historical store: common instruments, timestamps, OHLCV, order books, pool depth, fees and provenance.
3. Opportunity scanners: BTC accumulation, volatility/range expansion, cross-venue divergence, DEX LP discovery and position analytics.
4. Intelligence layer: versioned fundamental knowledge base, historical event/pattern research, chart analytics, continuous news ingestion, source confidence and portal/Telegram event feed.
5. Risk engine: exposure, liquidity, spread, slippage, loss limits, stale/conflicting data circuit breakers, scoped/global pause and kill switch.
6. Paper broker and ledger: simulated fills, fees, balances and P&L.
7. API and portal: market overview, research pages, interactive charts, news/event feed, portfolio risk cockpit, LP intelligence and audit trail.
8. Research validation: historical replay, event studies, walk-forward tests and live dry-run comparison.

## Documentation
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [DEX LP research and management](docs/LP_RESEARCH_AND_MANAGEMENT.md)
- [Intelligence, historical research and capital protection](docs/ANALYTICS_INTELLIGENCE_AND_CAPITAL_PROTECTION.md)
- [Deterministic capital protection engine](docs/CAPITAL_PROTECTION_ENGINE.md)
- [Multi-source crypto news intelligence](docs/NEWS_INTELLIGENCE_PIPELINE.md)
- [Mandatory change preservation and backup policy](docs/BACKUP_AND_CHANGE_POLICY.md)
- [Commercialisation and monetisation strategy](docs/COMMERCIALISATION_STRATEGY.md)
- [Portal product master plan: concept, modules, architecture, phases, monetisation and promotion](docs/PORTAL_PRODUCT_MASTER_PLAN.md)
- [Market data ingestion and storage](docs/MARKET_DATA_AND_STORAGE.md)
- [Sequence-synchronised order book, depth resilience and exit-cost analytics](docs/SEQUENCE_SYNCHRONISED_ORDER_BOOK.md)
- [Reliability engineering and operations gates](docs/RELIABILITY_ENGINEERING_AND_OPERATIONS.md)
- [Disaster recovery and encrypted database backups](docs/DISASTER_RECOVERY_RUNBOOK.md)
- [Watchdog and operational alerts](docs/OPERATIONS_WATCHDOG.md)
- [Portable chat transcript](docs/CHAT_TRANSCRIPT.md)
- [Chat archive and recovery guide](docs/CHAT_ARCHIVE_AND_RECOVERY.md)

## Quick start
Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
python -m bot
```

The starter validates configuration and starts a safe paper-mode process. For local API development use `pip install -e ".[api,dev]"` then `uvicorn bot.api:app --host 0.0.0.0 --port 8000`. Open `/` for the dashboard. The API exposes `/v1/news/latest` for stored, provenance-labelled feed items, `/v1/market/assets` for the CoinGecko top-100 market catalogue, and `/v1/market/search` for catalogue search with quote resolution and DEX Screener pair search for long-tail on-chain tokens. When Telegram credentials are configured, high-priority stories are grouped by headline fingerprint and sent once; successful delivery is persisted so failed sends can be retried. The background collector also maintains sequence-synchronised Binance Spot diff-depth local books for BTCUSDT and RUNEUSDT by default (configure `ORDERBOOK_SYMBOLS`), using REST snapshot bridging and update-ID continuity checks; any sequence gap discards and rebuilds the book. It also collects Binance Spot aggregate trades for BTCUSDT, ETHUSDT and RUNEUSDT by default (configure `TRADE_FLOW_SYMBOLS`), persists them in bounded batches, and tracks quote-volume CVD with explicit coverage/discontinuity metadata; the trade feed is public and read-only. It stores 15-second depth/spread samples for 30 days, exposes `/v1/market/orderbook/{symbol}` and `/v1/market/orderbook/{symbol}/history`, and flags provisional depth collapses and vanished visible walls for review. The protection snapshot requires a fresh synchronized BTC book; no live trading is enabled. The API exposes `/v1/protection/inputs` and `/v1/protection/events` for versioned fail-closed input coverage and persisted audit history; it never authorizes new risk or execution. It calculates BTC five-minute move/realized volatility from six closed 1-minute candles and THORChain pool USD-liquidity change from two observations when fresh history is available; gaps or insufficient history remain blocking. The monitor also tracks configured USD stablecoin prices from DeFiLlama; a provisional 0.5% deviation triggers review, while reserve/redemption attestation remains missing. Portfolio exposure/NAV and stablecoin reserve/redemption attestation remain missing. Recent high-priority news from configured RSS/Atom feeds is now a review gate, not a verified or exhaustive incident feed. The BTC pool-vs-Binance price check is a consistency proxy, not a complete oracle feed. The API also exposes `/health` (liveness), `/ready` (database/schema readiness), `/v1/thorchain/pools`, `/v1/thorchain/pools/{pool}/history`, and `/v1/market/btc/candles`. BTC candles are fetched from Binance public market-data endpoints; THORChain pool snapshots and historical depth buckets come from Midgard. Both are persisted. SQLite is the local default; PostgreSQL is supported with `DATABASE_URL`. To seed up to one year of daily BTC and BTC.BTC pool history after deployment, run `docker compose run --rm --entrypoint python collector -m bot.backfill` (set `HISTORY_BACKFILL_DAYS` in `.env`, 1–365). The backfill is idempotent and read-only. To enable read-only NAV monitoring, copy `config/portfolio.example.yaml` to the ignored local file `config/portfolio.yaml`, add only asset quantities and supported quote references, and set `PORTFOLIO_CONFIG_PATH`. For Binance-priced assets, add their symbols to `PORTFOLIO_BINANCE_SYMBOLS` (default `BTCUSDT`). NAV is withheld if any configured position lacks a fresh quote; no wallet key or seed phrase is used. Public API/dashboard responses redact quantities and total NAV until authenticated user-specific access is implemented, showing coverage status only. For a persistent multi-container setup, copy `.env.example` to `.env`, set a long URL-safe `POSTGRES_PASSWORD`, optionally configure `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, then run `docker compose up --build -d`. This starts PostgreSQL, the portal API, a background collector (default interval 60 seconds) and an independent watchdog process (default interval 30 seconds). The watchdog checks API/database readiness and collector heartbeat; Telegram alerts are enabled only when both Telegram values are configured. Never commit `.env` or production credentials. News, LP analytics and the full risk engine are not connected yet. Market adapters, intelligence services and strategy implementations are added incrementally.

## Status
Architecture scaffold plus a mobile-responsive portal dashboard, read-only FastAPI endpoints, Binance BTC candle provider, Midgard pool history provider, SQLAlchemy persistence (SQLite locally / PostgreSQL supported), Dockerfile, Docker Compose API/collector/watchdog/PostgreSQL stack, and GitHub Actions validation.

The background collector polls recent BTC 1-minute candles and available THORChain pools (default 60 seconds), and ingests seven RSS/Atom sources every 5 minutes. The dashboard displays BTC daily closes (not a live tick) and THORChain pool data. API history endpoints persist observations and expose cached BTC data with an explicit stale flag when appropriate. The watchdog is a separate process in the same Compose deployment: it detects failed readiness, degraded storage, missing/stale collector heartbeats and stale/missing BTC or THORChain observations, deduplicates repeated fault notifications and sends a recovery message after resolution. It cannot alert if the entire host/network is down; production should add monitoring from a genuinely separate provider/host.

Verified GitHub Actions:
- Run `50063829953`: 15 tests passed (1 warning), PostgreSQL 16 persistence integration passed, Ruff passed, Docker image built.
- Run `50070634559`: 20 tests passed (1 warning), Ruff and shell syntax passed, encrypted backup/restore passed, Compose config and full API/collector startup smoke tests passed.
- Run `50071328201`: documentation-only workflow completed successfully.

This is CI evidence, not proof of production availability. Alembic migrations, database-aware readiness, collector heartbeat, provider retries and BTC freshness/gap reporting are integrated. CI has passed an age-encrypted PostgreSQL backup and isolated restore using a local rclone destination; a real cloud remote and production restore drill remain outstanding. Watchdog and deterministic capital-protection modules passed run `50073773610` (44 tests). News ingestion, portal feed, grouped Telegram alerts, delivery-state migration and Compose integration passed run `50076320246`: 61 tests passed. Latest full run `50076636600`: **63 tests passed (1 warning)**, Ruff, JavaScript syntax, encrypted backup/restore, Compose configuration and full Compose startup smoke-test all passed, including watchdog alert retry behavior. Provider failover, real deployed-provider connectivity, cross-publisher news clustering/NLP, cross-publisher news clustering/NLP, LP analytics and integration/calibration of the deterministic risk engine remain unfinished. The first RSS/Atom ingestion, persistence and news API milestone is implemented. No APK or production deployment is claimed. This is not a profitable strategy or a production trading system. Never add wallet seed phrases or withdrawal-enabled API keys.


### Read-only trade-flow API

- `GET /v1/market/trade-flow/{symbol}?window_seconds=300&limit=5000` returns aggressor-side quote volume, quote CVD, sample ID-gap coverage, event freshness, collector heartbeat, and a separately qualified order-book context.
- `GET /v1/market/trades/{symbol}?window_seconds=300&limit=500` returns bounded chronological normalized public trades.
- CVD is descriptive, not a trade signal. `contiguous_in_sample` means only that no ID gap was detected within the returned sample; it does not prove complete exchange coverage. Responses are no-store and never authorize execution.

- Read-only historical flow/liquidity analytics: `GET /v1/market/flow-analytics/{symbol}?window_seconds=3600` aggregates one-minute buy/sell aggressor volume, CVD, trade-size and descriptive price-change metrics, with point-in-time-aligned sampled order-book context and explicit coverage/freshness flags. It does not infer proven manipulation or execute trades.
