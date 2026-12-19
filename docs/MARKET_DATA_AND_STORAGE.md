# Market Data Ingestion and Storage

**Status:** Initial implementation  
**Scope:** Read-only BTC candles, THORChain pool/depth observations, and global crypto market catalogue/search

## Sources

### Bitcoin

The initial BTC history adapter uses Binance Spot public market-data REST endpoints at `https://data-api.binance.vision/api/v3`. It requests `GET /klines` for BTCUSDT and does not require credentials or trading permissions. Supported intervals are deliberately allow-listed in the provider. The API caps each request at 1,000 candles; the current dashboard requests 90 daily candles.

Official references:
- https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md
- https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md#klinecandlestick-data

### Global crypto market catalogue

The portal uses the public CoinGecko API through `src/bot/providers/coingecko.py` and the DEX Screener search API through `src/bot/providers/dexscreener.py`:
- `GET /v1/market/assets?per_page=100&page=1` returns the top 100 assets ordered by market capitalisation in USD.
- `GET /v1/market/search?q=...` searches CoinGecko by asset name/ticker and DEX Screener by pair/token name or ticker, then returns both asset quotes and individual DEX pair observations.
- DEX search rows include chain ID, token contract address, pair address/URL, DEX name, USD price, liquidity, 24-hour volume and transaction counts when supplied by the provider. The portal displays the token contract address and links to the matching DEX Screener pair page for manual verification. Only matching base-token rows are returned so the displayed USD price is not mistakenly attributed to a quote token.
- DEX pair results are separate market listings, not merged into a single token identity: identical symbols can exist on different chains or represent impersonation contracts. Verify chain and contract address before using a result.
- Displayed fields include current USD price, market-cap rank/capitalisation, 24-hour volume, 1-hour/24-hour/7-day percentage changes, and provider last-updated timestamp.
- The API adapter uses a bounded process-local cache (30-second TTL by default), coalesces requests under an async lock, and serves the last successful response only with an explicit `stale=true` marker after an upstream failure. The portal refreshes the active market view every 60 seconds.
- No API key, wallet, exchange credentials, or trading permission is used. No paid plan is enabled by this implementation. DEX Screener documents a 300 requests/minute limit for pair/search endpoints; the adapter caches queries for 30 seconds and serializes identical in-process requests.
- Search scope is CoinGecko's catalogue. DEX-only tokens not indexed there require a separately designed on-chain token search adapter; the UI states this limitation rather than implying universal coverage.

Official API references: https://docs.coingecko.com/reference/coins-markets, https://docs.coingecko.com/reference/search-data, and https://docs.dexscreener.com/api/reference

The catalogue is a market-information feature, not an execution or risk-authorisation feed. Before using any quote in capital-protection decisions, add independent source comparison, per-source freshness thresholds, instrument identity checks (chain and contract for tokens), and a fail-closed data-quality gate.

## THORChain

Midgard is used for consumer-facing pool information and historical pool depth/price buckets:
- Current pools: `GET /v2/pools?status=available`
- Historical depth/price: `GET /v2/history/depths/{pool}?interval=day&count=90`

The provider supports intervals documented by Midgard and enforces a maximum 400 buckets per request. Historical bucket timestamps are normalized to UTC; both second and millisecond epoch values are accepted.

Official references:
- https://midgard.thorchain.network/v2/doc
- https://dev.thorchain.org/concepts/connecting-to-thorchain.html

## Storage

SQLAlchemy async models:
- `btc_candles`: symbol, interval, UTC open/close time, OHLC, base/quote volume, trade count and source.
- `thorchain_pool_snapshots`: pool, UTC observation/bucket time, status, asset/RUNE depth, asset USD price, liquidity, 24h volume and source.

Unique keys prevent duplicate candle buckets and duplicate pool/time observations. Re-fetching a candle updates its current values, which is important because the most recent 1-minute candle may still be forming.

Database selection:
- Local default: `sqlite+aiosqlite:///./portal.db`.
- Server: `postgresql+asyncpg://...` via `DATABASE_URL`.
- `portal.db`, SQLite files and `.env` are ignored by Git.

The current prototype creates tables from SQLAlchemy metadata at startup. Before production schema evolution, add Alembic migrations, explicit backup/restore automation, retention policy and database health monitoring.

## Collection and API

The API currently exposes:
- `GET /v1/market/btc/candles?interval=1d&limit=90`: fetches fresh BTC candles, persists them, and returns stored candles. If the provider is unavailable, it may return cached data with `stale_fallback=true`.
- `GET /v1/thorchain/pools`: fetches available pools and persists a current snapshot.
- `GET /v1/thorchain/pools/{pool}/history?interval=day&count=90`: fetches Midgard historical depth buckets and persists them; cached history is used if Midgard is unavailable.

