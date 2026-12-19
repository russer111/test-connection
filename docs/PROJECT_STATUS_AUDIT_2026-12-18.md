# Project Status Audit — 2026-12-18

**Repository:** `russer111/test-connection`  
**Audited branch:** `foundation/modular-bot`  
**Audited HEAD:** `5d45777891aee60e2d19b14b79191c90da1b01b9`  
**Audit type:** read-only repository, CI, branch, documentation and implementation inventory.  
**Safety boundary:** read-only data ingestion, historical research and paper simulation only. No live trading authorization.

## Executive summary

The repository is substantially more advanced than the original THORChain BTC accumulator scaffold. It now contains a modular market-data and research platform with BTC/THORChain data, synchronized Binance order-book ingestion, aggregate trade-flow analytics, news ingestion and delivery, Hyperliquid account-family/copy-trading research ingestion, paper-accounting primitives, risk-policy/runtime components, API/portal, PostgreSQL migrations, Docker Compose and CI coverage.

However, this is **not yet an autonomous trading platform**. No Freqtrade or Hummingbot engine is installed or run in the repository. The guarded PaperBroker is a simulation-only boundary, and the engine acceptance policy explicitly says no autonomous strategy currently submits proposals to it. The capital-protection engine is also incomplete as an operational portfolio-wide gate: important inputs and integrations remain missing, so its status must remain fail-closed.

The latest observed GitHub Actions run on the audited HEAD is Python CI run **962**, completed successfully. Its job passed tests against SQLite and PostgreSQL, lint, shell and portal JavaScript syntax checks, encrypted backup/isolated restore, Docker Compose validation, and Compose build/start smoke tests. This is repository CI evidence, not proof of long-running production availability or profitable strategy performance.

## 1. Git and repository integrity

- Working branch: `foundation/modular-bot`.
- Audited working-branch HEAD: `5d45777891aee60e2d19b14b79191c90da1b01b9`.
- Default branch `main` HEAD: `e0649cc4e61d8110c5c2f84368789b6ef7022127`.
- GitHub compare reports the branches as **diverged**: working branch is 872 commits ahead and 6 commits behind `main`; common ancestor is `bb546a5590fb785913a46f071ca9df2b3a3041a6`.
- The compare endpoint reports a transcript-file difference. The transcript exists on both branches but the contents differ materially (working branch version is newer/larger). Preserve both histories; do not overwrite or merge the transcript blindly.
- There are 31 branches in the repository. Several feature branches correspond to changes already merged into `foundation/modular-bot`; the current open PR is #29, “Surface exact cross-source headline matches”, targeting the working branch.
- Do not merge, rebase, force-push, delete branches, or change the default branch as part of routine implementation. First review the exact six main-only commits and transcript differences, then prepare a deliberate reconciliation plan.
- The current branch is not protected according to the branch listing. Consider branch protection and required CI checks after repository reconciliation.

## 2. Verified implementation inventory

The audited tree contains 161 tracked files, including 43 Python source files under `src/`, 43 test modules under `tests/`, and 22 Alembic migration files.

### Implemented code areas

- Market providers: Binance, CoinGecko, DeFiLlama, DexScreener, Hyperliquid, OKX copy-trading data, and THORChain.
- Market ingestion and history: BTC candles, THORChain pools/history, Binance sequence-synchronized order book, order-book history pagination, aggregate trades and trade-flow/CVD analytics.
- News: RSS/Atom ingestion, provenance-labelled storage/API, source-health monitoring, deduplication/grouped alert delivery and durable Telegram notification outbox.
- Hyperliquid research ingestion: bounded read-only account-family collection, fills/ledger/portfolio history, vault discovery/coverage, collection-cycle manifests and reconciliation audit records.
- Paper/risk primitives: trade proposal contracts, guarded PaperBroker, paper ledger/valuation/equity snapshots, risk policy/runtime/snapshot/integration modules and strategy evaluation/performance metrics.
- Application: FastAPI endpoints, mobile-responsive portal assets, watchdog, Dockerfile, Compose stack and PostgreSQL migrations.

### Important limitations

- PaperBroker simulates a proposal only when a matching market observation and a persisted, matching risk decision are supplied. It has no venue client, wallet, signing key or live-order path.
- The engine policy explicitly states that no autonomous strategy currently submits proposals to PaperBroker. Controller/orchestration and end-to-end strategy-to-risk-to-paper-ledger reconciliation remain implementation work.
- Strategy evaluation currently provides eligibility/scoring primitives; it does not itself calculate the full trading performance dataset or authorize live execution.
- Hyperliquid code is read-only collection and reconciliation research, not copy-trade execution.
- Market-data and risk coverage are not complete for every asset, venue, chain or portfolio position.

## 3. Third-party trading engines

The repository documentation selects Freqtrade as the first spot/backtest/dry-run candidate and Hummingbot as the first market-making/arbitrage candidate. The same documentation explicitly records that no third-party bot has yet been installed or run in this repository.

Required next steps:
1. Pin exact candidate versions and review provenance, license, dependencies, security advisories and resource requirements.
2. Build platform-owned adapter contracts and mock-engine tests first.
3. Run each engine in an isolated, version-pinned service; keep its API private.
4. Verify the exact strategy/connector's supported backtest or paper mode. Do not infer paper support for every Hummingbot strategy from the existence of paper connectors.
5. Route every intent through the platform's deterministic risk gateway and simulation-only broker.
6. Compare engines on identical data, fees, slippage, virtual capital and risk limits.

Current Freqtrade documentation describes backtesting and dry-run forward testing; its REST API can control the bot and must remain private/authenticated. Current Hummingbot documentation distinguishes strategies, scripts/controllers and connector-specific paper trading. These details reinforce the need for version- and strategy-specific acceptance tests rather than generic “paper mode” assumptions.

## 4. Capital protection and strategy validation

The capital-first policy is correctly documented: AI may interpret evidence but deterministic policy code controls permissions; stale, incomplete or conflicting data must fail closed; no signal or score authorizes execution.

The protection module remains incomplete as a portfolio-wide operational service. Documented missing or unvalidated inputs include stablecoin reserve/redemption attestations, complete portfolio holdings and NAV reconciliation, LP composition/fees/liabilities, derivatives and broader cross-venue exposure, oracle divergence and protocol incident coverage. Some short-window market metrics and stablecoin price observations exist, but they are not calibrated risk limits.

The strategy tournament policy requires hard eligibility gates, realistic fees/spread/slippage/funding/gas, chronological out-of-sample and walk-forward validation, and at least 90 consecutive calendar days of paper observation after the final material strategy/configuration change plus a suitable sample (normally at least 100 simulated trades). These are acceptance criteria, not evidence that any strategy has passed them.

## 5. CI and operational evidence

Latest observed run for the audited HEAD:
- Workflow: Python CI, run 980 (commit `49f914f0655753b694a36627b8b67b48f21387b4`).
- Result: completed / success.
- Passed: SQLite/PostgreSQL test suite, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation, and Compose build/start smoke test.
- Passed steps: dependency installation; SQLite and PostgreSQL tests; lint; shell syntax; portal JavaScript syntax; encrypted backup and isolated restore; Docker Compose configuration validation; Compose build and smoke test.

