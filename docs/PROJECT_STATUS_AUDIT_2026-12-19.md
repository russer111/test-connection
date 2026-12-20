# THORCHAIN BTC ACCUMULATOR — Project Status Audit (2026-12-19)

**Repository:** `russer111/test-connection`  
**Branch:** `foundation/modular-bot`  
**Code commit audited:** `4e206e705981c9f4a0472f8787d6c9d0e4820728`  
**CI:** run `50515015637` — SUCCESS, 737 tests passed  
**Audit type:** read-only code, tests, CI and operational-history review  
**Trading boundary:** DEMO/Paper/research only; no live trading authorization.

## Executive status

The repository contains a substantial modular read-only market-data and research foundation, persistent PostgreSQL/SQLite storage, market-flow and liquidity analytics, deterministic risk-policy components, virtual portfolio accounting, paper execution primitives, API/portal, migrations and CI coverage.

It is **not yet an autonomous trading system**. There is no approved autonomous strategy loop connecting live market observations to the PaperExecutionController. Paper Observer, Risk Runtime, PaperExecutionController, strategies and live execution were not launched by this work. Live exchange orders, wallet signing and funded account access remain outside scope.

AIH is paused by user direction. Existing AIH code/design is retained; no further AIH development is in the active work queue.

## Verified core components

### Market data

- Binance Spot BTCUSDT aggregate trades: WebSocket ingestion, bounded writer queue, idempotent persistence, reconnect recovery through REST aggregate-trade IDs, live overlap deduplication and a live-tail continuity gate.
- Binance Spot order book: REST snapshot plus sequence-checked diff-depth updates, bounded local book, crossed/invalid update rejection and persisted periodic samples.
- BTC candles: public Binance REST kline collection and persistent history.
- Market-flow and liquidity analytics: aggregate trade coverage, buy/sell aggressor flow, CVD, trade gaps/duplicates, time-bucketed order-book context and liquidity-history analysis.
- THORChain, stablecoin, news and Hyperliquid research collectors are separate modules; their existence does not imply complete coverage of every asset or protocol risk input.

### BTC quality gate — latest code change

The system-status payload now includes continuity evidence for the five most recent persisted 1-minute BTC candles. The common quality gate requires:
- at least two samples;
- no missing, duplicate or out-of-order minute intervals;
- no future-dated candle open time;
- existing candle freshness check;
- contiguous, non-truncated aggregate-trade evidence and healthy live heartbeat;
- fresh, sequence-synchronised order-book sample and healthy heartbeat.

Soak diagnostics keep source ages separate from candle-history counts.

### Storage and historical limitations

- Aggregate-trade reconnect recovery resumes from the latest persisted aggregate-trade ID and is bounded to 20 pages × 1,000 records per connection.
- This does **not** scan for arbitrary older interior holes below the latest persisted ID. A separate bounded historical continuity audit/repair design is still needed.
- REST recovery does not guarantee recovery of outages larger than its cap; it fails closed.
- Order-book history readiness requires at least 200 samples spanning 2,700 seconds; the threshold has not been relaxed.
- CI tests validate deterministic fixture behavior, not sustained external feed availability or production DB performance.

### Risk, paper and strategies

- Deterministic risk policy/runtime and append-only risk audit persistence exist.
- Virtual portfolio ledger, mark-to-market valuation, equity snapshots, reconciliation and PaperExecutionController primitives exist.
- Strategy evaluation/performance modules provide eligibility and scoring primitives.
- No autonomous strategy submits proposals to PaperBroker. The complete market ingestion → evidence → strategy adapter → risk gateway → paper controller chain remains an integration gap.
- No third-party trading engine has been installed/run as an integrated engine in this repository. Freqtrade/Hummingbot remain candidates requiring version, connector, mode and adapter review.
- No live execution capability is authorized.

## Railway external-test status

The latest 60-minute BTCUSDT read-only Railway test returned **0 healthy / 10 degraded** soak cycles. It did not establish a root cause: candle polling and initial depth snapshot returned HTTP 200, but aggregate-trade freshness/heartbeat/continuity and order-book validity/readiness did not pass.

After that run, bounded lifecycle diagnostics were added to the existing feed clients and the soak was corrected to run concurrently within the collector lifetime. These changes have passed repository CI but have **not** been re-verified on Railway.

