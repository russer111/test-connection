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
- [DEX Scalping Lab — deferred DEX-only spot scalping module and safety blueprint](docs/DEX_SCALPING_LAB_BLUEPRINT.md)
 - [Verified project status audit and next steps (updated 2026-12-19)](docs/PROJECT_STATUS_AUDIT_2026-12-19.md)
- [Read-only DEMO integration audit (2026-12-19)](docs/DEMO_RUNTIME_INTEGRATION_AUDIT_2026-12-19.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [DEX LP research and management](docs/LP_RESEARCH_AND_MANAGEMENT.md)
- [Intelligence, historical research and capital protection](docs/ANALYTICS_INTELLIGENCE_AND_CAPITAL_PROTECTION.md)
- [Deterministic capital protection engine](docs/CAPITAL_PROTECTION_ENGINE.md)
- [Multi-source crypto news intelligence](docs/NEWS_INTELLIGENCE_PIPELINE.md)
- [Mandatory change preservation and backup policy](docs/BACKUP_AND_CHANGE_POLICY.md)
- [Cloudflare R2 encrypted source backup and recovery](docs/CLOUDFLARE_R2_SOURCE_BACKUP.md)
- [Commercialisation and monetisation strategy](docs/COMMERCIALISATION_STRATEGY.md)
- [Portal product master plan: concept, modules, architecture, phases, monetisation and promotion](docs/PORTAL_PRODUCT_MASTER_PLAN.md)
- [THOR AI HUB: specialist assistants, freemium access, security, architecture and delivery gates](docs/AI_HUB_ARCHITECTURE.md)
- [THOR AI HUB implementation notes: orchestration, durable usage ledger, OpenAI Responses adapter foundation and validation](docs/AI_HUB_IMPLEMENTATION_NOTES.md)
- [THOR AI HUB identity, customer authentication and tenant isolation design](docs/AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md)
- [Market data ingestion and storage](docs/MARKET_DATA_AND_STORAGE.md)
- [Independent market-data sources and market-integrity architecture (2026-12-20)](docs/INDEPENDENT_MARKET_DATA_AND_INTEGRITY.md)
- [Research data and evidence ledger (spot-only, append-only foundation)](docs/RESEARCH_DATA_AND_EVIDENCE_LEDGER.md)
- [Open-source market terminals and charting architecture audit (2026-12-19)](docs/OPEN_SOURCE_MARKET_TERMINALS_AUDIT_2026-12-19.md)
- [Deep source-code review: feed, candles, order flow and chart terminals (2026-12-19)](docs/DEEP_SOURCE_CODE_REVIEW_2026-12-19.md)
- [Sequence-synchronised order book, depth resilience and exit-cost analytics](docs/SEQUENCE_SYNCHRONISED_ORDER_BOOK.md)
- [Reliability engineering and operations gates](docs/RELIABILITY_ENGINEERING_AND_OPERATIONS.md)
- [Disaster recovery and encrypted database backups](docs/DISASTER_RECOVERY_RUNBOOK.md)
- [Watchdog and operational alerts](docs/OPERATIONS_WATCHDOG.md)
- [Portable chat transcript](docs/CHAT_TRANSCRIPT.md)
- [Chat archive and recovery guide](docs/CHAT_ARCHIVE_AND_RECOVERY.md)

## Isolated persistent DEMO runtime

A separate Compose file provisions only a dedicated PostgreSQL database, migrations and API. It uses its own named volume (`thorchain-demo-postgres`), binds the API to localhost only, and does not start the general market collectors. The Paper Observer remains disabled by default. This is infrastructure scaffolding; it does not create an ACTIVE virtual portfolio or prove that the external feed is running.

```bash
cp .env.demo.example .env.demo
# Edit .env.demo and replace both placeholder secrets.
docker compose --env-file .env.demo -p thorchain-demo -f docker-compose.demo.yml config --quiet
docker compose --env-file .env.demo -p thorchain-demo -f docker-compose.demo.yml up -d --build
```

CI #1040 verified the main Compose stack; the dedicated DEMO topology is now separately validated and smoke-tested in CI as its own database/API stack. This does not deploy it to an external host. Keep `PAPER_OBSERVER_ENABLED=false` until an explicitly named ACTIVE paper portfolio exists and the exact asset-to-CoinGecko-ID mapping has been verified. Do not reuse the standard Compose database or volume for DEMO. Stop the runtime without deleting its persistent database using `docker compose --env-file .env.demo -p thorchain-demo -f docker-compose.demo.yml down`; do not use `down -v` unless intentionally destroying DEMO data.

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


## Verified status (2026-12-18)

The current working branch is `foundation/modular-bot`. Latest verified code commit: `782b7ada557df121aaf4d4a1414150870a84beff` (CI #1062, run `50368446888`). The full workflow passed: SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Docker Compose validation, isolated DEMO smoke test, and full Compose build/start smoke test. One upstream Starlette/httpx deprecation warning remains non-blocking.

Implemented areas include read-only market providers and collection, THORChain/BTC history, Binance synchronized order-book and trade-flow analytics, news ingestion and durable Telegram notification delivery, read-only Hyperliquid account-family and reconciliation research, API/portal, PostgreSQL migrations, paper accounting primitives, independent journal reconciliation, and fail-closed risk components.

Important limits:
- No Freqtrade or Hummingbot engine has been installed or run in this repository.
- A deterministic strategy-to-paper controller now runs the adapter, persisted risk decision, guarded PaperBroker and ledger. It independently reconciles the complete paper event journal against stored cash and positions before allowing a new simulated entry; discrepancies fail closed. The controller remains simulation-only and does not provide production-grade strategy automation.
- Portfolio-wide capital protection remains incomplete because key portfolio, LP, derivatives, oracle and stablecoin reserve inputs are missing or unvalidated.
- A durable Paper Trading observation runner now records run identity, append-only observation cycles, explicit mark source/venue/symbol/timestamp provenance, complete or blocked valuations, and run-level drawdown/return statistics. It resumes persisted RUNNING runs after restart and records provider exception types without storing exception messages.
- CI #1009 completed successfully on 2026-12-18: 532 tests passed, Ruff passed, encrypted PostgreSQL backup/isolated restore passed, Docker Compose validation and build/start smoke tests passed. One upstream Starlette/httpx deprecation warning remains non-blocking.
- A supervised, opt-in CoinGecko-backed Paper Observer adapter now maps explicitly configured provider IDs to every open paper position and rejects stale/partial/mismatched quotes. It is disabled by default; enabling it requires a named strategy, durable run ID and explicit asset mapping. This is still public read-only data, not an independently authenticated source or a long-duration soak result.
- The Binance Spot aggregate-trade collector now resumes sequence checks from the last persisted aggregate ID. A restart gap or in-process discontinuity moves its heartbeat to `degraded`; an unbaselined new stream remains `warming_up` until continuity is confirmed. CI #1048 covers this with deterministic fixtures; it is not evidence of a live Binance session or long-duration soak.
- Binance kline parsing now validates timestamp types/alignment and interval close boundaries, strict ordering/uniqueness, OHLC relationships, and finite nonnegative volume/trade-count fields. Candle continuity analysis reports gaps and rejects overlap/out-of-order sequences; the collector marks gapped candle coverage `degraded`. CI #1050 passed the full test, lint, backup/restore, Compose, and isolated DEMO smoke workflow. These are deterministic automated checks, not a live feed soak.
- No live order execution is implemented or authorized. Long-duration runtime evidence, strategy profitability evidence, real provider integration, and full portfolio-wide capital protection remain outstanding.
- An independent off-site Git mirror/archive has not yet been connected and verified.

The working branch and `main` have diverged. Do not merge or rebase blindly; preserve the differing chat transcript histories and reconcile the branch-only commits deliberately. See the [full verified audit and priority plan](docs/PROJECT_STATUS_AUDIT_2026-12-18.md).

This is repository and CI status, not proof of production availability or profitable strategy performance.


### End-to-end Paper Observer verification

- CI run #1013 passed with 533 tests across SQLite/PostgreSQL, Ruff, encrypted backup/isolated restore, Docker Compose validation and Docker build/start smoke checks.
- Added deterministic end-to-end coverage: risk-gated virtual BTC position -> CoinGecko-shaped read-only mark adapter -> durable Paper Observer cycle -> immutable equity snapshot -> close/reopen SQLite database -> recovered run and equity history.
- The integration test uses a disposable SQLite database and deterministic quote fixture. It does not call the live CoinGecko API and is not a long-duration deployed soak.
- Live execution remains disabled. Persistent runtime soak, portfolio-wide capital-protection completion, and independent off-site Git backup remain outstanding.


### Paper Observer operational telemetry (in progress)

- Added database-limited recent observation retrieval (default 50, maximum 200) while retaining full-run completion counts and equity/drawdown aggregates.
- Authenticated observer status now reports scheduler heartbeat health (awaiting_first_cycle, healthy, late, or stopped), configured interval, latest complete-cycle quote freshness, mark count/age, and recent blocked-cycle reasons.
- Automated tests cover bounded history, heartbeat state, fresh quote telemetry, and the admin API's read-only/authenticated behavior. This telemetry was subsequently validated by CI #1032 together with the atomic rollback regression test.
- This is telemetry implementation only. No persistent DEMO observer has been enabled; no long-duration soak or live provider session has been performed. Real execution remains disabled.


### Paper Observer telemetry CI verification

- CI run #1028 (`50332679493`) completed successfully for commit `99fbdcf533c8dac1e97377d029e3118266c99ee9`.
- SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted PostgreSQL backup with isolated restore, Docker Compose validation, and Docker build/start smoke checks all passed.
- This verifies the telemetry code and CI environment only. No persistent DEMO observer or long-duration soak has been started; live execution remains disabled.


### Paper Observer atomic rollback regression — CI #1032

- Added a failure-injection test for an exception while inserting the immutable equity snapshot. It verifies the observation, blocked-count update, and equity snapshot are rolled back together.
- CI run #1032 (`50334250849`) passed for commit `86ad973487726ee7a2e34533837836b5f1064b92`. The complete workflow passed: SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted PostgreSQL backup with isolated restore, Docker Compose validation, and Docker build/start smoke checks.
- This is automated validation only. It does not establish a persistent DEMO soak, live provider reliability, strategy profitability, or production readiness. Live execution remains disabled.
- Next engineering gate: prepare an isolated persistent DEMO runtime and named ACTIVE virtual portfolio, then perform controlled restart, data-gap, stale-feed, and database-failure soak tests. Do not enable the observer until that environment is explicitly configured and verified.


### Paper Observer streamed equity history — CI #1036

- Replaced full ORM-object materialization of historical equity snapshots with streamed scalar reads. Full-history period return and maximum drawdown remain calculated while memory use is bounded; recent observation retrieval remains separately bounded.
- Added `test_observer_streams_full_equity_history_for_metrics_beyond_recent_window` to verify that metrics include the full equity history even when the displayed recent-observation window is shorter.
- CI #1036 (`50337750492`) passed for commit `6922fe52289c9b06d040fbc7ce0a9eba8345bc6b`. The complete workflow passed SQLite/PostgreSQL tests, lint, shell and portal JavaScript syntax, encrypted backup with isolated restore, Docker Compose validation, and Docker build/start smoke checks.
- Verification boundary remains unchanged: no persistent DEMO soak, live provider session, profitability result, or production readiness is established. Observer remains disabled by default; live execution remains disabled.


### Paper Observer Docker Compose wiring — CI #1038

- Fixed the API service environment in `docker-compose.yml` to explicitly forward all six `PAPER_OBSERVER_*` settings from the deployment environment. The observer remains disabled by default (`false`); asset mapping defaults to an empty value and must be explicitly supplied when enabling.
- Added a YAML-based regression test that parses the Compose file and verifies each observer setting is forwarded with its intended default/interpolation expression.
- CI #1038 (`50339328560`) passed for commit `26470761d569c84bc5c745a7f360829001f11c75`: SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup with isolated restore, Docker Compose validation, and Docker build/start smoke checks all passed.
- This closes the configuration-wiring blocker only. No persistent DEMO observer has been enabled; no long-duration soak, live-feed reliability, profitability, or production readiness is established. Live execution remains disabled.
- Next gate: prepare an isolated persistent DEMO database/runtime and explicitly named ACTIVE virtual portfolio, then conduct controlled restart, data-gap, stale-feed, provider-failure, and database-failure soak tests. Independent off-site Git backup and complete portfolio-wide capital protection remain outstanding.


### Persistent Railway DEMO deployment — 2026-12-18

- Provisioned the isolated `development` environment in Railway project `THORCHAIN BTC ACCUMULATOR` (Amsterdam region): PostgreSQL 18 service with a persistent attached volume, plus the API service sourced from `foundation/modular-bot` at commit `8b6e3ac74af6093d338771f68a84e11d403e762d`.
- Both Railway deployments reached terminal `SUCCESS`; Railway reports one running replica for PostgreSQL and one for API, with no current warnings or failed deployments.
- API startup ran Alembic migrations through `0023_durable_paper_runs`, logged application startup completion, and started Uvicorn. Railway reports API `Online` with `/ready` configured as the healthcheck.
- `PAPER_OBSERVER_ENABLED=false`. No strategy/run/asset mapping was configured, no ACTIVE virtual portfolio was provisioned, and no market-data soak or trading execution has started.
- No public Railway domain was created; the API has no public URL at this stage. This keeps the new service unexposed while the deployment is validated.
- Boundaries: this is a running DEMO infrastructure deployment, not proof of feed ingestion, observer operation, profitability, or production readiness. Automated backups for this new persistent DEMO database and independent off-site Git backup still need a separately verified plan.


### Binance candle data-quality hardening — CI #1050

- Code commit: `7575f57e325200d6dcf3ea8be321ca1fc01d1f90`.
- The Binance kline parser validates integer-like nonnegative open/close timestamps, interval alignment (including daily, weekly and monthly boundaries), exact close-time boundary, strict chronological ordering and unique open times.
- OHLC values must be positive and internally consistent (`high`/`low` contain the open and close); base/quote volume must be finite and nonnegative; trade count must be a nonnegative integer.
- Added candle continuity analysis: gaps are reported as incomplete coverage, while overlap/out-of-order data is rejected. The collector records gapped candle coverage as `degraded` with a symbol-specific gap count.
- CI #1050 (run ID `50362307845`) completed successfully: SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, main and isolated DEMO Compose validation, isolated DEMO build/smoke test, and full Compose build/start smoke test.
- Verification boundary: no live Binance feed soak or production market ingestion was performed. The current continuity analyzer must still be checked against persisted candles across fetch-batch boundaries before relying on it for long-running gap detection. Railway collectors remain off, Paper Observer remains disabled, and real-money execution remains disabled.


### Latest candle continuity verification — CI #1054

The collector now checks candle continuity both within each Binance fetch batch and across the boundary with the latest persisted candle. It accepts valid overlapping windows, detects boundary gaps, and rejects fetched batches older than persisted data. Regression coverage includes SQLite naive-UTC timestamps. Code commit `c0d09e37b8d1467bb310598b387156aeac89760`; CI #1054 passed in full. This remains deterministic CI validation, not a live-feed soak. No Railway collector or Paper Observer was enabled; live execution remains disabled.


### Aggregate-trade heartbeat freshness — CI #1057

- Code commits: `4cd7550d9c8246ad0ce619be70150811007a23f3` and test-fixture follow-up `40ad0d5f1b2090c9cf316b31dd9e09cffbbb4d08`.
- The trade-flow API now separates last-trade freshness from overall feed freshness. A fresh trade cannot mask a missing, stale, degraded, starting, or otherwise unhealthy collector heartbeat; heartbeat age and trade freshness are exposed separately. Naive SQLite heartbeat timestamps are normalized as UTC.
- Regression tests cover degraded heartbeat with a fresh trade and stale heartbeat with a fresh trade. The existing healthy-path fixture now supplies an actual heartbeat timestamp.
- CI #1057 (run ID `50365673527`) completed with SUCCESS for commit `40ad0d5f1b2090c9cf316b31dd9e09cffbbb4d08`.
- Verification boundary: automated CI only. No live Binance feed soak, Railway collector, Paper Observer, or real-money execution was started.

Next gate: inspect cross-stream temporal alignment and propagation of stale/degraded status across candles, aggregate trades, and synchronized order-book samples. Keep exchange event time distinct from local receive/sample time.


### Exchange-time alignment of order-book context — CI #1060

- Flow/liquidity analytics now joins sampled L2 order-book context to aggregate trades using Binance's exchange depth-event timestamp (`last_exchange_event_time_ms`), not the local sample-capture timestamp. Local `observed_at` remains available as separate provenance.
- A sample is not joined when its exchange event timestamp is missing, invalid, future-dated, or after the trade bucket end. The response exposes `exchange_event_time` and `alignment_basis` for eligible context.
- Bumped the analytics algorithm identifier to `flow-liquidity-v2` so persisted/reported results distinguish the changed time-alignment semantics.
- Added regression tests for local/exchange clock ordering differences, post-bucket exchange events, and missing exchange timestamps.
- Code commit: `5eb4443755027915339a11aadfdff75bbf67e639`. CI #1060 (run ID `50367312022`) passed: 567 tests, lint, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- The first CI attempt #1059 exposed two fixtures that lacked exchange event timestamps; the fixtures were corrected without weakening fail-closed behavior. CI #1060 is the successful verification.

Verification boundary: deterministic CI only. No live Binance feed soak, Railway collector, Paper Observer, or real-money execution was started.

Next gate: inspect stale/future timestamp handling in system-level source health and verify each stream's health independently. Keep local receive time distinct from exchange event time.


### Future-dated market-health timestamp protection — CI #1062

- System health now measures Binance 1-minute candle age from `open_time`, not scheduled `close_time`. The current open candle is reported separately through `candle_closed`; its expected future close boundary is not mistaken for a future observation.
- Future-dated candle open times, THORChain pool observations, market/news collector heartbeats, and aggregate-trade collector heartbeats are explicitly marked `future_dated` and fail closed as `stale` beyond the 1-second tolerance.
- Added regression coverage for future market timestamps/heartbeats, a valid current open candle, and a fresh trade paired with a future-dated heartbeat.
- Code commit: `782b7ada557df121aaf4d4a1414150870a84beff`. CI #1062 (run ID `50368446888`) passed: 570 tests, lint, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- This is deterministic CI verification only; no live feed soak, Railway collector, Paper Observer, or real-money execution was started.

Next gate: inspect system-level per-stream health reporting so each existing collector heartbeat and its underlying data freshness remain separately visible.


### Independent per-stream health reporting — CI #1066

- `/v1/system/status` now exposes `stream_health` for BTCUSDT/RUNEUSDT order-book and aggregate-trade streams.
- Each stream reports collector heartbeat and underlying sample freshness separately, including age, future-dated state, last timestamps, and heartbeat error context. Combined stream status fails closed when the heartbeat is degraded, stale, starting, or unknown; a recent sample cannot mask a stopped/degraded collector.
- Existing order-book market-data status also incorporates its matching per-symbol heartbeat.
- Global market-collector health remains separate from BTC candle freshness, so an unrelated source degradation does not contaminate the candle's own status.
- Added regression tests for fresh samples paired with degraded heartbeats and for isolation of BTC candle status from unrelated global collector degradation.
- Code commits: `c7a22847d2b5a50b9b48508ecc20f15f38c3f72e`, `cc3e11c5cb1fbf1d6572b276ccca6e4a06824df8`, and `bea2cefb56cabd1c5507b0f5e95d397caa9b7318`.
- CI #1066 (run ID `50369948125`) completed with SUCCESS. SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke all passed.
- Verification boundary: deterministic CI only; no live feed soak, Railway collector, Paper Observer, or real-money execution was started.


### Configured market-stream coverage — CI #1068

- Extended `/v1/system/status` to enumerate order-book and aggregate-trade streams from the configured `ORDERBOOK_SYMBOLS` and `TRADE_FLOW_SYMBOLS` lists, while retaining the richer existing BTC/RUNE reports.
- Added explicit `TRADE_FLOW_SYMBOLS` configuration to the example environment and passed both symbol lists into the API service through Docker Compose. Defaults match the existing configured collector symbols: BTCUSDT, ETHUSDT, RUNEUSDT.
- Added a regression test confirming configured ETHUSDT order-book and aggregate-trade streams appear healthy when their heartbeats and samples are healthy.
- Code commit: `c71191a71b69f2f281bd256c1091833e87dd5628`. CI #1068 (run ID `50371874228`) completed with SUCCESS.
- Verification boundary: automated CI only. No live Binance feed soak, Railway collector, Paper Observer, or real-money execution was started.



### Auxiliary collector health monitoring — CI #1070 / #1072

- Added lifecycle heartbeats for the existing OKX Copy Trading and Hyperliquid collectors. Both publish **starting** at cycle start, then **healthy** only when the cycle completes without source/audit failures; exceptions and partial results are reported as **degraded**.
- Added a 30-second heartbeat keepalive between scheduled cycles. This keeps a healthy/degraded service visible during its six-hour idle interval and refreshes liveness while a long collection is still running. The API treats a heartbeat older than 90 seconds as stale.
- The /v1/system/status endpoint now exposes auxiliary_collectors.okx_copy_trading and auxiliary_collectors.hyperliquid, including configured/disabled/not-configured state, refresh interval, heartbeat age, last success, and last error. Hyperliquid with no configured accounts is explicitly not_configured.
- Passed collector configuration into the API container and aligned the OKX loop-enable setting between API and collector. Added regression tests for healthy/partial collection, configured and unconfigured API status, and unavailable storage.
- Code commits: 58574f13a0ba2d3c030202443d2a206f8b7c4da1, c4de57374bde9a8fd4da1a31d1c128781be66c5a, and f78a27401cb404b08e33b4eb504cc94a3eff29c2.
- CI #1070 (run ID 50375044206) passed all workflow stages: 577 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke. CI #1071 exposed a test-double setup issue in the new unavailable-storage regression; the fixture was corrected. CI #1072 (run ID 50375770210) then passed: 578 tests, Ruff, backup/restore, Compose validation, and both smoke tests.
- During the CI full-stack smoke, OKX upstream requests returned failures and the API correctly surfaced the collector as degraded; this confirms failure propagation, not a successful live data collection.
- Verification boundary: deterministic CI only. No Railway deployment, production collector activation, Paper Observer, or real-money execution was started.

Next gate: review the API's auxiliary health output and collector heartbeat lifecycle, then continue source-quality validation. Do not start Railway collectors or Paper Observer until separately approved.



### Market-flow data-quality hardening — CI #1074 / #1076

- Hardened `analyze_flow_liquidity`: every accepted aggregate-trade event is checked before duplicate suppression. Price and quote quantity must be finite and strictly positive; aggressor side must be exactly buy or sell. This prevents malformed replay rows from being silently ignored and prevents zero/negative values from distorting CVD and volume.
- Added regression tests for zero/negative prices, zero/negative quote quantities, and malformed duplicate events. CI #1074 (run ID `50378743688`) passed with 585 tests and all workflow stages.
- The `/v1/market/flow-analytics/{symbol}` response now includes `source_health` for aggregate trades and order book: collector heartbeat status/age/future-dated flag, trade freshness/age, last trade time, coverage, gaps, duplicate count, truncation, and latest book sample freshness. Incomplete/truncated coverage cannot be labelled fresh; missing history remains unknown; degraded heartbeat remains degraded even when there are no trade rows.
- Added tests for healthy, degraded, unknown, and truncated source states. CI #1075 was superseded/cancelled by a small fail-closed status correction; CI #1076 (run ID `50379292395`) passed with 588 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- The endpoint's new source-health object is observational metadata only; it does not authorize entries or execution.
- Architecture boundary confirmed: Paper Observer currently performs timestamped CoinGecko mark-to-market valuation; it does not consume order-book/aggregate-trade flow as a strategy signal. PaperExecutionController still receives `market_data_fresh` as explicit caller-supplied evidence. There is not yet a typed automatic bridge from stream/flow health to that risk input.
- No Railway deployment, collector activation, Paper Observer start, or real-money execution was performed.

Next gate: design and test a typed, fail-closed market-data evidence contract that derives the controller's market-data gate from the required configured streams and data-quality reports. Keep execution disabled until this bridge and the strategy/data requirements have been independently reviewed.



### Typed market-data evidence gate — CI #1085 verified

- Added `MarketDataQualityReport` in `src/bot/market_data_quality.py`. It parses the current BTC system-status and flow-analytics API payloads and fails closed unless storage, BTC 1m candles, configured aggregate-trade/order-book stream heartbeats and samples, trade freshness/continuity, and latest sampled-book context all meet explicit freshness/quality requirements.
- The current contract is deliberately limited to `BTCUSDT`; it requires exact symbol identity, no future timestamps, no gaps/duplicates/truncation, synchronized order book, and fresh latest bucket context. Missing or malformed evidence produces a blocked report with stable reason codes.
- Replaced the caller-supplied `PaperRiskContext.market_data_fresh` boolean with typed `market_data_quality` evidence. `PaperExecutionController` passes the report to Risk Runtime; Risk Runtime derives freshness only from an actual healthy `MarketDataQualityReport` and persists the evidence/reasons with the risk event. Missing or wrong-type evidence blocks.
- `MarketDataQualityReport.to_payload()` explicitly records `execution_authorized: false`; the report is a gate input, not a trading signal or authorization.
- Added parser tests for healthy and blocked payloads, stale/degraded/future/missing/truncated/partial data, symbol mismatch, and incomplete evidence; added controller and Risk Runtime tests proving a missing report blocks and is journaled.
- Intermediate CI runs exposed remaining legacy test fixtures/callers and one Ruff unused import; these were corrected. CI #1085 (run ID `50381860080`) passed with 600 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- Integration boundary: no production strategy currently fetches both API payloads and constructs this report automatically. The typed gate is enforced at the risk-runtime boundary, but a supervised DEMO evidence-provider adapter and soak test remain before any strategy activation.
- No Railway deployment, collector activation, Paper Observer start, or real-money execution was performed.

Next gate: build a read-only evidence-provider adapter that fetches the system-status and BTC flow-analytics payloads, constructs the typed report, and exposes clear diagnostics. Then exercise it under a controlled DEMO soak while keeping all execution disabled.



### Read-only market-data evidence provider — CI #1087 verified

- Added `MarketDataEvidenceProvider`, an injected, read-only adapter that sequentially fetches `/v1/system/status` and `/v1/market/flow-analytics/{symbol}` through caller-supplied async fetch functions and builds one `MarketDataQualityReport`.
- The adapter owns no network client, URL, credentials, or API token; the caller supplies the authenticated/internal fetch functions. It does not activate collectors or execute orders.
- If either fetch fails, the adapter still attempts the other source and returns a blocked report with explicit fetch-failure reason codes. It never substitutes cached/empty data as healthy.
- Added tests for successful sequential fetch, each-source failure, and both-source failure. CI #1087 (run ID `50382936933`) passed with 603 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- Remaining gate: bind the quality report to the exact `MarketObservation` identity, quote source, bid/ask and observation timestamp; then use the provider in a controlled DEMO soak. No live source activation or strategy execution yet.


### Exact market-observation evidence binding — CI #1096 / #1097 verified

- Bound the healthy BTCUSDT quality report to the exact Paper MarketObservation: paper instrument identity (paper, BTC/USD), underlying Binance Spot source identity (binance, BTCUSDT, binance_spot_diff_depth), USDT quote currency, exact bid/ask, local sample-capture timestamp, and exchange event timestamp.
- Added a canonical SHA-256 fingerprint over the complete observation identity/snapshot (including venue, symbol, observed time, bid/ask/last and metadata). The fingerprint detects quote substitution or reuse against a different observation; it is an integrity binding, not a cryptographic proof of exchange authenticity.
- Binding now independently rechecks source identity and timestamp freshness and rejects wrong report symbols, missing timestamps, stale/future clocks, quote changes, provider/source changes, and instrument/quote mismatches. Risk Runtime persists the report and fingerprint; PaperBroker requires the same evidence to match the exact market passed for simulation; the ledger delegates through that guarded broker path.
- Added regression coverage for venue, symbol, capture time, bid, ask, source, source venue, source symbol, quote currency, exchange event time, and report-symbol mismatch.
- CI #1096 (run ID 50387969782) and #1097 (run ID 50388631133) both completed SUCCESS. Each ran 606 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- CI full-stack smoke attempted public Binance WebSocket connections but the GitHub runner received HTTP 451 responses; stream health correctly remained degraded/unknown. This is not a successful live-feed test and does not establish that the feed is reachable from Railway or the user's region.
- No Railway deployment/configuration was changed, no persistent collector or Paper Observer was activated, and no real-money execution occurred.

Next gate: review the binding and persisted risk-event snapshot, then implement a supervised read-only DEMO observation/soak path that records source health and rejects without fills. Do not start it on Railway or activate Paper Observer without separate approval.


### Read-only DEMO integration audit — 2026-12-19

- CI #1113 (run ID `50396222199`) passed for commit `8ccb8c825ee9ac9872d042e5487c7241df62a47a`. It includes strict rejection of malformed Binance REST depth snapshot update IDs and regression cases for boolean, fractional, string, negative and missing IDs.
- The WebSocket snapshot bridge also validates buffered `U`/`u` update IDs without coercion. CI #1112 (run ID `50395563120`) passed.
- A source-level integration audit confirmed that the collector, evidence provider, PaperExecutionController and Paper Observer remain separate components. The evidence provider returns a report carrying its bound `market_observation`; however, no autonomous strategy loop currently calls it and passes the result into the controller.
- `python -m bot` is still a safe configuration-checking starter, not a unified runtime. The continuous market collector has its own entry point. The Paper Observer is a separate read-only valuation service and does not create strategy intents.
- Next: build and test a standalone read-only market-data soak harness. It must not import or call PaperExecutionController, PaperBroker, the paper ledger or any live-order client. Only after fixture-based tests and review should an external-feed soak be considered, with separate approval before any Railway activation.
- No collector, soak harness or Paper Observer was started on Railway. No real-money execution occurred.


### Opt-in read-only BTC market-data soak harness

- Added `src/bot/market_data_soak.py`, a finite, read-only poller for the existing `/v1/system/status` and `/v1/market/flow-analytics/BTCUSDT` endpoints. It reuses `MarketDataEvidenceProvider`; it does not create another collector.
- The harness is disabled by default and is not started by the API, `python -m bot`, or Railway. It uses injected fetch functions, per-endpoint timeouts, a bounded cycle count, graceful cancellation and bounded summaries.
- Each cycle reports `healthy`, `degraded` or `blocked`, reason codes, duration and the age of trade, trade heartbeat, order-book sample and order-book heartbeat. Raw provider payloads are not retained or logged.
- It has no imports or calls to PaperExecutionController, PaperBroker, paper-ledger writes, Risk Runtime, strategy adapters, exchange account clients or live-order interfaces. It cannot create risk events, strategy intents, fills or portfolio mutations.
- Fixture-only tests cover healthy data, degraded/malformed data, endpoint failures/timeouts, cancellation, limits, and disabled-by-default behavior. CI #1118 (run ID `50400511906`) passed with 640 tests, Ruff, encrypted backup/restore, Compose validation, isolated DEMO smoke and full Docker smoke.
- Runbook: `docs/READ_ONLY_MARKET_DATA_SOAK_RUNBOOK.md`. It documents a future opt-in command; it is not an approval to run it. No external-feed soak has been performed, no Railway configuration was changed, and no collector or Paper Observer was started.
- The strategy-to-PaperExecutionController integration remains a separate future gate. A healthy feed alone must never create a trade intent.


### Railway internal endpoint probe — 2026-12-19

- A Railway verifier ran four bounded read-only cycles against the private API routes `/v1/system/status` and `/v1/market/flow-analytics/BTCUSDT`; both returned HTTP 200 JSON in every cycle. Verifier `btc-readonly-api-soak`: VERIFIED.
- A separate read-only freshness gate found storage ready and `live_execution_enabled=false`, but BTC trades, trade heartbeat, order-book sample and order-book heartbeat all reported `unknown` with no ages. Verifier `btc-feed-freshness-gate`: FAILED because market evidence is absent, not because an endpoint failed.
- This is endpoint reachability evidence only, not a completed feed soak. The deployed Railway API remains on commit `8b6e3ac7`; no collector, harness or Paper Observer was started and no Railway configuration was changed.
- Next: obtain separate explicit approval before starting the existing read-only market-data collectors on Railway; then run the Python soak harness against the internal API. Do not start any strategy or execution path.


### Bounded BTCUSDT read-only Railway probe — 2026-12-19

- Added `src/bot/btc_feed_probe.py`, an explicitly opt-in worker capped at 900 seconds. It starts only Binance Spot BTCUSDT aggregate-trade and sequence-checked order-book collectors. It does not run candle/news/THORChain collectors, strategies, Paper Observer, Risk Runtime, paper execution or live orders.
- CI #1121 passed for the bounded probe. A follow-up API reporting fix in commit `b9a33c66c3dd67ad8f4f24e9a3205af7dc5bd9ed` reads the persisted `OrderBookSample.last_update_id` column instead of assuming a camelCase payload key. CI #1122 passed: 644 tests, Ruff, backup/restore, Compose checks and both DEMO/Docker smoke checks.
- Railway worker `btc-feed-probe` ran from 2026-12-18 22:55:12 UTC to its 900-second limit at 23:10:12 UTC, closed its database connection at 23:10:17 UTC, and was removed. It wrote only BTCUSDT public market evidence and collector heartbeats.
- Two 10-minute Railway verifiers passed while the worker was active: contiguous persisted BTCUSDT aggregate-trade history, and a fresh sequence-synchronised BTCUSDT order-book sample. Both checks repeatedly returned HTTP 200.
- The Python `market_data_soak` harness was run for four cycles against a temporary current-code API mirror after the collector had stopped. It reported 4 degraded cycles (0 healthy, 0 blocked): missing candle evidence, stale trade heartbeat/sample evidence after shutdown, and an order-book stream not yet meeting the full readiness gate. This is not a successful full evidence soak.
- The full market-data gate remains intentionally fail-closed. The probe did not collect candles, and liquidity-history qualification requires at least 200 samples over at least 2,700 seconds (45 minutes); a 15-minute probe cannot satisfy that calibration requirement.
- The temporary API mirror and worker were both deleted. Railway now contains only the existing `api` and `Postgres` services; neither existing service configuration was changed. No public domain, Paper Observer, strategy, paper fill or real order was created.
- Temporary services used approximately $0.0012 of Railway usage. The workspace still shows $5 trial credit balance, current bill $0 and projected bill $0.

This proves bounded feed reachability and sustained persisted trade/book evidence, not full Risk Engine readiness, strategy readiness or profitability. A longer read-only baseline and complete candle evidence are separate gates.


### BTCUSDT read-only data qualification

The dedicated BTC feed probe now includes only BTCUSDT aggregate trades, sequence-checked order-book depth, and 1-minute candles. Its bounded test configuration retains the normal 15-second order-book sample cadence and allows up to 3,600 seconds (60 minutes), filling at most the API's 240-sample history window and comfortably meeting the unchanged 200-sample / 2,700-second qualification. This mode is disabled unless explicitly enabled and separately approved; it has not been run.


## Verified status (2026-12-19 — BTC feed diagnostics)

- The 60-minute BTCUSDT-only read-only feed probe and concurrent 10-cycle evidence soak completed, but the soak gate failed (0 healthy, 10 degraded, 0 blocked). The result is recorded in the project status audit, DEMO integration audit and read-only soak runbook.
- The temporary Railway feed worker, API mirror and soak verifier were deleted. The existing API/PostgreSQL services were left unchanged. No collector, Paper Observer, strategy, Risk Runtime or execution path was left running; no live orders or paper fills were created.
- Root cause is not confirmed. The Binance order-book and aggregate-trade stream clients now emit lifecycle diagnostics for connection, event receipt, snapshot bridging, sample callbacks and stream termination. Tests cover the new diagnostic events.
- Python CI #1133 (run ID `50423629572`) passed 645 tests and Ruff; CI #1135 (run ID `50424319195`) passed the same test/lint suite plus backup/restore and Docker/DEMO smoke checks. CI #1136 (run ID `50424596678`) also passed after the runbook update.
- A further external-feed run requires separate explicit approval. The diagnostics improve observability but do not establish that the feed is healthy, that a strategy is profitable, or that the platform is ready for live trading.

### Aggregate-trade reconnect recovery — CI #1159–#1161 verified

- The existing BTCUSDT aggregate-trade collector now buffers live WebSocket events while it backfills from Binance Spot REST `/aggTrades` starting after the latest persisted aggregate-trade ID.
- Recovery validates every expected ID, pages at most 1,000 rows per request and fails closed after 20 pages (20,000 rows), on malformed/missing IDs, or on an unreconciled live gap. Buffered WebSocket overlap is discarded; the live tail must continue at exactly the next ID.
- Heartbeat remains `starting` until two accepted live WebSocket events arrive on an active connection and rolling continuity qualifies. A handled disconnect immediately deactivates the connection; a delayed persistence flush cannot restore `healthy`.
- CI #1159 (run ID `50484375596`) passed the full test, lint, backup/restore, Compose and DEMO/full smoke workflow. CI #1161 (run ID `50486295087`, commit `d7f47a41eb1bae0bcf31e21583da607ff9140a74`) also completed SUCCESS, including Python tests on SQLite/PostgreSQL, lint, syntax, encrypted backup/restore, Compose validation and both smoke suites.
- Remaining operational gate: the implementation has deterministic automated coverage, but has not yet been verified during a real exchange WebSocket disconnect/reconnect. No new Railway run, deployment, collector activation, strategy, Paper Observer or execution path was started for this change. A separate explicit approval is required for a bounded read-only external-feed test.


### REST/WebSocket duplicate reconciliation — CI #1165 verified

- A Binance Spot REST `/aggTrades` row and the later WebSocket `aggTrade` event may describe the same aggregate trade while differing in transport provenance and event timestamp: REST has no `E` field, so its normalized event time falls back to trade time.
- Aggregate-trade identity now hashes the economic fields (symbol, aggregate ID, price, quantity, quote quantity, trade time and aggressor side), not transport source or event time.
- When the same economic trade is replayed from live WebSocket after REST recovery, it is treated as an idempotent duplicate and the stored REST provenance/fallback timestamp is upgraded to the WebSocket source/event timestamp. Conflicting economic payloads (for example changed quantity) still fail closed.
- Regression coverage explicitly tests REST-first insertion, duplicate REST replay, WebSocket upgrade, and rejection of a conflicting quantity.
- CI #1165 (run ID `50493186250`, commit `4585a8f6b60b328c7d92c983a6b4ebe6284e3cde`) passed SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/restore, Compose validation and DEMO/full-stack smoke checks.
- The follow-up Railway attempt was not a successful 60-minute soak: the first process exposed this conflict and exited. Its temporary runner and test database were removed; cleanup of the detached temporary database volume was submitted to Railway. Original API/PostgreSQL remained Online and unchanged. No trading or execution path ran.

## THOR AI HUB implementation status

The provider-neutral assistant catalogue and orchestration core are implemented, together with a durable PostgreSQL/SQLite usage ledger and migration `0024_ai_hub_usage_ledger`. CI #1178 passed the complete test, lint, backup/restore, Compose and smoke-test workflow. This remains an engineering foundation: no customer-facing AI route, public customer authentication, portal chat UI, external model provider, subscription billing or Railway deployment is connected. The mock provider is used in tests; no paid model calls are made. Assistant access remains read-only and cannot execute trades, sign wallets or access secrets. See [implementation notes](docs/AI_HUB_IMPLEMENTATION_NOTES.md), [architecture](docs/AI_HUB_ARCHITECTURE.md), and the [identity and tenant-isolation design](docs/AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md).


## THOR AI HUB implementation status (2026-12-19)

AIH-1 orchestration and assistant-specific safety instructions, plus AIH-2 durable usage accounting, are implemented as code foundations. The in-memory and PostgreSQL ledgers now share fail-closed handling for failed/uncertain provider requests. CI #1194 passed all workflow stages. The provider remains a mock; no paid AI API calls, public customer route, production deployment, portal UI, or payment integration is active. Customer authentication and tenant isolation remain prerequisites before public exposure.

- [AI Hub identity-provider comparison (AUTH-1, 2026-12-19)](docs/AI_HUB_IDENTITY_PROVIDER_REVIEW.md)


### THOR AI HUB identity and tenant foundation (AUTH-2)

The vendor-neutral schema foundation is implemented: internal users, external OIDC identity mapping, tenants and memberships, with fail-closed active-membership resolution in `src/bot/identity.py` and migration `0025_portal_identity_tenants`. CI #1227 passed the full SQLite/PostgreSQL, lint, backup/restore, Compose and DEMO smoke workflow. This is not customer authentication: OIDC token verification, tenant-scoped customer endpoints and cross-tenant resource isolation remain to be implemented and reviewed. No provider has been selected and no customer-facing route is enabled. See [identity and tenant-isolation design](docs/AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md) and [implementation notes](docs/AI_HUB_IMPLEMENTATION_NOTES.md).



### THOR AI HUB authentication foundation (AUTH-3 — in progress)

Added a provider-neutral JWT access-token verifier and tenant-bound opaque session repository as code foundations: `src/bot/oidc.py`, `src/bot/sessions.py`, and migration `0026_portal_sessions`. Sessions store only token hashes, expire within 24 hours, can be revoked, and revalidate active tenant membership. The verifier uses configured issuer/audience and a fixed HTTPS JWKS URL with strict algorithm, claim, size and redirect checks. Tests have been added; the latest CI run is pending.

This is not a customer login or public API: no identity vendor, OIDC login/PKCE flow, browser cookie/CSRF middleware, customer routes, tenant-scoped resource migration or AI Hub route is enabled. Existing admin authentication is unchanged. No Railway deployment, provider account or paid API usage.


## THOR AI HUB — current status

AI Hub development is **paused** while priority returns to the THORCHAIN BTC ACCUMULATOR trading core. The repository contains a provider-neutral assistant foundation, durable usage ledger, a mock-tested OpenAI Responses adapter, identity/tenant schema, OIDC verification and opaque-session security foundations. These are not a complete customer login system or a production AI service. No public AI/customer route is mounted, no identity vendor is selected, and no live/paid AI API or Railway deployment is active. See [AI Hub implementation notes](docs/AI_HUB_IMPLEMENTATION_NOTES.md) and [identity/tenancy design](docs/AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md).


### Aggregate-trade history audit (read-only operator utility)

The bounded aggregate-trade ID audit can be run locally against an existing SQLite copy using `scripts/audit_aggregate_trade_history.py`. It opens the file in SQLite read-only mode, does not create schema or change rows, and returns JSON plus distinct exit codes for clean coverage, detected gaps, incomplete scans and errors. It deliberately does not accept PostgreSQL/Railway targets. Its scope is only the persisted minimum-to-maximum ID range, not all exchange history. See [operator runbook](docs/AGGREGATE_TRADE_AUDIT_RUNBOOK.md). Stop all writers to the table during a scan; read-only mode does not prevent concurrent writes. The report only covers the persisted min-to-max ID range. CI #50525354949 passed: 764 tests, Ruff and all repository/DEMO smoke stages.


### Controlled aggregate-trade gap recovery

For a gap already identified by the read-only audit, `scripts/recover_aggregate_trade_gap.py` can validate a single bounded interval against Binance public REST. It defaults to dry-run and only writes to a local SQLite file when `--apply` is explicitly supplied. It fetches and validates the entire interval before writing; short pages, sequence mismatches and overlapping local IDs fail closed. Maximum range: 20,000 IDs. This is not a Railway or production recovery path. See [gap recovery runbook](docs/AGGREGATE_TRADE_GAP_RECOVERY_RUNBOOK.md). CI #1278 passed: 759 tests and all workflow stages.


### Aggregate-trade audit concurrency guard

The audit remains local-SQLite-only and read-only at the operator CLI. Its storage scan now reads bounds and all ID pages through one transaction snapshot: explicit SQLite read transaction (stable in WAL mode) and PostgreSQL `REPEATABLE READ` + `READ ONLY`. A concurrent-delete regression test verifies stable SQLite/WAL results. This snapshot protects the audit scan only; the separate recovery/apply workflow still requires writer coordination. Scope remains the persisted min-to-max ID interval, not all exchange history. No Railway/production access is authorized. CI #1291 passed all tests, lint, backup/restore, Compose and DEMO smoke stages.


Historical aggregate-trade audit enforces its configured page bound: an oversized response from a storage adapter is rejected as inconsistent before any IDs from that page are counted. See [operator runbook](docs/AGGREGATE_TRADE_AUDIT_RUNBOOK.md).


The local audit CLI also sanitizes filesystem/path/runtime failures so database paths and low-level details are not exposed in its JSON error output. Regression tests cover directory input and a corrupt SQLite file. CI #1298 (run `50533972462`, commit `a200e7d406c03270d99ed85d2c5bf36fa581d4f8`) completed SUCCESS.


Order-book sampling distinguishes an unchanged but connected depth stream from stale market events: periodic snapshots continue during quiet periods, while an independent idle timeout triggers reconnection if transport silence persists. The event-age limit remains strict. Regression coverage passed in CI #1305 (run `50535608265`, commit `07cd9a634cd80c3b56d4593e508104bfa7239da5`).


### Bounded one-minute candle gap recovery — CI #1312

The collector now attempts a bounded repair when it detects missing 1-minute candle opens at the persisted-history boundary or inside the latest batch. Binance range requests are restricted to the exact missing timestamps; a single collection pass is capped at five missing candles. Returned rows must match the requested timestamps, symbol and interval exactly. Incomplete, malformed or out-of-range responses fail closed and keep the source degraded; the original valid batch may still be persisted, but it is not represented as fully repaired. This is deterministic mocked-provider coverage, not a live Binance soak. CI #1312 (run `50537580342`, commit `121295ee36576ccaecf9832a8a8fecd159d01d6b`) completed SUCCESS across tests, lint, backup/restore and Compose/DEMO smoke stages. No Railway or production data was accessed; AI Hub remains paused.


The collector now fails closed when Binance returns an empty 1-minute candle batch: the source is marked `error` rather than treating an empty batch as contiguous/healthy. Regression test `test_collect_once_does_not_mark_empty_candle_batch_healthy` passed in CI #1315 (run `50538803071`, commit `ba7cd993142c2ced19a5ac2c48d4ecf2f35205b5`). This is mocked-provider CI coverage only; no live feed or Railway/production runtime was used.

### Order-book duplicate-message resilience — CI #1336

The Binance depth stream now continues its periodic synchronized-book sampling even when the transport repeatedly delivers already-applied duplicate update IDs. Duplicate sequence updates remain ignored; transport liveness is refreshed on valid received messages, while event freshness and sequence validation remain strict for new updates. Regression coverage includes sustained duplicate delivery without starving the sample callback. CI #1336 (run `50551413233`, commit `7f5c0b415caaa8710b2f7741ab0a47a1b03ee88b`) completed SUCCESS across SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Compose validation and DEMO/full Compose smoke tests. This is CI validation only; no live Binance soak, Railway/production access, deployment or trading runtime was performed. AI Hub remains paused.


### Cross-feed trade/candle timestamp consistency — CI #50553838251

The market-data quality gate now compares the latest aggregate-trade timestamp with the latest observed/closed 1-minute candle timestamp. If the latest trade is more than one second newer than the candle timestamp, the quality result is unhealthy (`bitcoin_candle_lags_latest_trade`). A missing or invalid candle timestamp also fails closed (`bitcoin_candle_close_timestamp_missing_or_invalid`). Regression tests cover both conditions and the healthy fixture includes the required timestamp. CI run `50553838251` on commit `f76ea6206b122c4a4a7e25d28decb24fca515d92` completed SUCCESS across SQLite/PostgreSQL tests, lint, encrypted backup/restore and Compose/DEMO smoke stages. This is CI validation only; no live feed, Railway/production runtime or trading execution was used. AI Hub remains paused.


## Transaction security

The mandatory capital-preservation requirements for address, network, amount, fee, memo, smart-contract, approval, signing and settlement verification are defined in [Transaction Security Guard](docs/TRANSACTION_SECURITY_GUARD.md). This is a design requirement only: live signing and broadcasting remain disabled and require separate explicit authorization.
