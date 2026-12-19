# Read-only BTC Market-Data Soak Runbook

**Status:** implementation and fixture-based CI checks complete; no external-feed soak has been run.

## Purpose and scope

The harness in `src/bot/market_data_soak.py` checks the existing read-only API endpoints:

- `GET /v1/system/status`
- `GET /v1/market/flow-analytics/BTCUSDT`

It reuses `MarketDataEvidenceProvider`. It does not create a collector, connect directly to Binance, start Paper Observer, or submit strategy proposals.

## Safety controls

- Disabled by default. The CLI returns without network access unless `MARKET_DATA_SOAK_ENABLED=true`.
- Requires an explicit `MARKET_DATA_API_BASE_URL`; no URL or credentials are hard-coded.
- Maximum 1,000 cycles; interval is limited to 0–3,600 seconds; each endpoint timeout is limited to 0.1–30 seconds.
- Cancellation is graceful and returns the partial summary.
- Only bounded reason codes, cycle duration and source-age metrics are retained. Full API payloads and provider exception text are not retained or logged.
- No imports/calls to strategy adapters, Risk Runtime, PaperExecutionController, PaperBroker, paper-ledger writes, account clients or live-order interfaces.
- No risk-audit events, strategy intents, paper fills or portfolio mutations can be created by this harness.

## Configuration

Defaults:

| Variable | Default | Allowed range / meaning |
|---|---:|---|
| `MARKET_DATA_SOAK_ENABLED` | `false` | Must be explicitly set to `true`, `1` or `yes` |
| `MARKET_DATA_API_BASE_URL` | unset | Explicit HTTP(S) API base URL |
| `MARKET_DATA_SOAK_MAX_CYCLES` | `10` | 1–1,000 |
| `MARKET_DATA_SOAK_INTERVAL_SECONDS` | `15` | 0–3,600 |
| `MARKET_DATA_SOAK_REQUEST_TIMEOUT_SECONDS` | `5` | 0.1–30 seconds |
| `BTC_FEED_PROBE_CONCURRENT_SOAK_ENABLED` | `false` | Explicit opt-in to run API soak inside the collector process lifetime |
| `BTC_FEED_PROBE_SOAK_START_DELAY_SECONDS` | `3060` | 0–3,300 seconds after collectors start; schedule must finish at least 30 seconds before probe shutdown |

## Start procedure — approval required

Do not perform an external-feed soak until the user has separately approved the run and the API route/network access has been reviewed. Do not activate this on Railway as part of routine development.

After approval, use a verified internal API URL. Do not create a public API domain merely for the soak.

```bash
export MARKET_DATA_SOAK_ENABLED=true
export MARKET_DATA_API_BASE_URL="https://<approved-internal-api-host>"
export MARKET_DATA_SOAK_MAX_CYCLES=10
export MARKET_DATA_SOAK_INTERVAL_SECONDS=15
export MARKET_DATA_SOAK_REQUEST_TIMEOUT_SECONDS=5

python -m bot.market_data_soak
```

If the base URL is unavailable or access is not approved, do not run the command. No endpoint URL is currently configured in this runbook.

## Corrected concurrent orchestration

The BTC probe can now start the API evidence soak as an asyncio task inside the same process lifetime as the three collectors. It never schedules a post-shutdown soak. The default remains disabled.

For an approved 60-minute run, use one continuous probe process rather than two 30-minute processes followed by a separate soak:

```bash
export BTC_FEED_PROBE_ENABLED=true
export BTC_FEED_PROBE_DURATION_SECONDS=3600
export BTC_FEED_PROBE_CONCURRENT_SOAK_ENABLED=true
export BTC_FEED_PROBE_SOAK_START_DELAY_SECONDS=3060
export MARKET_DATA_SOAK_ENABLED=true
export MARKET_DATA_API_BASE_URL="http://<verified-private-api-host>"
export MARKET_DATA_SOAK_MAX_CYCLES=10
export MARKET_DATA_SOAK_INTERVAL_SECONDS=15
export MARKET_DATA_SOAK_REQUEST_TIMEOUT_SECONDS=5

python -m bot.btc_feed_probe
```