Temporary feed worker, API mirror, test PostgreSQL and volume were deleted. The original Railway API and PostgreSQL services were left unchanged; no temporary runner remains. No further Railway deployment or external test is included in this audit. A new external run requires separate explicit user approval.

## CI evidence

CI run `50515015637`, commit `4e206e705981c9f4a0472f8787d6c9d0e4820728`: **SUCCESS**.
- 737 tests passed across SQLite and PostgreSQL.
- Ruff passed.
- Shell and portal JavaScript syntax checks passed.
- Encrypted backup and isolated restore passed.
- Docker Compose and isolated DEMO Compose validation passed.
- Isolated DEMO and full Compose build/smoke tests passed.

This is automated repository validation only; it is not evidence of profitable strategies, continuous external data availability or production readiness.

## Priority roadmap

1. **Historical trade continuity audit:** design a bounded, read-only scan for interior aggregate-trade ID gaps below the latest persisted ID; produce explicit coverage and repair proposals. Do not silently rewrite history.
2. **Feed observability and recovery:** preserve independent trade/depth/candle lifecycle, heartbeat, event-time, receive-time, persistence-time and recovery metrics; use the existing read-only evidence gate.
3. **Storage/retention and recovery:** verify indexing, bounded queries, pruning, backup and restore behavior with realistic history sizes.
4. **Analytics:** strengthen market regime, liquidity, volatility and flow analytics only on validated inputs.
5. **Risk and paper integration:** design the controlled strategy-to-paper vertical slice only after data qualification and a separate explicit authorization; do not activate any runtime automatically.
6. **Terminal:** expose source health, data quality, market structure, paper metrics and risk reasons transparently.
7. **Long-duration DEMO/Paper observation:** no real funds until the acceptance policy, sample size, observation window and separate human approval are satisfied.

## Guardrails

- Preserve capital; no live trading without separate explicit approval.
- No automatic strategy promotion or capital scaling.
- Fail closed on missing, stale, future-dated, conflicting or incomplete data.
- No Paper Observer, Risk Runtime, PaperExecutionController or strategy activation by implication.
- No new Railway test, deployment or spending without separate approval.
- Keep secrets, database backups and private data out of public GitHub.
- AIH remains paused; no provider spend or customer-facing AI/auth routes.


## Historical aggregate-trade ID audit — code foundation update

Added a bounded read-only historical ID coverage audit in `src/bot/aggregate_trade_audit.py` and keyset ID-page queries in `MarketStore`. It scans the persisted minimum-to-maximum aggregate-trade ID range, reports missing intervals/counts and bounds its work (default 20 pages × 5,000 IDs). It never repairs data. A partial scan is explicitly `truncated`; inconsistent bounds/page results are `inconsistent`. This is not scheduled, not exposed through the API and has not been run against Railway production storage.

CI #1271 (run ID `50515848673`, commit `0fc6dac03eb6d8f7b5e3230f62ea653531d6e028`) completed SUCCESS: 748 tests passed and Ruff, SQLite/PostgreSQL, encrypted backup/restore, Compose validation, isolated DEMO smoke and full Compose smoke all passed.


The historical audit cursor was additionally hardened for a valid persisted first aggregate-trade ID of zero; the first page now uses an unbounded lower cursor rather than a negative ID. CI #1273 (run ID `50516463704`, commit `5e87da1d4f51ff400c8068189bc19268c9033470`) passed: 749 tests and all CI stages.


## Aggregate-trade audit operator CLI update

Added `scripts/audit_aggregate_trade_history.py` and `docs/AGGREGATE_TRADE_AUDIT_RUNBOOK.md`. The operator CLI accepts only an existing local SQLite file, enforces SQLite URI read-only mode, does not initialize schema or mutate data, and deliberately refuses PostgreSQL/Railway targets. Four CLI integration tests exercise complete coverage, exact gaps, refusal to create a missing database, and unchanged rows. This has been tested on isolated temporary SQLite databases in CI only; it has not been run on Railway or production.