A prior failed run (#955) was followed by successful runs and the latest run #962 passed. Keep the failed run in historical CI evidence; do not describe the entire history as failure-free.

CI backup/restore validates the configured test workflow. It does **not** prove an independent off-site repository mirror exists or that a production disaster-recovery drill has been completed.

## 6. Backup and security status

The backup policy document explicitly states that no external Git mirror or independent archive destination has been connected and verified. PostgreSQL backup/restore is tested in CI, but a second repository copy outside GitHub remains outstanding.

Do not place exchange credentials, wallet secrets, seed phrases, Telegram tokens or production environment files in Git. Before any third-party engine is installed, complete its version-scoped security and license intake. Do not expose engine control APIs publicly.

## 7. Priority implementation plan

### P0 — Preserve and reconcile the repository
- Review the six main-only commits and the differing chat transcript versions.
- Keep `foundation/modular-bot` as the active development branch until reconciliation is complete.
- Add branch protection / required CI after confirming the intended default-branch workflow.
- Configure and verify an independent private Git mirror and encrypted repository archive; perform a restore/commit-parity test.

### P1 — Complete the strategy-to-paper vertical slice
- Define a typed platform-owned engine/strategy adapter contract and lifecycle.
- Implement a controller that creates a fresh proposal, obtains a matching market observation, requests/persists a risk decision, invokes PaperBroker, and reconciles every simulated fill to balances, fees, equity and PnL.
- Add idempotency, restart recovery, event journal, rejection reasons and end-to-end tests.
- Keep all execution simulation-only.

### P2 — Complete market-data quality and capital protection
- Finish source freshness, gap, provenance and cross-source consistency controls.
- Add the missing portfolio/LP/derivatives/oracle/stablecoin reserve inputs or explicitly mark them unavailable.
- Keep incomplete snapshots blocked; do not manufacture a green/normal portfolio state.
- Add historical replay and fault-injection for provider outage, stale/conflicting data, price gaps, depeg, chain halt and reconciliation mismatch.

### P3 — Isolated engine pilots
- Freqtrade first: version-pinned spot backtest/dry-run pilot with no funded credentials.
- Hummingbot second: version-pinned paper pilot, with explicit connector/strategy acceptance.
- Add adapters, telemetry, start/stop/status and kill-switch tests; never allow engines to bypass the risk gateway.

### P4 — Evidence-based strategy research
- Develop BTC accumulation first, then volatility/liquidity and arbitrage/LP research modules.
- Use point-in-time datasets, fees, spread, slippage, funding/gas and latency assumptions.
- Run walk-forward and out-of-sample tests, then the documented sustained paper period.
- Rank strategies by capital preservation, drawdown, robustness, net performance, liquidity and operational reliability—not headline return alone.

### P5 — Product and deployment hardening
- Bring README status in line with implemented endpoints and remaining integration gaps.
- Finish authenticated user-specific access, privacy boundaries, monitoring from an independent host, deployment hardening and restore drills.
- Treat Android packaging, billing and external commercial access as later milestones after the internal product is reliable.

## 8. Immediate next engineering task

The controller-to-paper vertical slice and independent journal reconciliation are now implemented and covered by CI. The next code milestone is a durable, long-duration paper observation harness with scheduled reconciliation, market-mark provenance, restart recovery, and explicit run-level statistics. Do not start Freqtrade/Hummingbot pilots until this harness and the missing portfolio-wide capital-protection inputs are ready.

## 9. Audit boundaries

This audit is based on the GitHub tree, current documentation, selected implementation files, branch/PR metadata and the latest observed CI run. It is not a full manual security audit, production deployment inspection, independent profitability assessment, or proof that every configured external data provider is currently reachable.


## 10. Verified update — 2026-12-18 (paper reconciliation)

- Added `src/bot/paper_reconciliation.py`, a read-only audit that replays the complete append-only paper journal in event-ID order and independently rebuilds USD cash, weighted-average-cost positions and realized PnL.
- The audit checks the opening deposit, event payload hashes and payload-to-column consistency, supported event types, fill amounts, cash deltas, realized PnL, and the persisted NORMAL risk authorization referenced by each fill. It compares rebuilt cash and positions with the stored account state.
- Unrealized PnL is intentionally not fabricated from the ledger. It remains unavailable until independently sourced, timestamped market marks are supplied.
- Integrated the reconciliation result into `PaperExecutionController`: the caller's `accounting_reconciled=True` flag is no longer sufficient. A missing portfolio or any detected discrepancy blocks new simulated entries. The reconciler does not repair or mutate records.
- Added tests for healthy replay, cash/position tampering, ledger payload tampering, missing portfolios, and controller-level fail-closed behavior.
- Initial CI run #978 exposed one stale assertion that expected a later ledger-write error; the new earlier reconciliation gate correctly returned `accounting_unreconciled`. The assertion was corrected.
- Final CI run #980: SUCCESS — https://github.com/russer111/test-connection/actions/runs/50320794493
- Latest code commit under test: `49f914f0655753b694a36627b8b67b48f21387b4`; documentation and transcript updates follow separately.
- This milestone does not prove strategy profitability, long-duration stability, complete portfolio NAV, or readiness for live trading. All execution remains paper-only.


## 11. Verified update — 2026-12-18 (durable Paper Trading observation runner)

- Added `PaperTradingRun` and `PaperRunObservation` persistence models and migration `0023_durable_paper_runs`.
- Added `src/bot/paper_observer.py` with run creation/idempotent recovery, append-only observation cycles, graceful stop, persisted run status, and a resumable async polling loop driven by an injected read-only mark provider.
- Every observation re-runs independent paper-ledger reconciliation. Missing, stale, future-dated, duplicate, unexpected, invalid or incomplete asset marks block valuation; provider failures are persisted as blocked cycles with exception type only, not exception messages.
- Complete observations persist a provenance-bearing mark set and a matching immutable equity snapshot atomically. Marks include declared source, venue, symbol, price type and source timestamp. The source declaration is caller-supplied and is not yet independently authenticated.
- Added per-run observation counts, blocked counts, complete counts, latest equity, period return and maximum drawdown metrics. Observation keys are idempotent and changed replay payloads are rejected; new cycles must be strictly chronological.
- Restart behavior: a persisted RUNNING run can be resumed by calling the async loop again with the same run ID. It does not automatically start a new run, start live trading, or stop itself on process restart.
- Added tests for complete and stale marks, missing coverage, corrupted accounting, immutable replay, restart recovery, stop behavior, scheduled-loop cycles, provider failure handling and drawdown metrics.
- CI run #995 validated migration `0023_durable_paper_runs`, encrypted PostgreSQL backup/isolated restore, and Docker Compose smoke tests.
- Final CI run #997: SUCCESS — https://github.com/russer111/test-connection/actions/runs/50325383827
- CI evidence: 523 tests passed, Ruff passed, shell/portal JavaScript syntax passed, encrypted backup and isolated restore passed, Docker Compose validation and build/start smoke test passed.
- Latest tested code commit: `a69ca17d74b4ef6f9d44a8042c0e718bc54efe6a`; README and audit documentation updates follow separately.
- Important remaining work: wire trusted production market-data providers and supervised scheduling, conduct long-duration paper observation, add portfolio-wide NAV/LP/derivatives/oracle/stablecoin protections, and collect statistically meaningful strategy results. No live execution is implemented or authorized.


## 12. Implementation update — 2026-12-18 (CoinGecko-backed Paper Observer integration)

- Added `src/bot/paper_observer_scheduler.py`: explicit environment settings, one-to-one pinned CoinGecko ID mapping, public read-only mark adapter, and persistent run create/resume.
- The adapter only accepts non-stale CoinGecko responses with complete ID coverage, exact asset-symbol identity, finite positive USD prices, timezone-aware provider timestamps, and bounded quote age. Missing mappings, stale cache, malformed/partial responses, symbol mismatches and old/future quotes fail closed; the observer records a blocked cycle.
- The FastAPI lifespan now supervises the observer task and cancels/awaits it during shutdown. Observer and legacy valuation schedulers are mutually exclusive to prevent duplicate equity snapshot streams.
- New `PAPER_OBSERVER_*` settings are disabled by default. Enabling requires explicit strategy ID, durable run ID and exact asset-ID mapping. The adapter does not infer provider IDs.
- Added adapter/configuration tests for fresh quote mapping, stale data, wrong symbols, stale timestamps, missing mappings and default-disabled behavior.
- This remains read-only DEMO observation. No venue order client, wallet, signing or live execution path is added.
- CI run #1005 was triggered by the integration commits; its result must be checked before this change is treated as validated.
- Remaining: verify CI, run an opt-in controlled paper observer against an existing ACTIVE virtual portfolio, then perform a long-duration soak with restart and database-failure injection. External independent Git backup and portfolio-wide capital protection remain outstanding.


## 13. Verified update — 2026-12-18 (CoinGecko Paper Observer CI)

- CI run #1009 completed successfully: 532 tests passed across SQLite and PostgreSQL; Ruff, operational shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Docker Compose validation and Docker build/start smoke checks all passed.
- The smoke-tested API reported `mode=read_only_paper` and `live_execution_enabled=false`. Its sample environment had no portfolio configuration, so this is not evidence of an active named paper portfolio or a completed live CoinGecko observer cycle.
- The adapter's explicit ID mapping and stale/identity/timestamp checks are covered by automated tests. Closed paper positions are deleted from the position table, so the adapter's position scan represents open positions.
- One upstream Starlette/httpx deprecation warning remains non-blocking.
- A controlled persistent observer run and long-duration soak have NOT yet been performed. They require a dedicated ACTIVE virtual portfolio and a persistent DEMO runtime/database. Do not enable the scheduler against an unknown portfolio.
- No live execution, wallet, signing or venue order path is enabled. Capital protection and independent off-site Git backup remain outstanding.


## 15. End-to-end Paper Observer verification — 2026-12-18

- CI run #1013 completed successfully: 533 tests passed across SQLite and PostgreSQL; Ruff, operational shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Docker Compose validation, and Docker build/start smoke checks all passed.
- New end-to-end test uses a disposable SQLite database and a dedicated virtual portfolio. It creates a BTC paper position through the risk-gated PaperExecutionController, passes a deterministic fresh CoinGecko-shaped quote through the actual provider adapter, and persists one observer cycle plus equity snapshot.
- The test closes and reopens the database, then verifies the durable RUNNING observer run, complete observation count and equity snapshot are recovered.
- The quote is deterministic test data; this is not a live CoinGecko API session, persistent deployed portfolio, or long-duration soak. Do not claim production monitoring has been started.
- Live execution remains disabled. Portfolio-wide capital protection, persistent runtime/soak testing, and independent off-site Git backup remain outstanding.


## 16. Paper Observer operational telemetry — 2026-12-18 (CI pending)

- Added bounded recent observation retrieval with a configurable internal limit (1–200; API defaults to 50). Full-run completion and equity/drawdown metrics are retained.
- Authenticated status now reports scheduler heartbeat health, expected interval, late threshold, latest complete-cycle quote freshness, maximum mark age, mark count, and recent blocked-cycle reasons.
- Added regression coverage for bounded history, heartbeat classification, quote freshness, and authenticated admin API output.
- The latest CI run must complete before this implementation is considered verified. Earlier intermediate runs were cancelled by subsequent pushes under workflow concurrency.
- No observer was enabled and no persistent runtime/soak was started. This change does not establish profitability or live-market reliability. Live execution remains disabled; independent off-site Git backup and complete portfolio-wide capital protection remain outstanding.


## 17. Paper Observer telemetry CI verification — 2026-12-18

- CI #1028 (`50332679493`) passed on commit `99fbdcf533c8dac1e97377d029e3118266c99ee9`.
- SQLite/PostgreSQL tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation, and Docker build/start smoke checks all completed successfully.
- The CI run validates the bounded observation query and operational telemetry implementation in the automated test environment. It does not represent a persistent observer deployment, real-time external provider session, or long-duration soak.
- Next gate: identify/provision a dedicated isolated ACTIVE paper portfolio and persistent DEMO database/runtime; then run controlled cycles and restart/data-gap/database-failure soak tests. Do not enable the scheduler against an unknown portfolio. Live execution remains disabled.


## 18. Paper Observer atomic rollback regression — 2026-12-18 (CI #1032 verified)

- Added `test_observer_rolls_back_when_equity_snapshot_insert_fails` in `tests/test_paper_observer.py`. The injected snapshot-insert exception verifies that the observation row, blocked-cycle counter update, and equity snapshot are not partially committed.
- CI #1032 (`50334250849`) passed for commit `86ad973487726ee7a2e34533837836b5f1064b92`. All workflow jobs/steps passed: SQLite/PostgreSQL tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup with isolated restore, Docker Compose validation, and Docker build/start smoke checks.
- This supersedes the earlier “CI pending” wording in section 16: the telemetry implementation and this rollback regression are now CI-verified on the subsequent commit.
- Verification boundary: this is automated CI evidence, not a persistent DEMO deployment, long-duration soak, live CoinGecko session, profitability result, or production-readiness claim.
- Next gate: prepare a dedicated persistent DEMO database/runtime and explicitly named ACTIVE virtual portfolio. Then run controlled cycles and restart, data-gap, stale-feed, provider-failure, and database-failure soak tests. Observer remains disabled by default; live execution remains disabled.
- Independent off-site Git backup is still not connected or verified. Do not treat GitHub Actions' PostgreSQL backup as a substitute for an independent Git repository/archive backup.


## 19. Paper Observer streamed equity-history calculation — 2026-12-18 (CI #1036 verified)

- `src/bot/paper_observer.py` now streams historical `equity_usd` scalar values instead of materializing all `PaperEquitySnapshot` ORM objects. The calculation retains first/last/peak equity and maximum drawdown across the full history, while recent observation rows remain database-bounded.
- Added `test_observer_streams_full_equity_history_for_metrics_beyond_recent_window` with five equity snapshots and a two-observation display window; it verifies full-history return, latest equity, and drawdown metrics.
- CI #1036 (`50337750492`) passed for `6922fe52289c9b06d040fbc7ce0a9eba8345bc6b`. The single `test` job passed all steps: SQLite/PostgreSQL tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Compose validation, and Docker build/smoke test.
- This confirms automated behavior in CI only. No persistent DEMO runtime, long-duration soak, real external-feed session, profitability, or production readiness is established. Observer remains disabled by default and live execution remains disabled.
- Next gate: prepare an isolated persistent DEMO database/runtime and explicitly named ACTIVE virtual portfolio before enabling the observer, then test restart recovery, data gaps, stale feeds, provider failures, and database failures over an extended soak. Independent off-site Git backup remains outstanding.


## 20. Paper Observer Compose environment wiring — 2026-12-18 (CI #1038 verified)

- Identified and fixed a deployment wiring gap: the API service in `docker-compose.yml` did not receive the `PAPER_OBSERVER_*` variables even though the FastAPI lifespan and scheduler read them from the container environment.
- Explicitly forwarded all six settings: enabled, strategy ID, durable run ID, asset-ID mapping, polling interval, and maximum mark age. The enabled default remains `false`; asset mapping defaults to an empty string so Compose interpolation does not rely on nested braces.
- Added a YAML-parsing regression test in `tests/test_paper_observer_scheduler.py` to verify every variable expression in the API service environment.
- CI #1038 (`50339328560`) passed for commit `26470761d569c84bc5c745a7f360829001f11c75`. All steps passed: SQLite/PostgreSQL tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Docker Compose validation, and Docker build/start smoke test.
- This verifies configuration forwarding and CI behavior, not an actual deployed DEMO observer. No observer was enabled, no persistent soak/live provider session was performed, and no profitability or production-readiness claim is justified. Live execution remains disabled.
- Next gate: provision an isolated persistent DEMO runtime/database and explicitly named ACTIVE virtual portfolio. Then perform extended controlled tests for restart recovery, data gaps, stale feeds, provider failures, and database failures. Independent off-site Git backup and full portfolio-wide capital protection remain outstanding.


## 2026-12-18 — Isolated DEMO runtime scaffold and observer preflight hardening

- Added `docker-compose.demo.yml` with a separate PostgreSQL database/volume, one-shot migrations and API only. The API binds to localhost; market collectors and other ingestion workers are not included in this isolated stack.
- Added `.env.demo.example` and ignored the local `.env.demo` file. The observer remains disabled by default and the admin token/database password are required from local environment configuration.
- Hardened first-time observer run creation: before creating a durable RUNNING run, the scheduler now verifies that the named paper portfolio is ACTIVE, has valid non-empty positions, and that the configured CoinGecko mapping exactly matches the set of open assets. This prevents an invalid initial configuration from leaving an orphan RUNNING run. Existing runs still resume through the existing provider checks so later portfolio/feed faults remain recorded as blocked observations.
- Added regression tests for ACTIVE portfolio and exact asset mapping preflight, plus isolated Compose topology, persistence, localhost binding and disabled-by-default observer settings.
- This is configuration/code preparation only. No DEMO container has been started from the user's infrastructure, no ACTIVE virtual portfolio has been provisioned, and no live CoinGecko session or long-duration soak has been performed. Real execution remains disabled.
- Next: CI verification, then confirm a persistent isolated runtime can be launched in an available environment; only after that provision a named paper portfolio and start a controlled DEMO soak. Independent off-site Git backup remains outstanding.


## 2026-12-18 — CI #1040 and dedicated DEMO runtime CI coverage

- CI #1040 (run ID `50341269092`) completed successfully for commit `41dcbeb2ac8a0e2d172b9058877612f193b42061`. All 25 job steps completed successfully, including SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted PostgreSQL backup and isolated restore, main Compose validation, and Docker build/start smoke test.
- Follow-up hardening adds independent CI validation and a real disposable smoke launch for `docker-compose.demo.yml`: required secret interpolation, localhost-only port binding, dedicated named PostgreSQL volume, migrations to revision `0023_durable_paper_runs`, API health/readiness, expected running services only, and observer explicitly false.
- The DEMO smoke stack is created and destroyed only inside the disposable CI runner; its named volume is removed by the CI cleanup trap. This does not create or deploy a persistent user environment.
- Next: verify this new CI workflow. After it passes, determine whether an authorized local/hosted runtime is available before creating the durable DEMO database and named ACTIVE virtual portfolio. No observer soak or live trading is claimed. Independent off-site Git backup remains outstanding.


## 2026-12-18 — Persistent Railway DEMO stack deployed

- Reviewed the staged Railway changes: two service creations (PostgreSQL and API), one persistent PostgreSQL volume, no destructive changes and no managed-database hand edits. Applied the staged patch after explicit user approval.
- Railway project: `THORCHAIN BTC ACCUMULATOR`; environment: `development`; region: `ams` (Amsterdam). PostgreSQL service deployment `2428bb2d-89dd-4ead-8ca5-108560d6038d` reached `SUCCESS`; attached persistent volume is present and the service has one running replica.
- API service deployment `a0813f06-68a6-4b34-9d35-562331365369` reached `SUCCESS` for repository `russer111/test-connection`, branch `foundation/modular-bot`, commit `8b6e3ac74af6093d338771f68a84e11d403e762d`. Runtime logs confirm migrations through `0023_durable_paper_runs`, application startup completion and Uvicorn listening on the Railway-provided port. Railway reports API `Online` and no current service warnings/failures.
- Paper Observer remains explicitly disabled. No active virtual portfolio or market-data mapping has been configured; no long-duration soak, feed-ingestion test or trade execution has begun. No public domain was created, so the API is not exposed through a public Railway URL.
- Remaining gates: verify actual readiness and database connectivity through a controlled internal check; define and verify a backup/restore policy for the new persistent database; configure only read-only market-data observation; provision a named paper portfolio only after data-quality checks; then begin controlled soak testing. Independent off-site Git backup remains outstanding.


## 21. Market-liquidity history qualification hardening — CI #1045 verified

- Tightened `analyze_order_book_history`: anomaly evidence (depth collapse and visible-wall disappearance) may still be reported descriptively, but it is not promoted to `review_required` unless the sample window has complete, strictly increasing timestamps and meets the existing minimum density requirements (at least 200 samples, at least 45 minutes, no gap over 45 seconds, and at least 75% expected 15-second sampling coverage).
- Previously, four untimestamped samples could accidentally qualify for an alert because the fallback treated sample count alone as sufficient. Missing, incomplete, duplicate or out-of-order timestamps now remain `warming_up` and cannot promote an anomaly alert.
- Added regression tests for missing timestamps, short timestamped windows, duplicate/out-of-order timestamps, and preserving descriptive wall-disappearance evidence while withholding alert qualification.
- This is a data-quality guard, not a spoofing/manipulation classifier. Visible-order disappearance remains an anomaly only; it does not prove intent.
- Code commit: `fcb62e636e56ec0c0dba90a42aed828dbe72918e`; follow-up documentation commit `aa1bad0156cba52facb73a9bbc6ce6312f96c32e` passed CI #1045 (`50354639373`). The subsequent full CI also passed on later commits.
- The Railway DEMO database currently has no paper portfolio or market observations, and no volume backups/schedules are configured. The observer remains disabled; no market collector has been started in that hosted environment.


## 22. Aggregate-trade sequence continuity across restarts — CI #1048 verified

- Added a database query for the highest persisted Binance aggregate-trade ID per symbol. Each collector startup now uses that value as its sequence baseline, so trades missed during a process outage are detected when the stream resumes instead of silently establishing a fresh baseline.
- A new stream without any persisted baseline remains `warming_up` until two consecutive aggregate IDs are observed. A restart with a known baseline becomes healthy only after the next expected ID arrives. Missing IDs, out-of-order events, or in-memory event drops keep the service heartbeat `degraded` and include explicit counters in the heartbeat error field.
- Added regression tests for baseline validation, first-stream warm-up, restart continuity, restart gaps, heartbeat degradation, and persisted high-water ID lookup. Existing immutable/idempotent trade storage is unchanged; no migration was needed.
- CI #1048 (run ID `50360291520`) passed for commit `af8c8bbc393e094ec222e4deeec619ee249a3d6c`: 555 tests passed across SQLite/PostgreSQL; Ruff, operational shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation, isolated DEMO smoke test, and full Compose build/start smoke test all passed. One upstream Starlette/httpx deprecation warning remains non-blocking.
- This is deterministic automated verification, not a live Binance connectivity test or long-duration feed soak. The Railway collector has not been started; Paper Observer remains disabled; no real trades or live execution are enabled.
- Next data-quality gate: harden Binance kline parsing and verify candle timestamp alignment, OHLCV invariants, missing intervals, and consistency against the trade/depth streams. Do not start Railway ingestion until that work and its tests are complete.


## 23. Binance kline validation and candle continuity — CI #1050 verified

- Reviewed the existing Binance kline provider and collector; retained the existing collector and added validation rather than introducing a parallel data path.
- The parser now rejects invalid/non-integer-like or negative timestamps, bool timestamps, interval-misaligned opens, incorrect close-time boundaries, duplicate or out-of-order candle opens, non-positive/inconsistent OHLC prices, non-finite or negative base/quote volume, and invalid trade counts. Alignment covers fixed intervals plus daily, weekly (Monday) and monthly boundaries.
- Added `analyze_kline_continuity(candles)`: gaps are explicitly reported as incomplete coverage; overlapping or out-of-order candle sequences are rejected. The collector marks the candle source `degraded` when gaps are present and records `symbol: kline_gaps=N` in its diagnostic note.
- Regression tests cover inconsistent OHLC, incorrect close time, duplicate opens, missing intervals/overlap, and negative volume.
- Code commit: `7575f57e325200d6dcf3ea8be321ca1fc01d1f90`. CI #1050 (run ID `50362307845`) completed with SUCCESS. All job steps passed: SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, main and isolated DEMO Compose validation, isolated DEMO build/smoke test, and full Compose build/start smoke test. [Workflow](https://github.com/russer111/test-connection/actions/runs/50362307845).
- Verification boundary: this is deterministic test and disposable CI-container evidence, not a live Binance session or long-duration soak. The continuity function currently evaluates the fetched candle batch; it still needs a deliberate check against the last persisted candle across fetch-batch boundaries so a gap at the batch edge cannot be hidden. Do not start Railway market ingestion yet. Paper Observer remains disabled; no real-money execution is enabled.

Next data-quality gate:
- Inspect the candle fetch window and persisted storage query. Compare incoming candles with the last persisted candle for the same symbol/interval, including restart and overlapping-fetch cases; add deterministic regression tests for boundary gaps, duplicate overlap and recovery.
- Then verify temporal alignment among candle intervals, aggregate trades and order-book samples, including stale-feed and degraded-heartbeat propagation. Keep all ingestion read-only and do not activate the observer until these checks pass.


## 2026-12-18 — Binance candle batch-boundary continuity and CI #1054

- Extended `analyze_kline_continuity` to compare each fetched candle batch with the latest persisted candle for the same symbol and interval. The check handles SQLite naive UTC datetimes, valid overlapping fetch windows, gaps across the persisted/fetched boundary, and stale batches older than persisted data.
- The collector now reads the latest stored candle before evaluating continuity; boundary gaps mark the relevant source `degraded`, while stale fetched batches mark the source `error`.
- Added regression tests for a persisted-to-incoming boundary gap, contiguous overlapping batches with SQLite-style naive timestamps, and stale incoming batches.
- Code commit: `c0d09e37b8d1467bb310598b387156aeac89760`.
- CI #1054 (run ID `50364058171`) completed with SUCCESS. SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted backup/isolated restore, main and isolated DEMO Compose validation, isolated DEMO smoke, and full Compose build/start smoke all passed.
- Verification boundary: deterministic tests and disposable CI containers only. No live Binance feed soak was run, no Railway collector was started, Paper Observer remains disabled, and real-money execution remains disabled.
- Next engineering gate: inspect cross-stream temporal alignment and stale/degraded heartbeat propagation across candles, aggregate trades and synchronized order-book samples. Distinguish exchange event time from local receive/sample time; keep collection read-only.


## 24. Aggregate-trade API heartbeat freshness — CI #1057 verified

- Reviewed the trade-flow API freshness calculation and found that a recent persisted trade could cause the overall feed to appear fresh even when the collector heartbeat was degraded or stale.
- Split the response into `trade_freshness` (age of the latest trade) and overall `freshness`. Overall freshness now fails closed: missing heartbeat/timestamp yields `unknown`; heartbeat older than 30 seconds yields `stale`; degraded heartbeat yields `degraded`; starting yields `warming_up`; other non-healthy states remain `unknown`. Only a healthy, timestamped heartbeat permits the trade-age result to determine overall freshness.
- Added `heartbeat_age_seconds`; normalize naive SQLite heartbeat datetimes as UTC and aware timestamps to UTC.
- Added regression coverage for a fresh trade paired with a degraded heartbeat and with a heartbeat older than the 30-second threshold. Updated the healthy endpoint fixture to provide a current heartbeat timestamp.
- Code commits: `4cd7550d9c8246ad0ce619be70150811007a23f3`; fixture follow-up `40ad0d5f1b2090c9cf316b31dd9e09cffbbb4d08`.
- CI #1057 (run ID `50365673527`) completed with SUCCESS for `40ad0d5f1b2090c9cf316b31dd9e09cffbbb4d08`.
- This confirms automated regression and CI checks only. It is not evidence of a live Binance session, sustained ingestion, or production readiness. Railway collectors remain off, Paper Observer remains disabled, and real-money execution remains disabled.

Next engineering gate: inspect cross-stream temporal alignment and stale/degraded heartbeat propagation across candles, aggregate trades, and synchronized order-book samples. Preserve the distinction between exchange event timestamps and local receive/sample timestamps; keep ingestion read-only.


## 25. Exchange-time alignment for aggregate trades and sampled order books — CI #1060 verified

- Reviewed the point-in-time flow/liquidity join. Aggregate trades are bucketed by Binance trade event time, while order-book samples were previously assigned to buckets using local sample-capture time. Those clocks can differ, making a strict historical join unreliable.
- The join now reads `last_exchange_event_time_ms` from the persisted order-book payload and uses that Binance exchange timestamp for bucket eligibility and context age. The local `observed_at` remains separate provenance and is still checked against local `now` so samples not yet captured are excluded.
- A book sample is not joined if the exchange timestamp is absent/invalid, is future-dated, or falls after the relevant trade bucket end. Eligible context reports both local `observed_at` and `exchange_event_time`, plus `alignment_basis=binance_exchange_event_time`.
- Bumped `ALGORITHM_VERSION` from `flow-liquidity-v1` to `flow-liquidity-v2` to make the semantic change explicit.
- Added tests proving that a sample captured locally just after a bucket boundary can still be valid when its last exchange event preceded the boundary; conversely, a later exchange event is excluded even if local sample time appears earlier. Missing exchange timestamps remain unknown. Updated API and malformed-book fixtures with exchange timestamps.
- Code commit: `5eb4443755027915339a11aadfdff75bbf67e639`. CI #1060 (run ID `50367312022`) passed: 567 tests, Ruff, shell/portal syntax, encrypted PostgreSQL backup and isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- Initial CI #1059 on the preceding implementation commit `d95a2700f745536e9eb5129763e3d4c4b5a13c6a` found two outdated fixtures without exchange event timestamps. The fixtures were updated and the algorithm version was bumped; no fail-closed rule was relaxed.
- This is deterministic automated verification, not a live feed soak. No Railway collector was started, Paper Observer remains disabled, and real-money execution remains disabled.

Next gate: inspect future/stale timestamp handling in system-level health reporting and ensure each collector's heartbeat and source data quality are exposed independently. Preserve the distinction between local receive/sample time and exchange event time.


## 26. Future-dated market timestamps and heartbeat fail-closed handling — CI #1062 verified

- Corrected BTC 1-minute market-data age to use the candle `open_time`. Binance's `close_time` is the scheduled end of the interval and is naturally in the future while the current candle remains open; it is now exposed separately with `candle_closed` rather than being used as the age anchor.
- A BTC candle whose `open_time` is more than one second in the future is now `stale` and reports `future_dated=true`. THORChain pool observation timestamps receive the same future-date guard.
- Market collector and news collector heartbeat timestamps now fail closed as stale when future-dated beyond one second. Aggregate-trade flow API likewise exposes `heartbeat_future_dated` and reports overall freshness `stale` even if the latest trade itself is fresh.
- Added regression tests for future-dated BTC candle, pool snapshot and market heartbeat; a valid in-progress candle with future scheduled close time; and fresh aggregate trade with future heartbeat.
- Code commit: `782b7ada557df121aaf4d4a1414150870a84beff`. CI #1062 (run ID `50368446888`) completed with SUCCESS: 570 tests passed, Ruff passed, shell/portal syntax passed, encrypted PostgreSQL backup/isolated restore passed, Compose validation and both isolated DEMO/full-stack smoke checks passed.
- Verification boundary: deterministic CI only. No live Binance feed soak, Railway collector, Paper Observer, or real-money execution was started.

Next gate: expose per-stream collector heartbeats alongside underlying sample freshness in system status, so an otherwise recent sample cannot hide a degraded/stopped stream. Keep each stream independent and retain read-only collection.


## 27. Independent per-stream health reporting — CI #1066 verified

- Added `stream_health` to `/v1/system/status` for the configured BTCUSDT/RUNEUSDT order-book and aggregate-trade streams.
- Heartbeat and sample health are separate fields. Each stream includes a combined status that fails closed when its heartbeat is degraded, stale, starting, or unknown, even when the most recent sample is fresh. This prevents a recent persisted sample from concealing a stopped or degraded collector.
- Order-book entries in `market_data` now also incorporate their matching per-symbol collector heartbeat; heartbeat and sample details remain independently inspectable.
- The global `market_collector` heartbeat is not used to overwrite BTC candle freshness. An unrelated source's degraded state remains visible globally without falsely marking a fresh BTC candle unhealthy.
- Regression tests cover fresh BTC order-book and aggregate-trade samples paired with degraded heartbeats, and isolation of BTC candle status from an unrelated global collector degradation.
- Code commits: `c7a22847d2b5a50b9b48508ecc20f15f38c3f72e`, `cc3e11c5cb1fbf1d6572b276ccca6e4a06824df8`, `bea2cefb56cabd1c5507b0f5e95d397caa9b7318`.
- CI #1066 (run ID `50369948125`) completed SUCCESS. All workflow steps passed: SQLite/PostgreSQL tests, Ruff, shell and portal syntax, encrypted PostgreSQL backup and isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- Verification boundary: CI validation only. No live Binance feed soak, Railway collector, Paper Observer, or real-money execution was started.

Next engineering gate: review coverage and naming of every configured collector/stream against the actual deployment configuration, then add missing streams only where they genuinely exist. Keep each stream independently observable and keep ingestion read-only.


## 28. Configured market-stream coverage — CI #1068 verified

- The system-health endpoint now reports all symbols listed in `ORDERBOOK_SYMBOLS` and `TRADE_FLOW_SYMBOLS`, rather than limiting the additional stream-health map to BTCUSDT/RUNEUSDT. Existing richer reports for BTC/RUNE are preserved.
- Added `TRADE_FLOW_SYMBOLS` to the example environment and wired both symbol lists into the API container through Docker Compose. Defaults match the current collector configuration: BTCUSDT, ETHUSDT, RUNEUSDT.
- Added regression coverage for configured ETHUSDT order-book and aggregate-trade streams with healthy heartbeat and sample data.
- Code commit: `c71191a71b69f2f281bd256c1091833e87dd5628`. CI #1068 (run ID `50371874228`) completed SUCCESS.
- Verification boundary: deterministic CI only; no live feed soak, Railway collector, Paper Observer, or real-money execution was started.



## 29. Auxiliary OKX Copy Trading and Hyperliquid collector health — CI #1070 / #1072 verified

- Inspected the existing Compose services and confirmed OKX Copy Trading runs on a six-hour schedule by default, while Hyperliquid runs on the same schedule but is effectively unconfigured when HYPERLIQUID_ACCOUNTS is empty.
- Added heartbeat lifecycle updates to both existing collectors; no parallel collectors were created. At cycle start each records **starting**. A clean completed cycle records **healthy** and advances last_success_at. Partial OKX profile/leaderboard failures or Hyperliquid source/audit failures record **degraded**; unexpected exceptions also record **degraded** before being re-raised.
- Added a 30-second keepalive during the scheduled loop. It refreshes the existing heartbeat between six-hour collection cycles and during long-running cycles without overwriting the collector's current status. API freshness threshold is 90 seconds; missing, stale, and future-dated heartbeat behavior remains fail-closed.
- Added auxiliary_collectors to /v1/system/status: OKX can be **disabled** by configuration; Hyperliquid with no configured addresses is **not_configured**; configured services report heartbeat status, age, last success, last error, and configured refresh interval.
- Passed COPY_TRADING_LOOP, refresh intervals, and HYPERLIQUID_ACCOUNTS into the API container so its configuration view matches the collector services. The OKX collector service now uses the same loop-enable environment variable as the API.
- Added regression coverage for partial collection results, heartbeat lifecycle, configured healthy status, explicit Hyperliquid not-configured status, and storage-unavailable API fallback.
- Code commits: 58574f13a0ba2d3c030202443d2a206f8b7c4da1 (collector/API/Compose heartbeat feature), c4de57374bde9a8fd4da1a31d1c128781be66c5a (storage-unavailable fallback and loop configuration parity), and f78a27401cb404b08e33b4eb504cc94a3eff29c2 (test fixture correction).
- CI #1070 (run ID 50375044206) passed with 577 tests, Ruff, syntax checks, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke. CI #1071 failed only because the new test double omitted the is_sqlite attribute used by the app lifespan; the fixture was changed to subclass MarketStore. CI #1072 (run ID 50375770210) then completed SUCCESS with 578 tests and all remaining workflow stages passing.
- During the CI full-stack smoke, the OKX upstream collection returned two failures; the new API correctly exposed degraded rather than healthy. Hyperliquid remained not_configured because no accounts were supplied. This is a CI environment smoke observation, not proof of live upstream data availability.
- No Railway deployment or collector activation was performed. No Paper Observer, market-data soak, or real-money execution was started.

Next gate: inspect auxiliary collector status and lifecycle under controlled DEMO conditions. Keep the existing collectors read-only, do not enable Railway services or Paper Observer without explicit approval, and preserve the distinction between deterministic CI success and live-source availability.



## 30. Market-flow data-quality hardening and API source-health metadata — CI #1074 / #1076 verified

### Aggregate trade validation
- `analyze_flow_liquidity` now validates each accepted trade before duplicate-ID suppression. All prices and quote quantities must be finite and strictly positive, and aggressor side must be exactly `buy` or `sell`.
- This closes a defensive gap where malformed duplicate rows could be discarded before validation, and malformed zero/negative quote values could distort CVD/volume if present in legacy or corrupted storage. Normal ingestion already validates positive price, base quantity, quote quantity, and side.
- Regression tests cover zero/negative prices, zero/negative quote quantities, and malformed duplicate replay. CI #1074 (run ID `50378743688`) SUCCESS: 585 tests, Ruff, operational script/portal syntax, encrypted backup and isolated restore, Compose validation, isolated DEMO smoke, and full Compose smoke.

### Flow analytics source health
- `/v1/market/flow-analytics/{symbol}` now fetches both configured stream heartbeats and includes `source_health.aggregate_trades` and `source_health.orderbook`.
- Aggregate-trade health reports collector status/heartbeat age/future timestamp, trade freshness and age, latest trade time, in-sample coverage, gaps, duplicate IDs, and truncation.
- Order-book health reports collector heartbeat state and the latest persisted sample's local receive age and sequence-synchronization status.
- Incomplete/truncated trade coverage is downgraded from `fresh` to `degraded`; no trade rows produce `unknown`; a degraded heartbeat is preserved as degraded even with no trade rows. Missing/stale/future-dated source signals do not become healthy.
- Added API regressions for healthy source health, degraded heartbeat, unknown book state, truncated history, and no-trade/degraded-heartbeat handling.
- CI #1075 was cancelled because a follow-up correction was pushed before completion; it was superseded by CI #1076. CI #1076 (run ID `50379292395`) SUCCESS: 588 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.

### Integration boundary / remaining gate
- The flow analytics source-health object is observability metadata, not a trading permission.
- Paper Observer is currently a read-only mark-to-market process using timestamped CoinGecko USD marks; it does not consume aggregate-trade/order-book analytics as strategy signals.
- PaperExecutionController's `PaperRiskContext.market_data_fresh` remains caller-supplied boolean evidence. There is no typed automatic derivation from configured stream health and data-quality reports yet. This is a required integration gate before any strategy-driven paper execution can be considered trustworthy.
- No Railway deployment, collector activation, Paper Observer run, market-data soak, or real-money execution was started.

Next: define a typed, fail-closed market-data evidence contract for PaperExecutionController, with explicit required symbols/streams, heartbeat/sample freshness, trade continuity/truncation, and order-book synchronization. Test missing, stale, degraded, future-dated, partial, and healthy cases. Keep execution disabled pending review.



## 31. Typed fail-closed market-data evidence gate — CI #1085 verified

### Contract
- Added `src/bot/market_data_quality.py` with immutable `MarketDataQualityReport`. The current version intentionally supports only `BTCUSDT`; it parses the current `/v1/system/status` and `/v1/market/flow-analytics/BTCUSDT` response shapes.
- The parser requires storage ready and `live_execution_enabled=false`; healthy BTC 1m candle freshness; healthy aggregate-trade and order-book stream status, heartbeats, and samples; fresh flow trade status; contiguous in-sample trade coverage; zero trade-ID gaps, duplicates, and future-dated trades; no truncated history; healthy order-book flow source and sample; and fresh latest bucket order-book context.
- Missing, stale, degraded, future-dated, mismatched, truncated, or partial evidence creates a `blocked` report with stable reason codes. Healthy reports require every timestamp/age and status to be present and within explicit bounds.
- `to_payload()` includes the evidence and reasons and explicitly sets `execution_authorized=false`.

### Risk integration
- Replaced `PaperRiskContext.market_data_fresh: bool` with `market_data_quality: MarketDataQualityReport | None`.
- `PaperExecutionController` passes the typed report to Risk Runtime.
- `evaluate_and_record_risk_decision` no longer accepts a free-form market-data boolean. It derives the boolean only when the input is a `MarketDataQualityReport` with `is_healthy is True`; missing or wrong-type evidence blocks. The serialized report/reasons are persisted in the risk event health payload.
- Updated direct Risk Runtime and Paper ledger test callers to require the typed evidence object. Added regressions proving that missing evidence blocks at both controller and Risk Runtime boundaries and that the reason is persisted.
- Updated Paper Observer, scheduler, and reconciliation test fixtures. The Observer remains a CoinGecko mark-to-market process; it does not consume flow analytics as a strategy signal.

### Verification
- CI #1080 identified remaining test fixtures still constructing `PaperRiskContext` with the removed boolean; those fixtures were migrated.
- CI #1082/#1083 exposed direct test calls to Risk Runtime still passing the legacy boolean and one outdated expected reason; those callers/assertions were corrected.
- CI #1084 passed all 600 tests but Ruff found one unused import; removed it.
- CI #1085 (run ID `50381860080`) SUCCESS: 600 tests, Ruff, shell/portal syntax, encrypted backup and isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- No Railway deployment, collector activation, Paper Observer run, market-data soak, or real-money execution was started.

### Remaining integration gate
- The typed report parser is implemented and Risk Runtime enforces it, but no production strategy currently fetches the two API payloads and constructs the report automatically. A read-only evidence-provider adapter and supervised DEMO soak are still required.
- The current report is BTCUSDT-only and does not by itself prove the identity/freshness of the caller's separate `MarketObservation` price. A future adapter must bind the evidence to the exact strategy market observation and quote identity before any strategy activation.
- Keep all execution disabled until that adapter, identity binding, soak, and review are complete.



## 32. Read-only market-data evidence provider — CI #1087 verified

- Added `MarketDataEvidenceProvider` to `src/bot/market_data_quality.py`. It accepts injected asynchronous fetch functions for system status and flow analytics, fetches sequentially, then builds a single typed `MarketDataQualityReport` at a checked timestamp.
- The provider intentionally owns no HTTP client, base URL, credentials, or API token. The caller must supply an appropriately authenticated/internal API adapter. This keeps credential and network policy outside the quality contract.
- Fetch failures are fail-closed. It attempts both sources independently, preserves any valid response for diagnostics, and appends `system_status_fetch_failed` and/or `flow_analytics_fetch_failed` reason codes. A fetch error cannot result in a healthy report.
- Tests cover successful ordered fetch, system-status failure, and simultaneous failure of both sources.
- CI #1087 (run ID `50382936933`) SUCCESS: 603 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- No Railway deployment, collector activation, Paper Observer run, market-data soak, or real-money execution was started.

### Remaining gate
- Bind the typed report to the exact market observation used by the strategy: venue/provider, symbol and quote currency, bid/ask, source capture time, exchange event time, and observation identity. A healthy feed report alone does not prove that the separate `MarketObservation` price came from that feed.
- After identity binding, add a read-only supervised DEMO soak that records source health and rejected/missing evidence without creating fills. Keep execution disabled until this is reviewed.


## 33. Exact market-observation evidence binding — CI #1096 / #1097 verified

### Binding contract
- MarketDataQualityReport now validates the report against the exact MarketObservation before it can be bound. It requires the supported BTCUSDT report, Paper instrument (paper, BTC/USD), Binance Spot underlying source (binance, BTCUSDT, binance_spot_diff_depth), USDT source quote currency, exact bid/ask, exact local sample-capture timestamp, and exact exchange event timestamp.
- The capture and exchange clocks are independently checked against the report's checked_at; missing, stale, or future-dated values fail closed.
- The canonical observation fingerprint covers venue, symbol, observed timestamp, bid, ask, last, and the complete metadata mapping. is_bound_to revalidates the source evidence and recomputes both the candidate and stored-observation fingerprints, so changing/reusing a report with another quote fails closed.
- The fingerprint is a deterministic integrity binding, not a cryptographic signature from Binance. It prevents accidental or internal substitution after report construction; it does not independently authenticate upstream exchange messages.
- Risk Runtime derives its market-data gate from a healthy report bound to the exact observation and persists the evidence/fingerprint in the risk event. PaperBroker.simulate rejects if the risk result's evidence is not bound to the exact market argument. simulate_and_record_paper_fill calls the guarded broker before writing the fill, so the direct ledger bridge does not bypass this gate.

### Regression coverage and verification
- Added mismatch cases for venue, symbol, capture timestamp, bid, ask, source name, source venue, source symbol, quote currency, exchange event timestamp, and a report whose own symbol is not BTCUSDT.
- CI #1096 (run ID 50387969782) SUCCESS: 606 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- Follow-up review added an explicit BTCUSDT report-symbol guard and regression. CI #1097 (run ID 50388631133) SUCCESS with the same 606-test suite and all workflow stages.
- During the isolated full-stack CI smoke, public Binance WebSocket connections returned HTTP 451 from the GitHub runner. The collector/API health correctly reported degraded/unknown rather than healthy. This is a runner-network restriction/observation, not a completed live-feed soak and not proof of connectivity from Railway or the user's location.
- No Railway configuration/deployment changed, no persistent collectors or Paper Observer were started, and no real-money execution occurred.

### Remaining gate
- The evidence provider is still an injected adapter; no production strategy automatically fetches both payloads and binds the report to a strategy observation.
- Next implement a supervised, read-only DEMO observation/soak path with durable diagnostics and zero fills. Before any run, confirm the intended network/API route can access Binance and verify that the mode cannot create orders or ledger fills. Do not activate it on Railway or start Paper Observer without separate approval.


## 34. Read-only DEMO integration audit — 2026-12-19

### Verified component boundaries

- `run_collector()` supervises the existing read-only market ingestion tasks: Binance Spot order-book streams, aggregate trades, candle polling, THORChain pool snapshots, stablecoin quotes and news. It is a separate continuous entry point; it is not launched by `python -m bot`.
- `MarketDataEvidenceProvider.collect()` sequentially fetches system status and flow analytics, validates the combined report, constructs the paper BTC market observation, and returns a report with that observation bound as `report.market_observation`. It owns no network client or credentials; fetch functions are injected.
- `PaperExecutionController.execute_once()` accepts an explicit strategy adapter, market observation, risk context and idempotency keys. It reconciles the paper ledger, persists the risk decision, applies the guarded broker, then writes a simulated fill. This is a one-intent orchestration method, not a background strategy loop.
- `Paper Observer` and its scheduler are separate read-only valuation/observation services. They mark an existing paper portfolio; they do not generate strategy proposals or invoke the paper broker.
- `src/bot/__main__.py` remains a safe starter: it validates the YAML mode and logs startup, but does not supervise the collector, evidence provider, strategy or Paper Controller.

### Integration gap

There is no autonomous end-to-end loop connecting fresh market ingestion → API source-health endpoints → `MarketDataEvidenceProvider` → a strategy adapter → `PaperExecutionController`. This is intentional for now: there is no approved production strategy adapter, and a feed-health report alone must never create a trade intent. Do not describe the repository as an autonomous trading bot.

### Next safe implementation stage

1. Build a standalone, opt-in read-only market-data soak harness that calls only the existing read-only system-status and BTCUSDT flow-analytics endpoints.
2. Keep the harness structurally separate from `PaperExecutionController`, `PaperBroker`, paper ledger writes and all live-order clients. It must record bounded health summaries, distinguish healthy/degraded/blocked samples, support graceful cancellation and bounded test cycles, and default to disabled.
3. Test the harness with injected fixtures/fetchers only: healthy report, missing/stale sources, malformed payloads, endpoint failures, cancellation, and bounded cycles. Verify no trade proposal, risk audit or paper fill is created.
4. Review the harness and its operational configuration before any real external-feed soak. No Railway collector/soak activation or Paper Observer run without separate explicit approval.
5. Only after sufficient read-only soak evidence should a separate strategy-to-paper integration be designed. It must require an explicit strategy, complete portfolio evidence, idempotency keys, exact observation binding and a separately reviewed paper-only activation gate.

### Latest verified code and CI

- Working branch: `foundation/modular-bot`.
- Latest code HEAD: `8ccb8c825ee9ac9872d042e5487c7241df62a47a`.
- CI #1113 (run ID `50396222199`) completed SUCCESS; job `test` SUCCESS.
- CI #1112 (run ID `50395563120`) completed SUCCESS; job `test` SUCCESS.
- The latest change strictly validates Binance REST snapshot `lastUpdateId` before returning the snapshot; it no longer coerces malformed values through `int()`. Regression tests cover booleans, fractions, strings, negative values and missing IDs.
- These are automated repository checks. They are not a live Binance soak, production-readiness claim, or profitability evidence.
- Railway configuration and deployments were not changed; no collectors, soak harness, Paper Observer or real execution were started.


## 35. Read-only market-data soak harness implementation — 2026-12-19

This addendum supersedes the earlier next-stage wording in section 34.

### Implemented

- Added `src/bot/market_data_soak.py` as a standalone, opt-in harness over the existing read-only `/v1/system/status` and `/v1/market/flow-analytics/BTCUSDT` API endpoints. It reuses `MarketDataEvidenceProvider`; no parallel market-data collector was introduced.
- The reusable runner accepts injected async fetch functions. Each endpoint call has a bounded timeout (0.1–30 seconds); cycles are bounded (1–1,000), interval is bounded (0–3,600 seconds), and cancellation returns a partial summary.
- Per-cycle status is `healthy`, `degraded` or `blocked`. Summaries retain only a bounded set of reason codes, duration and four source ages: trade, trade heartbeat, order-book sample and order-book heartbeat. Full API payloads and provider exception text are not retained or logged.
- The CLI requires `MARKET_DATA_SOAK_ENABLED=true` and an explicit `MARKET_DATA_API_BASE_URL`; otherwise it exits without network access. It is not wired into `python -m bot`, the API lifecycle, the collector or Railway.
- The module has no imports/calls to PaperExecutionController, PaperBroker, paper-ledger writes, Risk Runtime, strategy adapters, exchange account clients or live-order interfaces. It cannot create risk-audit events, strategy intents, fills or portfolio mutations.
- Added eight focused tests covering healthy cycles, degraded and malformed evidence, endpoint failure/timeout, graceful cancellation, bounds, disabled-by-default operation and absence of execution dependencies.

### Verification

- Initial CI #1115 identified a bounded-summary test that did not retain an endpoint failure reason code. The summary now prioritizes fetch-failure codes before applying its 32-code cap.
- CI #1116 (run ID `50399875876`) passed the full workflow.
- Source-age reporting was added; a follow-up test expectation was corrected to respect timestamp-derived age rather than the rounded API field.
- CI #1118 (run ID `50400511906`), HEAD `a0953563c57b1f9e264974385a7daa866c249869`, completed SUCCESS: 640 tests passed, Ruff passed, encrypted backup/isolated restore passed, Compose validations passed, isolated DEMO smoke passed, and full Docker smoke passed.

### Current gate and non-actions

- The harness has only been tested with deterministic fixtures/fake fetchers. No external-feed soak has been run.
- No Railway deployment/configuration changed; no collector, harness or Paper Observer was started; no strategy intent, paper fill or real-money order was created.
- Before any external-feed run, review the runbook and endpoint/network access, then obtain separate explicit approval. Do not start it on Railway by default.
- Strategy-to-PaperExecutionController integration remains separate and requires an explicitly approved strategy, complete portfolio evidence, exact observation binding, idempotency and independent paper-only risk gates.


## 36. Railway internal API probe — 2026-12-19

A bounded verifier probe was executed from Railway's private verification environment against the existing API deployment `a0813f06-68a6-4b34-9d35-562331365369` (deployed code commit `8b6e3ac7`).

- `btc-readonly-api-soak` (`d1ea4843-3311-4863-b02b-f9cb9ad79185`) — VERIFIED. Four cycles successfully fetched HTTP 200 JSON from `/v1/system/status` and `/v1/market/flow-analytics/BTCUSDT`. This proves private endpoint reachability only.
- `btc-feed-freshness-gate` (`ece48059-1f81-4634-a45f-d8a7324d6112`) — FAILED as expected for missing feed evidence: storage `ready`, `live_execution_enabled=false`; BTC aggregate trades and trade heartbeat `unknown`, ages null; BTC order-book, order-book heartbeat and sample `unknown`, ages null.
- The API has no public domain; the check used Railway's private target URL. No public endpoint was created.
- No collectors, soak process or Paper Observer were started; no Railway configuration was changed; no paper fill or real order was created.

The external feed soak is therefore **not yet complete**. The API endpoints are reachable, but the database contains no fresh BTC market feed evidence. The next operation requires separate explicit approval to start the existing read-only Binance market-data collectors on Railway. Only after that should the Python `market_data_soak` runner be started for a bounded soak. Strategy, paper execution and live trading remain disabled.


## 37. Bounded BTCUSDT Railway feed probe — 2026-12-19

### Code and CI

- Added `src/bot/btc_feed_probe.py`, `tests/test_btc_feed_probe.py` and `docs/BTCUSDT_READ_ONLY_FEED_PROBE.md`. The entry point is disabled by default, requires explicit opt-in and PostgreSQL, is hard-capped at 900 seconds, and runs only BTCUSDT aggregate trades plus sequence-checked order-book depth.
- Commit `385a3d47f552365e8030708ac8a89362809f4a4e`; CI #1121 completed SUCCESS.
- The live API report initially read the order-book update identity from `payload.lastUpdateId`, while the collector persists it in the `OrderBookSample.last_update_id` database column. Commit `b9a33c66c3dd67ad8f4f24e9a3205af7dc5bd9ed` corrected the API to use the persisted column and updated the test fixture.
- CI #1122 (run ID `50406957760`) completed SUCCESS: 644 tests passed, Ruff passed, encrypted backup/restore passed, Compose validations passed, isolated DEMO smoke passed and full Docker smoke passed.

### Bounded Railway run

- Temporary worker service `btc-feed-probe` (service ID `832a9240-5470-4f8b-94e2-0dfdb6b95acb`, deployment `64990cf7-0cb5-4fb8-a9d8-ebcdcc3748c2`) ran in Amsterdam from 2026-12-18 22:55:12 UTC until its 900-second duration limit at 23:10:12 UTC. It closed the DB connection at 23:10:17 UTC.
- Scope was exactly two read-only Binance Spot BTCUSDT streams: aggregate trades and diff-depth order book. No candle, news, THORChain or other-symbol collectors were started. No Paper Observer, strategy, Risk Runtime, paper execution, simulated fill or live order was started.
- `btc-trade-contiguous-hold-10m` (`dc1b800d-d7c2-48df-93e5-6c107a92161a`) — VERIFIED after a 10-minute hold. The internal flow-analytics endpoint repeatedly returned HTTP 200 with contiguous persisted BTCUSDT trade history.
- `btc-orderbook-fresh-hold-10m` (`b1b0bb2e-c969-49cb-91d3-d8d3048576bc`) — VERIFIED after a 10-minute hold. The internal order-book endpoint repeatedly returned HTTP 200 and a fresh `sequence_synchronised` BTCUSDT sample.
- A temporary API mirror using the current code and the existing DB was used to run the Python soak harness. The mirror had Paper Observer, paper valuation and copy-trading loop explicitly disabled and was deleted afterward.
- The Python harness completed four cycles: 0 healthy, 4 degraded, 0 blocked. It ran after the collector had reached its 15-minute limit and stopped, so heartbeat/sample ages had already exceeded the 30-second freshness gate. It also reported missing candle evidence; candle collection was deliberately outside the approved worker scope. The order-book stream status remained below the full readiness gate because its liquidity-history calibration requires at least 200 samples across 2,700 seconds (45 minutes).
- A combined freshness gate therefore remains **not passed**. Do not interpret the two successful source-specific 10-minute verifiers as full market-data/Risk Engine readiness. Do not weaken the 45-minute liquidity-history gate to make a short probe pass.

### Cleanup, cost and non-actions

- Both temporary Railway services (`btc-feed-probe` and `btc-feed-api-check`) were deleted and verified absent. The environment has only the pre-existing `api` and `Postgres` services, with no staged changes. Existing API and PostgreSQL configuration was not changed; no public domain was created.
- Temporary worker usage was approximately $0.00078 and temporary API mirror usage approximately $0.00042 (about $0.0012 combined). Railway reported $5 trial credit balance, current bill $0 and projected bill $0.
- No strategy intent, paper fill, portfolio mutation or real-money order was created.

### Current gate

Feed persistence and 10-minute source-specific continuity/freshness are evidenced. Full quality remains fail-closed because candle evidence was intentionally not collected, the harness was run after feed shutdown, and liquidity-history calibration needs a longer baseline. A separately approved longer read-only run with the required candle evidence is needed before reconsidering the full evidence gate. Strategy and execution remain disabled.


## 38. Corrected BTCUSDT data qualification preparation

A review of the order-book history gate found that its unchanged qualification requires at least 200 strictly increasing samples over 2,700 seconds. Exactly 2,700 seconds at the normal 15-second cadence yields about 181 samples; the dedicated probe therefore allows 3,600 seconds, enough to fill the API's 240-sample history window (about 3,585 seconds of span). It collects BTCUSDT 1-minute candles alongside aggregate trades and sequence-checked depth without changing the normal collector cadence or any quality threshold.

The next full harness must run concurrently with the three active read-only sources. The previous Python harness run was sequenced after worker shutdown and remains degraded; it is not evidence of a passing full gate. The updated 60-minute probe has not been launched. Separate explicit approval remains required for any Railway run beyond the previously approved 15-minute scope.


## 12. Verified update — 2026-12-19 (BTCUSDT feed probe and diagnostics)

- A separately approved 60-minute, BTCUSDT-only read-only feed probe completed. The accompanying 10-cycle API soak did not pass: 0 healthy, 10 degraded, 0 blocked. Trade freshness/heartbeat/continuity and order-book validity/stream/sample readiness did not qualify. Candle REST polling and the initial depth snapshot returned HTTP 200, but that alone does not establish healthy WebSocket persistence.
- The temporary probe, read-only API mirror and soak verifier were deleted after the run. Only the pre-existing API and PostgreSQL services remained; their configuration was not changed. No Paper Observer, strategy, Risk Runtime, PaperExecutionController, paper fills or live orders were started.
- Root cause remains undetermined because the temporary service logs were not retained with sufficient lifecycle detail. It would be incorrect to attribute the failure to Binance, network connectivity or database persistence without further evidence.
- Added structured, rate-limited lifecycle logs to the Binance Spot order-book and aggregate-trade stream clients: connection attempt/open, first depth event, REST snapshot ID, successful snapshot bridge, event/sample counters, latest update ID, and clean stream end. Existing supervisor exception logs retain traceback/cause context for connection, validation and persistence failures.
- Added regression tests asserting the order-book bridge/sample diagnostics and aggregate-trade connection/event/end diagnostics. No freshness thresholds, sequence rules, sampling cadence, or execution boundaries were relaxed.
- Python CI run #1133 (50423629572) on code commit e191dc429ae78682d8590885c2709550f972f8ab: SUCCESS — 645 tests passed; Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke and full Compose smoke all passed.
- Next evidence gate: review the new logs during a separately approved bounded read-only test. No new Railway run is authorized by this audit update. Do not start any strategy, Paper Observer, risk runtime or execution path.

## 2026-12-19 — Documentation and CI follow-up for aggregate-trade recovery

- Confirmed CI #1161 (run ID `50486295087`, commit `d7f47a41eb1bae0bcf31e21583da607ff9140a74`) completed SUCCESS. All workflow stages passed: Python tests against SQLite and PostgreSQL, Ruff, shell/portal syntax, encrypted backup and isolated restore, Docker Compose validation, isolated DEMO build/smoke, and full Compose build/smoke.
- CI #1160 had exposed a time-dependent test fixture, not a recovery defect: the API candle fixture used a fixed historical date that eventually crossed the production freshness threshold. The fixture now derives its candle timestamp relative to the runtime clock; production freshness criteria were not relaxed.
- The reconnect-recovery implementation remains automated-test verified only. It backfills forward from the latest persisted aggregate-trade ID, with a 20-page/20,000-row fail-closed limit; it does not audit or repair older interior historical holes below that high-water ID. Real WebSocket disconnect/reconnect behavior remains unverified.
- No Railway deployment/configuration change or new external-feed test was made. Existing API/PostgreSQL services remain untouched. No collector, Paper Observer, strategy, Risk Runtime, paper execution or live order was started.


## 2026-12-19 — REST/WebSocket aggregate-trade replay reconciliation

- Railway diagnostic logs exposed `ValueError: Aggregate trade ID replay has conflicting payload` after REST backfill succeeded and the buffered/live WebSocket stream delivered the same aggregate ID.
- Root cause confirmed by source review: REST normalization substitutes trade time for missing Binance event time `E` and tags source `binance_spot_aggtrade_rest`; WebSocket uses the exchange event time and source `binance_spot_aggtrade`. The old payload hash incorrectly treated these transport metadata fields as economic identity.
- Fixed `MarketStore.save_aggregate_trades`: identity hash now includes symbol, aggregate ID, price, quantity, quote quantity, trade time and aggressor side; source and event time are excluded. A matching WebSocket replay upgrades an existing REST row to WebSocket provenance/event time. Economic conflicts remain fail-closed.
- Regression test covers REST-first insert, REST duplicate, WebSocket replay/metadata upgrade, and rejection of a changed quantity.
- CI #1165 (run ID `50493186250`, commit `4585a8f6b60b328c7d92c983a6b4ebe6284e3cde`) completed SUCCESS: SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/restore, Compose validation, DEMO smoke and full Compose smoke all passed.
- Railway attempt was diagnostic, not a passed soak: runner stopped on the defect. Temporary runner and PostgreSQL service were deleted; deletion of its detached volume was submitted and was still applying at last status check. Original API and PostgreSQL stayed Online and were not reconfigured. No strategies, Paper Observer, Risk Runtime, paper execution or live orders were started.
- Next gate: after confirming temporary volume cleanup and reviewing the final CI, repeat the bounded read-only external-feed test. Do not treat automated CI as evidence of real-world feed continuity.


## 2026-12-19 — Concurrent BTC feed soak orchestration prepared

The previous 60-minute Railway run's final soak was launched after both collector probe processes had stopped, so stale/inactive heartbeat results were not a valid concurrent feed-quality measurement. The bounded probe now supports an explicitly opt-in concurrent API soak task that runs inside the same process lifetime as the BTCUSDT aggregate-trade, sequence-checked depth and 1-minute candle collectors. It requires both `BTC_FEED_PROBE_CONCURRENT_SOAK_ENABLED=true` and `MARKET_DATA_SOAK_ENABLED=true`, an explicit private API base URL, and a schedule that fits at least 30 seconds before collector shutdown. Default remains disabled. The runbook now prescribes one continuous 3,600-second probe with the 10-cycle soak scheduled after 3,060 seconds; it rejects a schedule that cannot finish within the collector window.

This is code and fixture-test preparation only. No Railway services were started, no deployment/configuration changed, and no new external-feed test was authorized or run. AI Hub remains paused. Next step after CI: request a separate explicit approval for one isolated read-only Railway run (max cost and duration stated before launch). No strategies, Paper Observer, Risk Runtime or execution paths.