The soak starts after 51 minutes, while BTCUSDT aggregate trades, depth and candles are still running, and has an enforced time budget to finish at least 30 seconds before the 60-minute collector deadline. The schedule is rejected before launch if the configured delay/cycle/interval/request budget cannot fit. A soak error is visible in the probe log and fails the bounded run; it is not silently treated as a successful test. The internal API URL must be verified and approved for the test environment; do not expose a public domain for this purpose.

The previous Railway run did not validate this corrected orchestration: its final soak started after both collectors had stopped. This code change is preparation only. It has not been run on Railway, and does not authorize or trigger another external-feed test.

## Stop procedure

- Press `Ctrl+C` in the terminal. The current request is cancelled and a partial summary is returned.
- The process does not persist market payloads or trade state; stopping it does not require ledger reconciliation.
- If cancellation does not complete promptly, terminate the local process and investigate the request client/network path before any retry.

## Status interpretation

- **healthy:** all required evidence checks pass for that cycle.
- **degraded:** endpoints responded, but one or more source-quality checks failed (for example stale, incomplete or malformed market evidence).
- **blocked:** an endpoint fetch/timeout or an unexpected cycle failure prevented a trustworthy check.

Each cycle includes bounded reason codes and age values for trade, trade heartbeat, order-book sample and order-book heartbeat. A healthy result is an observation of feed quality only; it is not a strategy signal, execution permission, or evidence of profitability.

Exit codes: `0` all completed cycles healthy (or the CLI was disabled); `1` at least one degraded/blocked cycle; `2` invalid configuration.

## Abort conditions

Stop and do not retry automatically if:

- endpoint access unexpectedly becomes public or authentication/network boundaries are unclear;
- repeated blocked results, malformed source identity or unexpected future timestamps appear;
- the process logs raw provider payloads, secrets, or unexpected trading-related activity;
- the run would require enabling the collector, Paper Observer, a strategy loop or any execution service.

## Verified status

- CI #1118 (run ID `50400511906`): SUCCESS — 640 tests, Ruff, encrypted backup/restore, Compose validation, isolated DEMO smoke and full Docker smoke.
- Tests use deterministic fixtures/fake fetchers only.
- No external-feed soak has been run; no Railway deployment/configuration changed; no collector, soak process or Paper Observer was started; no paper fill or real-money trade occurred.


## Live Railway probe result — 2026-12-19

A private Railway verifier (not the Python CLI) performed four cycles against the existing endpoints.

- `btc-readonly-api-soak` — VERIFIED: both endpoints returned HTTP 200 JSON on all four cycles.
- `btc-feed-freshness-gate` — FAILED: `storage=ready`, `live_execution_enabled=false`, but BTC trades, trade heartbeat, order-book sample and order-book heartbeat were all `unknown`; all source ages were null.
- This indicates that the API and database are reachable, but no current BTC feed evidence is present. It does not prove a healthy external feed and does not count as running the Python soak harness.
- API deployment: `a0813f06-68a6-4b34-9d35-562331365369`, code commit `8b6e3ac7`; no public domain.

**Next approval gate:** separately authorize starting the existing read-only Binance market-data collectors on Railway. After they are running and their heartbeats/data appear, run the bounded Python harness described above. No strategy, Paper Observer, paper execution or live orders are included in that approval.


## Live Railway BTCUSDT probe result — 2026-12-19

A separately approved, bounded read-only worker ran for 900 seconds in Railway's Amsterdam region.