CI #1275 (run ID `50520167974`, commit `5d0b9194f90f6ef0da5461b24bda6cfc5d88505f`) completed SUCCESS: 753 tests passed; Ruff, SQLite/PostgreSQL, encrypted backup/restore, Compose validation and both DEMO/Compose smoke stages passed.


## Controlled local aggregate-trade gap recovery

Added `src/bot/aggregate_trade_recovery.py` and `scripts/recover_aggregate_trade_gap.py`. Recovery is limited to one explicitly specified interval of at most 20,000 IDs. It fetches public Binance REST pages (max 1,000), validates the complete ID sequence and all normalized trade fields before writing, and never commits partial pages. Default is dry-run; local SQLite writes require explicit `--apply`. Existing IDs, short source pages and malformed/mismatched responses fail closed. It does not target PostgreSQL/Railway and has not been run on production data.

CI #1278 (run ID `50521022413`, commit `c7ba6ad5f4b759910ec4df931dd20166ada0e857`) completed SUCCESS: 759 tests passed; Ruff, SQLite/PostgreSQL, encrypted backup/restore, Compose validation and DEMO/Compose smoke all passed.


## 2026-12-19 — Audit page-integrity hardening and concurrency limitation

The latest audit test change adds explicit cases for a disappearing/empty page and duplicate or out-of-order IDs. Both must return `inconsistent`, never `complete`. CI run `50525354949`, commit `375056751783bc180db106b980481b577f7b8bdd`, completed SUCCESS: **764 tests passed**, Ruff passed, SQLite/PostgreSQL, encrypted backup/restore, Compose validation, isolated DEMO smoke and full Compose smoke all passed.

A code review identified a remaining consistency boundary: bounds and keyset pages are currently read through separate storage sessions, so the scan is not one repeatable-read snapshot. The operator runbook now explicitly requires stopping every writer to `aggregate_trade_records` for the symbol (live collectors, recovery jobs, backfills and maintenance) for the entire scan. Read-only SQLite mode does not block concurrent writers. If writers cannot be stopped, the report must not be treated as a definitive snapshot.

Next engineering task: design and test a single-transaction snapshot scan with backend-specific isolation guarantees, without enabling a PostgreSQL/Railway operator path or touching production. Historical scope remains the persisted min-to-max ID interval only; exchange-history boundaries are not proven.


## 2026-12-19 — Single-snapshot aggregate-trade audit

The historical aggregate-trade ID audit now reads its bounds and all keyset pages through one storage connection and one stable transaction snapshot. SQLite explicitly starts a read transaction before the first SELECT (including WAL mode); PostgreSQL uses `REPEATABLE READ` and `READ ONLY`. A file-backed SQLite/WAL regression test deletes an ID from a concurrent writer after the first page and verifies that the audit snapshot still sees the original ID while a fresh transaction sees the deletion. The API remains read-only and the operator CLI remains local-SQLite-only; no Railway/PostgreSQL operator path was added.

CI #1291 (run ID `50531297696`, commit `188138774cfad73a191db10c8be9fde1b6e47838`) completed **SUCCESS**: SQLite/PostgreSQL tests, lint, shell/JavaScript syntax checks, encrypted backup/restore, Compose validation, isolated DEMO configuration, DEMO smoke and full Compose smoke all passed. CI #1290 exposed a method-placement defect (764 passed, 1 failed); it was corrected before #1291. The audit still covers only the persisted minimum-to-maximum ID interval and does not prove complete exchange history. Recovery/apply still requires writer coordination; this snapshot guarantee applies to the audit scan only. No Railway services or production data were accessed, and AI Hub remains paused.


## 2026-12-19 — Aggregate-trade audit page-size contract

A final bounded-scan review found that the audit trusted the storage adapter to honor the requested page size. The scanner now rejects an oversized page as `inconsistent` before counting any IDs, so a faulty adapter cannot silently exceed the configured per-page work bound or produce a false complete report. A dedicated regression test verifies fail-closed behavior and zero IDs counted from the invalid page. This is a local algorithm/test change only; no database, Railway service, production data, recovery path or execution component was touched. CI result will be recorded after the new commit completes.


## 2026-12-19 — Aggregate-trade audit CLI error sanitization and CI #1298

