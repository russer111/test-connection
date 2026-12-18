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