- Worker service: `btc-feed-probe`, deployment `64990cf7-0cb5-4fb8-a9d8-ebcdcc3748c2`, source commit `385a3d47f552365e8030708ac8a89362809f4a4e`.
- It ran only the existing BTCUSDT aggregate-trade and sequence-checked order-book collectors. It did not run candles, news, THORChain, other symbols, Paper Observer, strategies or execution.
- The worker reached its duration limit at 2026-12-18 23:10:12 UTC and closed its DB connection at 23:10:17 UTC.
- The 10-minute hold verifier for contiguous persisted BTCUSDT aggregate-trade history passed. The 10-minute hold verifier for fresh sequence-synchronised BTCUSDT order-book samples also passed. Both used the existing internal API and returned HTTP 200 throughout their holds.
- The Python harness was run for four cycles against a temporary current-code API mirror after the worker had stopped: 0 healthy, 4 degraded, 0 blocked. Reasons included missing candle evidence and stale stream/heartbeat/sample evidence after shutdown, plus the order-book full-readiness status. This run does not count as a successful full freshness soak because it began after the collector was stopped.
- The full evidence gate also requires a fresh candle source. The order-book liquidity-history status remains `warming_up` until at least 200 samples spanning 2,700 seconds (45 minutes) are available. A 15-minute probe cannot satisfy this calibration threshold.
- API reporting fix: use the persisted `OrderBookSample.last_update_id` database column rather than assuming `payload.lastUpdateId`. Commit `b9a33c66c3dd67ad8f4f24e9a3205af7dc5bd9ed`; CI #1122 passed.
- Temporary worker and temporary API mirror were deleted. Existing Railway `api` and `Postgres` services remain; their configuration was not changed. No public domain, Paper Observer, strategy, paper fill or real order was created.
- Temporary service usage was approximately $0.0012 combined; Railway showed $5 trial credit balance and $0 current/projected bill.

**Result:** the two source-specific 10-minute checks passed, but the Python full evidence harness did not pass. Do not bypass missing candle evidence, stale heartbeat/sample checks or the 45-minute liquidity-history calibration. Any additional collector run, especially one that adds candles or extends the duration, requires its own explicit approval.


## Corrected next-run design — implementation preparation