Reviewed the local SQLite-only operator CLI and its integration tests. Filesystem, invalid-path/input and unsupported-runtime failures now return stable sanitized JSON messages; unexpected database/driver errors remain generic. This avoids leaking local database paths or low-level driver details in operator output. Added regression tests for directory input and a corrupt SQLite file. CI #1298 (run `50533972462`, commit `a200e7d406c03270d99ed85d2c5bf36fa581d4f8`) completed SUCCESS. The CLI remains read-only, local-SQLite-only and unconnected to API/Railway. No production data, Railway service, recovery operation or trading runtime was accessed. AI Hub remains paused.


## 2026-12-19 — Order-book quiet-period sampling — CI #1305

Market-data reliability review found that the order-book collector treated a period without depth deltas as stale after the event-age threshold, even if the WebSocket remained connected and the synchronized book was unchanged. Separated event freshness from transport idleness: snapshots continue at the configured sample interval during a quiet period; a longer independent idle timeout triggers reconnect if the stream remains silent. Added regression tests for quiet-period sampling after snapshot bridging and invalid timeout configuration. CI #1305 (run `50535608265`, commit `07cd9a634cd80c3b56d4593e508104bfa7239da5`) completed SUCCESS. No Railway, production, or trading runtime was touched. AI Hub remains paused.


## 2026-12-19 — Bounded one-minute candle gap recovery — CI #1312

Implemented targeted recovery for missing 1-minute candle timestamps. The collector identifies gaps at the persisted-history boundary and within the latest fetched batch, groups adjacent missing minutes into exact ranges, and requests only those ranges from Binance. Recovery is bounded to five missing candles per collection pass. A response is accepted only if the count and ordered open timestamps exactly match the expected opens and every row has the requested symbol and `1m` interval. Incomplete, malformed or out-of-range responses fail closed: source quality remains `degraded`, and the failure is recorded. The original valid fetched candles may still be persisted, but the collector does not claim the gap was repaired.

Added mocked-provider tests for successful persisted-boundary repair, exact request bounds, incomplete-source behavior and compatibility/fail-closed behavior for lightweight test adapters. CI #1312 (run ID `50537580342`, commit `121295ee36576ccaecf9832a8a8fecd159d01d6b`) completed SUCCESS. All workflow stages passed, including SQLite/PostgreSQL tests, lint, encrypted backup/isolated restore, Compose validation and DEMO/full Compose smoke tests.

Verification is repository/CI-only. No live Binance soak, Railway/production database access, deployment, collector runtime, paper execution or trading operation was performed. AI Hub remains paused. Next priority is review of candle recovery edge cases and cross-checking candle, aggregate-trade and order-book freshness/continuity metrics.


## 2026-12-19 — Empty candle batch fail-closed guard — CI #1315

A further candle audit found that an empty provider response could pass the continuity analyzer as `contiguous` and be reported as `ok`. The collector now rejects an empty kline batch before history comparison or persistence, marking that symbol's source `error`. Added a regression test asserting zero persisted candles and a non-healthy source status. CI #1315 (run `50538803071`, commit `ba7cd993142c2ced19a5ac2c48d4ecf2f35205b5`) completed SUCCESS.

This was verified only with mocked provider/test-store inputs in GitHub CI. No live Binance feed, Railway/production service, collector runtime, paper execution or trading operation was used. AI Hub remains paused.



## 2026-12-20 — Order-book duplicate-message sampling starvation fixed — CI #1336

Investigation of the order-book test hang isolated a real control-flow defect: the stream loop used `continue` for already-applied duplicate depth update IDs, bypassing the periodic sample check. A stream that repeatedly replayed duplicates could therefore stop producing scheduled book samples despite continued message receipt. The loop now ignores duplicate sequence updates without skipping the sample callback. Transport liveness is tracked from valid received depth messages, including duplicates; freshness validation remains strict for new sequence updates.

The full CI #1336 (run ID `50551413233`, commit `7f5c0b415caaa8710b2f7741ab0a47a1b03ee88b`) completed SUCCESS. All workflow stages passed: SQLite/PostgreSQL tests, lint, shell and portal JavaScript syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke and full Compose smoke. This is repository/CI evidence only. No live Binance soak, Railway/production access, deployment, collector runtime, paper execution or trading operation was performed. AI Hub remains paused. Next priority is to continue the read-only code audit of cross-feed freshness, continuity and consistency for trades, candles and order-book data.


