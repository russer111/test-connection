# Read-only DEMO Runtime Integration Audit — 2026-12-19

## Purpose

Record the verified boundary between the existing read-only market-data collectors, market-data quality evidence, the Paper Controller and the Paper Observer. Define the next safe implementation stage without enabling any runtime.

## Current components

| Component | Verified responsibility | Does not do |
|---|---|---|
| `run_collector()` | Supervises read-only Binance Spot order-book and aggregate-trade streams, candle polling, THORChain/stablecoin snapshots and news ingestion | Does not create strategy intents or execute trades |
| `MarketDataEvidenceProvider.collect()` | Fetches system status and flow analytics through injected async functions; builds a fail-closed quality report; binds the exact `MarketObservation` as `report.market_observation` | Does not own API credentials, start collectors or authorize execution |
| `PaperExecutionController.execute_once()` | Accepts one explicit strategy proposal and market/risk context; reconciles paper accounting; persists a risk decision; invokes the guarded PaperBroker and paper ledger | Does not run a background strategy loop or connect to an exchange order API |
| Paper Observer scheduler | Performs read-only mark-to-market observations for an existing configured virtual portfolio/run | Does not generate strategy proposals or place simulated fills |
| `python -m bot` | Validates the YAML mode and logs the safe starter state | Does not supervise the collector, evidence provider, strategy or Paper Controller |

## Verified integration gap

The codebase does not yet contain an autonomous chain connecting:

`market ingestion → API source-health endpoints → MarketDataEvidenceProvider → strategy adapter → PaperExecutionController`

The evidence provider already binds a `MarketObservation` into the report; the missing piece is a deliberately controlled caller and strategy loop. There is no approved autonomous strategy adapter. A healthy feed must never, by itself, create a trade intent.

## Implemented stage: read-only soak harness

The opt-in harness is implemented in `src/bot/market_data_soak.py`.

- It polls only the existing read-only `/v1/system/status` and `/v1/market/flow-analytics/BTCUSDT` endpoints and reuses `MarketDataEvidenceProvider`. It does not create a parallel collector.
- It is disabled by default. The CLI requires `MARKET_DATA_SOAK_ENABLED=true` plus an explicit `MARKET_DATA_API_BASE_URL`; it is not launched by the API, `python -m bot`, collector or Railway.
- Fetch functions are injected; per-request timeouts, cycle count and interval are bounded; cancellation returns a partial summary.
- Each cycle is classified as healthy, degraded or blocked. The summary retains bounded reason codes, duration and source ages for trades, trade heartbeat, order-book sample and order-book heartbeat. Raw provider payloads and exception text are not retained or logged.
- The harness has no execution, ledger, strategy, risk-audit, exchange-account or live-order dependencies. It cannot create fills, intents, risk events or portfolio mutations.
- Eight focused fixture tests cover healthy/degraded/malformed payloads, endpoint failures and timeouts, cancellation, bounds, disabled-by-default behavior and absence of execution dependencies.

## Acceptance and next gates

1. Implementation and fixture tests are complete.
2. CI #1118 (run ID `50400511906`) passed: 640 tests, Ruff, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke and full Docker smoke.
3. The dependency boundary was checked in source and guarded by a regression test. The harness imports only the existing evidence provider and HTTP client; it does not import execution modules.
4. The operational runbook is `docs/READ_ONLY_MARKET_DATA_SOAK_RUNBOOK.md`.
5. No external-feed soak has been run. Review the runbook and network/API access, then obtain separate explicit approval before any external-feed soak. No Railway activation, collector startup or Paper Observer run is implied.
6. Only after sufficient read-only soak evidence should a separate paper-strategy integration be designed. It must require an explicitly approved strategy, complete portfolio inputs, exact market-observation binding, idempotency and independent risk gates.

## Latest verified code state

- Repository: `russer111/test-connection`
- Branch: `foundation/modular-bot`
- Code HEAD: `a0953563c57b1f9e264974385a7daa866c249869`
- CI #1118, run ID `50400511906`: completed SUCCESS; job `test` SUCCESS (640 tests, Ruff and all workflow smoke/backup/configuration checks).
- CI #1116, run ID `50399875876`: completed SUCCESS; job `test` SUCCESS.
- The latest code changes add the read-only soak harness and bounded source-age summaries; earlier Binance REST/WebSocket depth update identity validation remains in place.
- No live Binance soak, external-feed soak, Railway configuration change, collector activation, Paper Observer run or real-money execution has occurred.

This audit describes repository structure and CI evidence only. It is not proof of live-feed availability, production readiness or profitability.


## 2026-12-19 — Railway private endpoint probe