The background process `python -m bot.collector` polls the last three 1-minute BTC candles and current available THORChain pools. Default cadence is 60 seconds; configure `COLLECTOR_INTERVAL_SECONDS` (minimum 15 seconds). Provider failures are logged separately and do not stop the next polling cycle.

## Run locally

```bash
pip install -e ".[api,dev]"
uvicorn bot.api:app --host 0.0.0.0 --port 8000
```

The API and dashboard share the same local SQLite database. To run the continuous collector in another terminal:

```bash
python -m bot.collector
```

## Run with PostgreSQL

1. Copy `.env.example` to `.env`.
2. Set `POSTGRES_PASSWORD` to a long, URL-safe random value.
3. Run `docker compose up --build -d`.
4. Open port 8000 on the host (behind HTTPS/reverse proxy before public exposure).
5. Inspect `docker compose logs -f api collector`.

Compose runs PostgreSQL with a named persistent volume, the API, and a separate collector process. The database volume is not a backup; configure independent encrypted backups and test restores before production.

## Known limitations

- BTC history currently covers the latest 1,000 candles per request. Deep backfill/pagination is a separate task.
- Dashboard BTC chart shows daily closing prices, not a live tick price. The global market table is refreshed periodically from CoinGecko; its provider timestamps and stale-cache flag must be checked before interpreting a quote.
- THORChain historical pool series are provider buckets; local snapshots are collected only while the collector is running.
- No alerting, source failover, data-quality scoring, schema migration workflow, or production backup job is implemented yet.
- This module is read-only. It does not place orders, sign transactions, or guarantee protection from market losses.

## Database schema lifecycle

Production PostgreSQL schema is now managed by Alembic. Docker Compose starts a one-shot migration service after PostgreSQL health is confirmed, then starts API and collector only after the migration service exits successfully. API and collector do not run concurrent production create_all operations.

The API exposes /health for process liveness and /ready for database/schema readiness. The readiness check executes a database query and verifies the BTC candle and THORChain snapshot tables. System status reports storage ready or degraded based on that check.

Local SQLite tests may still create schema directly. This convenience path is not the production migration strategy.

## Historical backfill

A one-shot module `python -m bot.backfill` fetches up to 365 daily BTCUSDT candles from Binance public market data and daily BTC.BTC pool depth/price buckets from Midgard, then persists them idempotently. In Docker Compose:

```bash
docker compose run --rm --entrypoint python collector -m bot.backfill
```

Set `HISTORY_BACKFILL_DAYS` to an integer from 1 to 365. The command uses the same database and migration-managed schema as the collector. It does not place trades or sign transactions. Backfill success depends on provider availability and returned history; verify the reported fetched/saved counts and data timestamps.


## Token discovery, DEX routing links and liquidity warnings

GET /v1/market/search?q=... combines the CoinGecko asset catalogue with DEX Screener pair discovery. DEX tokens are grouped by chain ID + token contract address; the ticker alone is never treated as a unique identity. Each token keeps its indexed pools as separate entries with their DEX venue, pair address, liquidity, volume and pair URL.

For an exact contract lookup, include the network as chain:contract (for example, ethereum:0x...). A bare EVM or Solana-style contract address is also accepted by the DEX search adapter; explicit chain qualification is preferred because it removes ambiguity. The token-pairs endpoint is used for chain-qualified lookups, allowing all indexed pools for that token to be collected.

Only HTTPS links whose hostname is exactly dexscreener.com are returned as navigable pair links. The portal independently validates the destination before rendering it.

Liquidity labels are descriptive data-quality warnings, not execution guarantees:
- very_thin: reported pair liquidity below USD 10,000.
- thin: reported pair liquidity from USD 10,000 to below USD 50,000.
- reported: reported liquidity of USD 50,000 or more.
- unknown: the provider did not report liquidity.

A token's displayed USD quote is selected only from a pair where the token is the base asset and the provider returned a USD price. A deeper pool where the token appears on the quote side must not overwrite or suppress that quote. Quote-side pools remain available as navigation targets, but are not used to infer the token's price. Provider-reported liquidity can be incomplete or stale and must not be interpreted as executable depth or a guarantee of exit liquidity.


Cross-DEX quote dispersion is an indicative research metric, not an arbitrage signal. The API compares only fresh base-side USD quotes from distinct DEX IDs with provider-reported pair liquidity of at least USD 50,000, selecting the deepest eligible pair per venue. It reports (highest / lowest - 1) × 100 and the number of eligible venues. If the DEX source is serving stale fallback data, the spread is suppressed (null) and quality is marked `stale_source`; stale prices must not be presented as a current comparison. Fewer than two eligible venues produces no spread value. This liquidity threshold is a conservative display filter, not proof of executable depth; fees, gas, routing, slippage, latency, token transfer restrictions and MEV are not modelled. Never execute from this metric alone.