## 2026-12-20 — Cross-feed candle/trade timestamp consistency — CI SUCCESS

The read-only market-data audit found that the quality gate did not compare the latest aggregate-trade timestamp with the latest observed/closed timestamp of the 1-minute candle feed. Added a fail-closed cross-feed check: when the latest trade is more than one second newer than the candle timestamp, quality is unhealthy (`bitcoin_candle_lags_latest_trade`); a missing or invalid candle timestamp is also unhealthy (`bitcoin_candle_close_timestamp_missing_or_invalid`). UTC-aware timestamp parsing is used. Regression tests cover both a 60-second candle lag and missing timestamp; the healthy soak fixture was updated to include the candle timestamp rather than weakening the new guard.

CI run `50553838251`, commit `f76ea6206b122c4a4a7e25d28decb24fca515d92`, completed SUCCESS. All stages passed: SQLite/PostgreSQL tests, lint, operational shell and portal JS syntax, encrypted backup/isolated restore, Docker Compose validation, isolated DEMO smoke and full Compose smoke. This is repository/CI evidence only; no live Binance soak, Railway/production access, deployment, collector runtime, paper execution or trading operation was performed. AI Hub remains paused.

Next audit focus: aggregate-trade ID continuity/duplicates and remaining cross-feed identity/time semantics. Do not interpret this timestamp gate as proof of full feed completeness or live-market synchronization.


## 2026-12-20 — Independent Cloudflare R2 backup implementation — code/CI verified, cloud activation pending

Added a daily Cloudflare Worker Cron backup design independent of GitHub Actions scheduling. Worker source: `cloudflare/worker-source-backup/src/index.js`; deployment configuration: `wrangler.source-backup.toml`. It reads the latest commit on `foundation/modular-bot`, downloads the exact public source snapshot, computes SHA-256, and writes a dated archive plus manifest to a private R2 bucket. Cron is configured for 03:05 UTC. If the age-encrypted private configuration object `project/private-secrets.age` exists in R2, the Worker copies it into each daily snapshot as ciphertext; it never decrypts or logs credentials. This daily source snapshot does not contain Git history.

A supplementary manual GitHub Actions workflow on the default branch creates a full-history Git bundle, encrypts the recovery package with age, uploads only ciphertext and checksum to R2, and verifies remote objects. It supports a base64 age-encrypted private configuration archive in GitHub Actions secret `PRIVATE_SECRETS_ARCHIVE_B64`, then stores the same encrypted object in R2. The age private identity must remain offline; plaintext passwords, seed phrases, private signing keys and wallet keystores must not be committed or sent in chat. Wallet signing material remains offline/outside this cloud archive.

CI run `50557064020`, commit `35fadc9584b8a110634b40114990ffd3973dea54`, completed SUCCESS: 777 tests passed, lint passed, encrypted backup/isolated restore passed, Compose validation passed, isolated DEMO smoke and full Compose smoke passed. The Worker also passed local mocked smoke checks for source-only and encrypted-secrets-copy paths.

**Activation is not complete:** no Cloudflare bucket has been created or connected, no Worker has been deployed, no Actions secrets or private configuration archive have been entered, and no real R2 upload or restore drill has occurred. The first verified upload and isolated restore are required before claiming that an off-site backup exists. No Railway/production access, deployment or trading operation was performed. AI Hub remains paused.


## 2026-12-20 — Fractional trade-freshness boundary correction

A read-only review of the market-data quality path found that `_trade_flow_payload` converted trade age to an integer before applying the 30-second stale threshold. A trade aged 30.9 seconds was therefore reported as 30 seconds and `fresh`, despite the strict freshness contract. The API now preserves fractional seconds and marks any age greater than 30 seconds stale. Added an API regression at 30.9 seconds and a quality-gate regression proving fractional stale ages are blocked.

This is a deterministic code/test change only. It does not start collectors, Paper Observer, Risk Runtime, PaperExecutionController, strategies, Railway, or live execution. CI verification is pending for this commit; no live feed or production data was accessed. AIH remains paused.


## 2026-12-20 — Fractional timestamp freshness audit