- Verifier `btc-readonly-api-soak` (`d1ea4843-3311-4863-b02b-f9cb9ad79185`) passed four bounded cycles: both read-only BTC endpoints returned HTTP 200 JSON.
- Verifier `btc-feed-freshness-gate` (`ece48059-1f81-4634-a45f-d8a7324d6112`) failed its data-quality assertion. Storage was ready and live execution remained false, but trade/heartbeat and order-book/sample/heartbeat statuses were all unknown, with null ages.
- This confirms internal endpoint reachability but no active BTC feed data. It is not a completed market-data soak.
- The deployed API remains at commit `8b6e3ac7`; no deployment or configuration changed. No collector, soak harness, Paper Observer or execution path was started.
- Before proceeding, obtain separate explicit approval to start the existing read-only market-data collectors in Railway. Then run the Python soak harness for a bounded period and assess feed quality. Do not start strategy or execution.


## 2026-12-19 — Bounded live BTCUSDT feed probe

- Latest repository HEAD: `b9a33c66c3dd67ad8f4f24e9a3205af7dc5bd9ed`.
- CI #1122, run ID `50406957760`: SUCCESS; 644 tests, Ruff, encrypted backup/restore, Compose validation, isolated DEMO smoke and full Docker smoke passed.
- A temporary worker ran only BTCUSDT Binance Spot aggregate trades and sequence-checked order-book depth for 900 seconds. It was stopped automatically, closed its DB connection and was deleted.
- Two Railway verifiers passed a 10-minute hold: persisted BTCUSDT aggregate-trade history remained contiguous, and the order-book endpoint continued returning fresh `sequence_synchronised` samples.
- The Python read-only soak harness then ran four cycles against a temporary current-code API mirror after the worker had stopped. All four cycles were degraded (zero healthy, zero blocked). Reported reasons included missing candle evidence and stale system stream/heartbeat/sample evidence after shutdown, plus the order-book stream readiness gate.
- The 15-minute run intentionally did not start candle collection. The full order-book readiness status also remains `warming_up` until the history analyzer has at least 200 samples over 2,700 seconds (45 minutes). These conservative gates were not weakened.
- The API report's sequence identity lookup was corrected to use the persisted `OrderBookSample.last_update_id` column (commit `b9a33c66`); the associated test now covers the collector's snake_case persisted field.
- Temporary worker and API mirror were deleted. Existing Railway API and PostgreSQL were not reconfigured. No Paper Observer, strategy, paper execution, fills or live orders were started.
- Railway trial credit balance remained $5; current and projected bill were $0. Temporary services consumed approximately $0.0012 combined.

This is evidence of sustained source-specific BTC feed availability, not a passing full MarketDataEvidenceProvider gate or authorization for strategy/execution. The next gate requires a separately approved run that overlaps the Python harness with active collectors and supplies the candle source plus the required longer liquidity-history baseline.


## BTCUSDT read-only qualification — preparation update

The dedicated BTC-only probe has been prepared for three concurrent public-data sources: aggregate trades, sequence-checked order-book depth, and 1-minute candles. The probe retains the ordinary 15-second order-book sample cadence and allows up to 3,600 seconds, filling at most the API's 240-sample history window (about 3,585 seconds of span). The Python evidence harness is to be polled concurrently while the sources are active. No strategy, Paper Observer, Risk Runtime, paper execution, or live-order path is included. The 60-minute Railway run has not been authorized or started.


## 2026-12-19 — 60-minute BTCUSDT read-only soak result and diagnostic follow-up

- A separately approved 60-minute temporary BTCUSDT probe collected aggregate trades, sequence-checked diff-depth and one-minute candles while a 10-cycle read-only API soak ran concurrently.
- The soak failed its quality gate: 0 healthy, 10 degraded, 0 blocked. The reported deficiencies included stale/unhealthy aggregate-trade evidence and heartbeat/continuity, plus invalid or not-ready order-book evidence. Candle REST polling and the initial REST depth snapshot returned HTTP 200; no conclusion about healthy WebSocket delivery or persistence follows from those HTTP responses.
- The temporary feed worker, read-only API mirror and soak verifier were deleted. The pre-existing API and PostgreSQL services remained; their configuration was not changed. No collector was left running. No Paper Observer, strategy, Risk Runtime, PaperExecutionController, paper execution, simulated fills or live orders were started.
- Root cause is not confirmed. Temporary service logs did not retain enough lifecycle detail to distinguish WebSocket connection/handshake failure, stream payload or sequence rejection, database persistence/heartbeat failure, or strict freshness-gate rejection.
- Follow-up implementation adds connection lifecycle and event/sample counters to the existing read-only Binance order-book and aggregate-trade clients. The order-book logs expose connection attempt/open, first event, REST snapshot update ID, bridge success, event/sample counters and final sequence cursor. Aggregate-trade logs expose connection attempt/open, first and periodic event counts, latest aggregate ID and clean stream end. Supervisor tracebacks continue to report failures and exception causes.
- Regression tests assert these diagnostics. Python CI #1133 (run ID 50423629572, commit e191dc429ae78682d8590885c2709550f972f8ab) passed: 645 tests, Ruff, encrypted backup/restore, Compose validation and both Docker smoke checks.
- This improves observability only; it does not claim that the feed now passes. Next step is a separate, explicitly approved bounded read-only test that captures these logs. No new Railway run, collector activation or execution runtime is authorized by this update.

