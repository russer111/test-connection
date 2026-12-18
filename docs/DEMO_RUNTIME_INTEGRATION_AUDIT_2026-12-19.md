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

## Next implementation stage: read-only soak harness

Build a separate opt-in harness that polls only the existing read-only system-status and BTCUSDT flow-analytics endpoints.

Required safety properties:

- Disabled by default; no automatic startup from API or `python -m bot`.
- Uses injected fetch functions and bounded request timeouts.
- Supports bounded test cycles and graceful cancellation.
- Classifies each sample as healthy, degraded or blocked; missing, malformed, stale or mismatched evidence is never treated as healthy.
- Emits bounded operational summaries with source ages and reason codes; never logs secrets or full untrusted provider payloads.
- Must not import or call `PaperExecutionController`, `PaperBroker`, paper-ledger write functions, exchange account clients or live-order interfaces.
- Must not create risk-audit events, strategy intents, paper fills or portfolio mutations.
- Tests use deterministic fixtures/fake fetchers only; tests must verify no trading-side effects.

## Acceptance sequence

1. Implement the harness and focused tests.
2. Run focused tests, Ruff, then the full CI workflow.
3. Review the dependency graph and confirm the harness cannot reach paper execution or live-order modules.
4. Prepare an operational runbook with start/stop, expected status categories, log retention and abort conditions.
5. Ask for separate approval before any external-feed soak. No Railway activation, collector startup or Paper Observer run is implied by this implementation plan.
6. Only after sufficient read-only soak evidence, design a separate paper-strategy integration with an explicitly approved strategy, complete portfolio inputs, exact market-observation binding, idempotency and independent risk gates.

## Latest verified code state

- Repository: `russer111/test-connection`
- Branch: `foundation/modular-bot`
- Code HEAD: `8ccb8c825ee9ac9872d042e5487c7241df62a47a`
- CI #1113, run ID `50396222199`: completed SUCCESS; job `test` SUCCESS.
- CI #1112, run ID `50395563120`: completed SUCCESS; job `test` SUCCESS.
- The latest code change rejects malformed Binance REST depth snapshot `lastUpdateId` values before they can be coerced; tests cover bool, fractional, string, negative and missing values.
- No live Binance soak, Railway configuration change, collector activation, Paper Observer run or real-money execution has occurred.

This audit describes repository structure and CI evidence only. It is not proof of live-feed availability, production readiness or profitability.