The first bounded Railway probe confirmed the trade and order-book streams independently, but the combined Python harness was started only after the collector had stopped. A 2,700-second span at the normal 15-second cadence yields about 181 samples. The 3,600-second probe window yields up to 240 samples (the API's history cap), spanning about 3,585 seconds. This meets the unchanged 200-sample / 2,700-second requirements without changing the normal sampling cadence.

The dedicated BTCUSDT probe has therefore been prepared to:
- run only BTCUSDT aggregate trades, sequence-synchronised order-book depth, and BTCUSDT 1-minute candles;
- retain the normal 15-second order-book sample interval; the 3,600-second run fills up to 240 samples, spanning about 3,585 seconds;
- refresh candles using the existing Binance kline client every 15 seconds, without invoking THORChain, news, stablecoins, or other symbols;
- allow a maximum 3,600-second run, leaving margin beyond the 2,700-second history window and filling the API's 240-sample history window;
- run the Python read-only harness concurrently against the existing internal API while all three sources are active;
- retain all freshness, continuity, sequence, and liquidity-history gates unchanged.

For the next approved run, start the current-code temporary API mirror first, then start the 3,600-second BTC-only worker. At approximately elapsed second 3,060 (51 minutes), while the worker is still active, start the Python harness for 10 cycles at 15-second intervals. This leaves about nine minutes before the worker's hard stop, providing ample margin for bounded endpoint requests; if the harness has not completed before shutdown, mark the run inconclusive rather than accepting stale final cycles.

**Not yet authorized or executed:** no 60-minute Railway worker, API mirror, or external-feed soak has been started. The previous approval covered only the 15-minute probe. This preparation changes code only; a separate explicit approval is still required before the longer Railway run.


## 60-minute BTCUSDT read-only feed probe — result and next diagnostics (2026-12-19)

- The separately approved 60-minute run collected BTCUSDT aggregate trades, sequence-checked diff-depth and one-minute candles. The concurrent 10-cycle API soak returned 0 healthy, 10 degraded and 0 blocked cycles; the data-quality gate did not pass.
- Candle polling and the initial REST depth snapshot returned HTTP 200, but aggregate-trade stream freshness/continuity/heartbeat and order-book validity/stream/sample readiness did not qualify. The root cause is not confirmed; the temporary logs were insufficient to distinguish transport, payload/sequence, persistence or freshness-gate failures.
- All temporary Railway services (feed worker, read-only API mirror and soak verifier) were deleted. The existing API and PostgreSQL services were left unchanged. No collector remains running and no Paper Observer, strategy, Risk Runtime, PaperExecutionController, paper execution or live orders were started.
- The Binance Spot stream clients now log connection attempt/open, first received depth event, REST snapshot update ID, successful snapshot bridge, event/sample counters, latest update ID, and clean aggregate-trade stream end. These diagnostics are structured and bounded; they do not log credentials or full payloads.
- Regression tests verify the new lifecycle logs. CI #1133 (50423629572) and documentation follow-up CI #1135 (50424319195) both passed with 645 tests and Ruff; #1135 also passed backup/restore and all Compose smoke checks.

**Next approval gate:** do not repeat the Railway run automatically. First review the new diagnostics in a separately approved, bounded read-only test. Keep all strategy and execution paths disabled.

## Aggregate-trade reconnect recovery — implementation audit (2026-12-19)

- On each established Binance Spot aggTrade WebSocket connection, the reader starts buffering validated live events before the recovery callback runs.
- When a persisted aggregate-trade ID exists, the collector requests public REST `/aggTrades` pages beginning at the next ID. Each page is bounded to 1,000 rows; each row is normalized and checked against the exact expected next ID before it is queued for persistence.
- Recovery is capped at 20 pages (20,000 rows) per connection. If the cap is exhausted, a page is malformed, the first ID differs from the requested ID, or any ID is missing, recovery fails closed and the supervisor reconnects with backoff. HTTP 429/5xx and transient transport failures have bounded retries.
- Buffered WebSocket events at or below the recovered high-water ID are discarded as overlap. The next event must be exactly high-water + 1; a live gap fails the connection rather than being silently accepted.
- REST rows use exchange trade time for both trade_time and event_time because the REST response does not provide the WebSocket event timestamp. Source provenance remains `binance_spot_aggtrade_rest`; only accepted live WebSocket events count toward the two-event live-heartbeat promotion rule.
- Heartbeat remains `starting` after REST recovery until at least two accepted live events have arrived and the rolling flow window is contiguous. A handled disconnect marks the connection inactive immediately; a delayed batch flush cannot promote it back to healthy.
- CI #1159 (run ID 50484375596, commit `dd953c95b18cc740578254e3cfb6af1a1759511f`) completed SUCCESS. SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Compose validation and both DEMO/full Compose smoke checks all passed.

### Explicit limitations and live verification gate

- Recovery resumes from the latest persisted aggregate-trade ID. It does not scan for interior historical holes whose IDs are lower than that latest ID. A separate bounded historical audit/repair mechanism is still required if that guarantee is needed.
- If no persisted ID exists, the first live session establishes its baseline from WebSocket data; this path does not backfill an arbitrary initial history window.
- The 20-page cap is a fail-closed safety bound, not a guarantee that every outage duration can be recovered. An outage requiring more than 20,000 aggregate trades requires operator review; the collector must not silently skip ahead.
- Automated tests prove deterministic recovery, overlap handling, page boundaries, live-tail continuity and degraded heartbeat behavior. They do not prove sustained connectivity, provider availability, database performance or recovery under a real exchange outage.
- No Railway deployment or external-feed test was performed for this implementation. A separately approved, read-only Railway run is still required before treating reconnect recovery as operationally verified. No strategy, Paper Observer, Risk Runtime, paper execution or live orders are included.


## Aggregate-trade reconnect recovery — operational gate update (2026-12-19)

The recovery path is implemented and its automated checks are green, but it is not yet operationally verified against a real WebSocket interruption.

- CI #1159 (run ID `50484375596`) and CI #1161 (run ID `50486295087`) completed SUCCESS. The latter also validates the time-relative BTC candle test fixture; no production freshness threshold was changed.
- During a reconnect, the collector buffers live events, requests REST aggregate trades from the next persisted ID, validates exact sequential IDs, persists recovered pages, discards buffered overlap and requires the live tail to continue at the next ID.
- Hard bounds: 1,000 records/page and 20 pages (20,000 records) per connection. If the bound is exhausted or a sequence mismatch occurs, recovery fails closed; it must not skip forward silently.
- Coverage limitation: this repairs forward gaps after the latest persisted ID, not arbitrary older interior holes below that ID. A separate historical audit/repair feature would be needed for that stronger guarantee.
- Heartbeat promotion requires an active WebSocket connection, at least two accepted live events on that connection and contiguous rolling coverage. After a handled disconnect, a delayed batch flush cannot restore healthy status.
- Automated tests do not establish provider availability, sustained connectivity, database performance under a real interruption or recovery from a real exchange disconnect.

**Next external gate:** only after separate explicit approval, run the existing bounded BTCUSDT read-only worker with the Python evidence harness overlapping the active collectors; capture the lifecycle/recovery logs and require the unchanged data-quality gates to pass. Do not start strategies, Paper Observer, Risk Runtime, paper execution or live orders.


## 2026-12-19 — REST/WS replay conflict fix and retest gate

A prior Railway diagnostic reached successful REST recovery (23 aggregate trades recovered) and initial order-book/candle activity, but stopped when the same aggregate trade ID arrived again from WebSocket with a different event timestamp and source label.

- Root cause: REST `/aggTrades` has no event-time `E`; normalization uses trade time as a fallback. The prior storage hash included both this fallback and transport source, so a valid WebSocket replay looked like a conflicting trade.
- Fix: hash economic identity only (symbol, aggregate ID, price, quantity, quote quantity, trade time, aggressor side). Matching WebSocket replay upgrades the stored source and event time. Economic-field mismatches still fail closed.
- Regression: REST-first insert, REST replay, WebSocket replay/upgrade, and conflicting quantity rejection.
- CI #1165 (run ID `50493186250`) passed all workflow stages including SQLite/PostgreSQL tests, lint, backup/restore, Compose and DEMO/full smoke.
- The Railway attempt was not a 60-minute pass. The runner and test PostgreSQL service were deleted; detached-volume deletion was submitted and was still applying at last check. Production API/PostgreSQL were untouched.

**Retest gate:** first verify the temporary detached volume is gone and the temporary project is clean. Then run the read-only BTCUSDT test again with isolated PostgreSQL, including a forced collector restart/recovery and the existing 10-cycle final soak verifier. No strategy, Paper Observer, Risk Runtime, paper execution or order path.


## BTC candle continuity gate — implementation update (2026-12-19)

The read-only system-status response now includes recent 1-minute candle continuity evidence from the five most recent persisted BTCUSDT candles: continuity status, sample count, gap count and future-dated status. The common market-data quality gate requires at least two ordered samples, zero interval gaps and no future-dated candle timestamps, in addition to the existing candle freshness, aggregate-trade continuity/heartbeat, and sequence-synchronised order-book freshness checks. Candle age is measured from candle open time, consistent with the system-status contract for an in-progress kline. Duplicate, out-of-order or missing minute buckets are classified as continuity gaps. The soak report keeps age measurements separate from diagnostic counts.

CI #1267 (run ID `50515015637`, commit `4e206e705981c9f4a0472f8787d6c9d0e4820728`) completed SUCCESS: 737 tests passed, Ruff passed, SQLite/PostgreSQL test execution, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke and full Compose smoke all passed.

This is code and fixture validation only. The previous 60-minute Railway run remained degraded (0 healthy / 10 degraded cycles); root cause was not established. The later concurrent-soak orchestration and diagnostic logging improvements have not been re-verified on Railway. No new Railway run, deployment, collector, Paper Observer, strategy or execution path was started.