## 2026-12-19 — Aggregate-trade reconnect recovery: integration status

- Source-level review confirms REST recovery is invoked only after the aggregate-trade WebSocket connection opens; incoming live events are buffered during recovery and reconciled against the recovered high-water ID before delivery.
- The collector validates contiguous REST IDs, persists recovered rows with explicit REST provenance, requires two accepted live WebSocket events before promoting the active stream heartbeat, and keeps the heartbeat degraded after a handled disconnect even if a pending batch is flushed later.
- CI #1159 and #1161 completed SUCCESS. #1161 includes SQLite/PostgreSQL tests, lint, syntax checks, encrypted backup/restore, Compose validation and DEMO/full-stack smoke checks.
- This confirms code and fixture behavior, not a live exchange recovery. No new Railway deployment or external-feed test was performed; no execution components were activated. A bounded read-only external verification remains a separate approval gate.


## 2026-12-19 — REST-to-WebSocket duplicate metadata upgrade

- The first Railway diagnostic run reached Binance REST recovery and received buffered/live WebSocket events, then stopped because the same aggregate ID was hashed with different transport metadata.
- REST rows use trade time as event-time fallback and carry REST source provenance; the later WebSocket replay carries Binance event time and WebSocket provenance. These are not conflicting economic trades.
- Storage now compares the economic identity fields only. On a matching replay it retains one row and upgrades REST metadata to the WebSocket timestamp/source. Price/quantity/side/trade-time conflicts still raise an error.
- Regression test and full CI #1165 (run ID `50493186250`) passed, including SQLite/PostgreSQL, lint, backup/restore, Compose and DEMO/full smoke.
- This is code-level evidence only. The Railway run did not complete its planned duration. Temporary runner and database service were deleted; detached-volume deletion was submitted and was still applying at the last status check. Original API/PostgreSQL remained Online and unchanged. No execution components were activated.


## Concurrent BTC feed soak orchestration — preparation only (2026-12-19)

The previous Railway retest's final soak ran after the two 30-minute collectors had exited. The final stale-stream/heartbeat findings therefore cannot be used as evidence of feed failure or readiness. The bounded BTC probe now optionally runs the read-only API evidence soak concurrently within the collector process lifetime. Both soak opt-ins and an explicit private API URL are required; the scheduling budget is validated so the soak finishes at least 30 seconds before collector shutdown. The updated runbook uses one continuous 60-minute BTCUSDT collector process and schedules the 10-cycle soak at elapsed second 3,060. This does not relax any candle, trade continuity, order-book sequence, freshness or 200-sample/2,700-second qualification gate.

No Railway deployment, service/config change, or external-feed test was performed for this code change. A new Railway run still requires separate explicit user approval. Paper Observer, strategies, Risk Runtime and execution remain off.



## 2026-12-19 — Candle continuity gate and current external-test boundary

The read-only BTC quality gate now consumes continuity evidence for the five most recent persisted 1-minute candles exposed by `/v1/system/status`. It requires at least two samples, zero gaps/non-monotonic intervals and no future-dated candle open times. The existing candle freshness, aggregate-trade coverage/heartbeat and order-book sequence/sample/heartbeat checks remain strict. The soak result schema now separates source ages from diagnostic counts.

CI #1250? (run ID `50515015637`, commit `4e206e705981c9f4a0472f8787d6c9d0e4820728`) passed all workflow stages: 737 tests, Ruff, SQLite/PostgreSQL, encrypted backup/restore, Compose validation, isolated DEMO smoke and full Compose smoke.

External verification remains incomplete: the last 60-minute BTCUSDT Railway run reported 0 healthy, 10 degraded cycles and did not establish a root cause. The later logging and concurrent orchestration changes have not been tested on Railway. The temporary runner, mirror, test database and volume were removed; the original API and PostgreSQL services were left unchanged. No collector remains active. Any further external run requires separate explicit approval. Paper Observer, strategies, Risk Runtime and execution remain off.