## Binance Spot aggregate trade flow

The collector runs one supervised public `aggTrade` WebSocket stream per symbol in
`TRADE_FLOW_SYMBOLS` (default: `BTCUSDT,ETHUSDT,RUNEUSDT`). Events enter a bounded
queue and are persisted in batches to `aggregate_trade_records`; exact replays are
idempotent and conflicting replays are rejected. The writer flushes on a short
interval and on orderly stream shutdown. A failed persistence worker stops its
stream rather than silently dropping an unbounded backlog.

The in-memory five-minute trade-flow window calculates buyer- and seller-aggressor
quote volume and quote CVD. Binance's `m=true` flag means the buyer was maker, so
the seller is treated as aggressor. Stream ID discontinuities and local buffer
drops must remain visible as coverage limitations; CVD is not a standalone
directional signal and does not establish spoofing, manipulation, or executable
liquidity. All collection is public, read-only, and separate from order execution.


## Bounded aggregate-trade history ID audit (2026-12-19)

A read-only audit primitive is available in `src/bot/aggregate_trade_audit.py`. It reads only aggregate-trade IDs using bounded ascending pages from the persisted minimum ID through the persisted maximum ID. It reports exact missing ranges and counts when the scan completes; it reports `truncated` or `inconsistent` rather than claiming completeness when bounds cannot be reconciled or the page cap is reached. The output contains no trade payloads and explicitly marks `read_only=true` and `execution_authorized=false`.

Storage exposes `get_aggregate_trade_id_bounds()` and `get_aggregate_trade_ids()` for bounded keyset pagination. Defaults are 5,000 IDs per page and 20 pages (up to 100,000 IDs); caller limits are validated and bounded. The audit is a callable service foundation only: it is not scheduled, not exposed as an API route, does not repair or rewrite history, and has not been run against the production Railway database. Pause concurrent historical backfills during a scan; the audit does not claim a transactional snapshot across the entire scan.

CI #1271 (run ID `50515848673`, commit `0fc6dac03eb6d8f7b5e3230f62ea653531d6e028`) passed: 748 tests, Ruff, SQLite/PostgreSQL, encrypted backup/restore, Compose validation, isolated DEMO smoke and full Compose smoke.


The audit also handles a persisted first ID of zero without using an invalid negative pagination cursor. CI #1273 (run ID `50516463704`, commit `5e87da1d4f51ff400c8068189bc19268c9033470`) passed: 749 tests, Ruff and all repository/DEMO smoke stages.


## Local operator CLI for aggregate-trade ID audit

The audit is now available through `scripts/audit_aggregate_trade_history.py` for existing local SQLite databases only. SQLite is opened with URI `mode=ro`; missing files are refused, schema is not initialized, and no data repair/backfill is performed. PostgreSQL/Railway URLs are deliberately unsupported. See [Aggregate-trade audit operator guide](AGGREGATE_TRADE_AUDIT_RUNBOOK.md).

CLI tests create isolated temporary SQLite databases, verify complete and gapped ID ranges, confirm a missing database is not created, and compare rows before/after the audit. CI #1275 (run ID `50520167974`, commit `5d0b9194f90f6ef0da5461b24bda6cfc5d88505f`) passed: 753 tests, Ruff, SQLite/PostgreSQL, encrypted backup/restore, isolated DEMO smoke and full Compose smoke.


## Explicit local recovery of detected aggregate-trade gaps

A separate bounded recovery service is available in `src/bot/aggregate_trade_recovery.py`, with local SQLite CLI `scripts/recover_aggregate_trade_gap.py`. It accepts one explicit ID interval (maximum 20,000 IDs), fetches public Binance `aggTrades` pages of at most 1,000, validates the complete sequence, and only then optionally persists. Default is dry-run; writes require the explicit `--apply` flag. No partial page is committed. Short source pages, malformed/incorrect sequences, or any pre-existing ID in the requested interval fail closed. Storage's unique key and conflicting-replay check remain the final guard.

This is local SQLite-only and has not been run against Railway or production. Pause other local backfills/collectors while applying a repair, then rerun the read-only audit. See [gap recovery runbook](AGGREGATE_TRADE_GAP_RECOVERY_RUNBOOK.md).

CI #1278 (run ID `50521022413`, commit `c7ba6ad5f4b759910ec4df931dd20166ada0e857`) passed: 759 tests, Ruff, SQLite/PostgreSQL, encrypted backup/restore and all DEMO/Compose smoke stages.