- CI for commit `a32712d3832d5b0f2a0aaf6877a4b41a51d86ad5` completed successfully: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup restore, Compose validation and isolated smoke tests all passed.
- Follow-up review found the same fractional-second truncation pattern in several read-only market-data and heartbeat freshness checks. Comparisons now use unrounded elapsed seconds while the human-facing age field remains integer seconds.
- Added regression coverage for the BTC candle staleness boundary and protection-source freshness boundary.
- Scope remains read-only. No live execution, collectors, Paper Observer, Risk Runtime, Railway or production deployment was started. AIH remains paused.


### CI follow-up — protection-source fractional boundary

- The first CI run for `dce9fc8a11abb0aa922a1e88a11db7b3ac5f4e9c` caught one remaining integer truncation in `_protection_source_state`; 780 tests passed and the new boundary test failed as expected.
- Corrected the helper to compare the unrounded elapsed seconds. The public age display remains integer seconds.
- Re-run CI is required before this correction is considered verified.


## 2026-12-20 — Independent market-data and market-integrity source review

Reviewed the current provider adapters, BTC quality contract, market-flow analytics, README and existing audit. The BTC quality contract still accepts only a Binance Spot BTCUSDT L2 observation (`binance` / `binance_spot_diff_depth`). CoinGecko and DeFiLlama adapters exist, but they do not constitute independent raw BTC trade/L2 failover. DeFiLlama stablecoin prices and most TVL token valuations may share CoinGecko price inputs, so they must not be double-counted as independent price votes.

Added `docs/INDEPENDENT_MARKET_DATA_AND_INTEGRITY.md` with a source-family review and staged adoption policy: Coin Metrics/CME CF/Kaiko/CoinDesk Data for benchmarks and market quality; Glassnode/CryptoQuant/Coin Metrics for on-chain context; CFTC/CME and specialist derivatives data for positioning; DeFiLlama/THORChain/DEX Screener for protocol and pool context; mempool.space/self-operated node telemetry for Bitcoin network conditions; and official macro/regulatory sources for event risk.

The document establishes source-lineage and dependency-graph requirements, separates spot/perpetual/benchmark/on-chain evidence, handles USDT/USD basis, mandates append-only corrections and fail-closed unresolved conflicts, and treats manipulation indicators as probabilistic. It explicitly records licensing, revision, coverage and latency caveats. No provider subscription, API key, new runtime, Railway action, Paper Observer, strategy or execution path was enabled. This is a research/architecture documentation change only; provider integration and live data validation remain future work.


## 2026-12-20 — independent source lineage foundation

Added a provider-neutral, pure read-only contract in `src/bot/market_data_sources.py` and deterministic tests. It records declared upstream roots, source identity, event/receive/persist timestamps, positive price, raw-payload digest and revision. The conservative quorum excludes stale/future observations and unknown lineage; provider observations with overlapping upstream roots cannot increase the independent count. It reports median and dispersion only as diagnostics.

Five target BTC venue feeds are now explicitly scoped for future adapter work: Binance, Coinbase, Kraken, OKX and Bybit. This is not a live multi-venue integration. Existing collector and BTC quality gate remain Binance-specific; no runtime, Railway, Paper Observer, risk runtime or execution path was started. Bybit adapter design must handle its own snapshot/delta reset and update-ID rules and keep standard and RPI book visibility distinct.


## 2026-12-20 — Append-only market research evidence storage foundation

Added migration `0027_market_research_evidence` and `bot.market_research_storage`:
- source lineage/licence/methodology registry is versioned and immutable;
- raw spot observations require a registered source version and an instrument in its declared scope, preserve event/receive/persist times, sequence/trade identity, original JSON payload and SHA-256, and deduplicate exact replays;
- derivatives are explicitly excluded from this first spot observation store;
- anomaly events are immutable and can be reviewed through a separate append-only review table; anomaly labels are not treated as proof of manipulation;
- research claims are versioned and retain source references and counterarguments;
- source latency summary reports a bounded sample size and truncation rather than implying complete uptime or feed coverage.

This is storage/schema and test groundwork only. No collector, API route, Railway deployment, background process, Paper Observer, strategy, risk runtime or execution path was enabled. Raw payload retention and capacity must be measured and a retention/backup policy approved before any collector is authorized.
