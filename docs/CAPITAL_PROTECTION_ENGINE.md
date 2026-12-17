# Deterministic capital protection engine — first milestone

## Scope

`src/bot/protection.py` is a pure, deterministic decision module. It evaluates a typed risk snapshot and emits one of four states:

1. `allow_new_risk`
2. `pause_new_risk`
3. `reduce_exposure_review`
4. `global_kill_switch`

It never places orders, transfers assets, signs transactions, or automatically reduces a position. Every returned decision has `execution_authorized=false`. A reduction is a human-review proposal, not an instruction to trade.

## Default thresholds (initial engineering placeholders)

| Signal | Pause / review threshold | Critical latch |
| --- | ---: | ---: |
| BTC 5-minute absolute move | 3% pause; 5% exposure review | — |
| Realized volatility, 1 hour | 8% pause | — |
| THORChain pool liquidity decline, 1 hour | 20% pause; 30% review | 60% |
| Stablecoin depeg | 1% review | 5% |
| Oracle divergence | 2% pause | 10% |
| Portfolio exposure / NAV | 50% review | — |
| Snapshot age | over 30 seconds pauses new risk | — |
| BTC feed / THORChain feed / collector state | anything other than `healthy` pauses new risk | — |
| Protocol incident flag | — | immediate latch |

These values are initial conservative software defaults, not statistically calibrated trading parameters or validated safe limits. They must be reviewed against historical data, venue behavior, asset composition and the actual risk mandate before being used operationally. Percentage signals must be normalized consistently by the upstream data adapter.

## Fail-closed behavior

- Missing/stale/future-dated risk snapshots pause new risk.
- BTC, THORChain or collector states other than `healthy` pause new risk.
- Review-level events require manual exposure review and keep new risk disabled.
- Critical events latch the global kill switch. The latch remains active after the signal disappears.
- Reset requires explicit manual approval and rejects reset while a critical protocol incident, liquidity loss, depeg or oracle divergence remains active.
- A reset does not override other active pause/review conditions: the next evaluation can still block new risk.

## Tests

`tests/test_protection.py` exercises normal operation, stale/missing feeds, volatility, rapid BTC movement, liquidity decline, stablecoin depeg, oracle divergence, concentration review, critical latching and manual reset restrictions.

## Integration boundary

This module is currently a tested library component, not yet connected to live BTC/THORChain metrics, portfolio balances, protocol incident feeds, the portal risk cockpit or Telegram. The watchdog separately monitors service and market-data freshness. Next work is to build audited adapters and a versioned risk snapshot, persist every decision with its input provenance, display the result in the portal, and run historical replay/fault-injection tests.

Live execution remains disabled. A kill switch inside an application cannot guarantee capital preservation or stop external wallet activity.


## CI verification

GitHub Actions run `50073773610` (run 143) completed successfully with **44 passed, 1 warning**. Ruff, shell syntax, encrypted PostgreSQL backup/isolated restore, Compose configuration and full Compose build/start smoke-test all passed. This validates the module and current Compose stack in CI; it does not validate real-market calibration or integration with live portfolio data.


## Versioned input-coverage endpoint — first integration slice

The read-only API exposes `GET /v1/protection/inputs`. It returns schema version `1.0`, generation timestamp, source observations and freshness, unhealthy inputs, missing required metrics, and explicit authorization flags.

Currently observed inputs:
- Binance BTC 1-minute candle freshness.
- Latest THORChain Midgard pool snapshot freshness.
- Market collector heartbeat freshness/status.

The response deliberately lists the following as missing until dedicated adapters and validated calculations exist:
- Portfolio exposure and NAV.
- Stablecoin depeg/reserve status.
- Oracle divergence.
- Protocol incident status.
- Realized volatility and 5-minute BTC move.
- Pool liquidity change over time.

The endpoint is fail-closed: missing, unknown, stale, degraded or future-dated observations are marked unhealthy; incomplete coverage is blocked. Even when all declared input slots are present and healthy, the response only says `ready_for_manual_review`; `new_risk_allowed` and `execution_authorized` remain false. This endpoint is an observability contract, not a trading signal and not yet a persisted engine decision.

The API endpoint and contract have targeted tests for incomplete coverage, unhealthy inputs, future-dated observations and the invariant that this layer never authorizes risk or execution. The complete CI result for this change must be recorded only after its GitHub Actions run finishes successfully.



## Immutable audit trail for protection snapshots

Every distinct `GET /v1/protection/inputs` observation is now persisted in `protection_audit_events`. A canonical SHA-256 fingerprint excludes the generation timestamp and volatile age counters, so repeated dashboard polling against the same source observations is deduplicated while a changed source timestamp/status or changed missing-input set creates a new event.

The record stores event type, schema version, protection state, UTC generation timestamp, fingerprint and the complete JSON snapshot payload. The table is created by Alembic revision `0005_protection_audit_events` (file `migrations/versions/0005_protection_audit_events.py`); production PostgreSQL schema remains migration-managed.

- `GET /v1/protection/events?limit=50` returns the latest persisted snapshots for review.
- `GET /v1/protection/inputs` returns the audit event ID associated with the current snapshot.
- Audit storage failure returns HTTP 503 rather than silently presenting an unrecorded protection assessment.
- The snapshot remains fail-closed: no risk or execution authorization is ever granted.

This is an append-only application-level audit history for input snapshots, not a tamper-proof ledger. Database administrators can still alter records; production hardening should add restricted DB roles, external immutable/WORM retention, access logging and backup verification. It records input coverage, not portfolio actions or executed transactions.


## Market-derived risk metrics — first calculation slice

The protection input endpoint now requests the six latest persisted BTCUSDT 1-minute candles and the two latest observations for the latest THORChain pool.

BTC metrics:
- Five-minute percentage move from first to last close.
- Five-minute realized volatility using the square root of the sum of squared close-to-close log returns.
- Requires six consecutive one-minute candles and a fresh latest close; gaps, insufficient history, non-positive closes and stale/future timestamps are not treated as healthy.

Pool metric:
- Percentage change in reported USD liquidity between the two latest observations.
- Includes pool name, both liquidity values, elapsed observation seconds and latest observation age.
- Requires two time-ordered observations with valid positive prior liquidity and a fresh latest observation.

These are descriptive short-window metrics, not calibrated risk limits or predictive signals. They do not yet establish a portfolio risk score. Portfolio NAV/exposure, stablecoin reserve/depeg, oracle divergence and protocol incident inputs remain missing; the engine continues to prohibit new risk and execution.


## BTC pool price divergence check

The input snapshot compares the latest fresh BTCUSDT close from Binance with the latest fresh `BTC.BTC` Midgard pool `assetPriceUSD`. It reports percentage divergence and a provisional 1.0% review threshold. A larger absolute deviation changes the input state to `review_required`, which blocks the snapshot. If either source is stale or unavailable, the metric is stale/unknown and also blocks.

This is an external-market-vs-pool price consistency check, not a direct read of every THORChain oracle or consensus feed. The 1.0% threshold is explicitly uncalibrated and must be validated against historical data, normal spreads, latency and market conditions before production use.


## Stablecoin price depeg monitoring

A read-only DeFiLlama adapter polls the public stablecoins endpoint with current prices enabled. The default configurable watchlist is `USDT,USDC,DAI,USDS,USDE`; only USD-pegged entries with a numeric quote are persisted. Missing quotes are not converted to zero, duplicate symbols are treated as ambiguous provider data, and stale observations block the input.

The collector persists observations in `stablecoin_price_observations` (Alembic revision `0006_stablecoin_prices`). The API evaluates the latest quote for every configured symbol and reports per-asset prices/deviations plus the worst absolute deviation. The provisional review threshold is 0.5%; a breach becomes `review_required` and blocks the snapshot. The threshold is uncalibrated and should be validated against historical data, provider methodology and market conditions.

Important limits:
- DeFiLlama is one aggregated price source here, not an independent multi-oracle consensus.
- A price near $1 is not proof of collateral quality, reserve sufficiency, legal claim, redemption liquidity or issuer solvency.
- Stablecoin reserve/redemption attestation remains an explicit missing input and continues to block the complete Capital Protection snapshot.


The system status endpoint also exposes the stablecoin monitor state. The independent watchdog treats missing, stale or `review_required` stablecoin observations as operational issues and routes them through the existing deduplicated Telegram alert path when credentials are configured. This alert does not itself execute a trade or change a wallet.


## Protocol incident review gate from the news feed

The protection snapshot now reads recent `critical_review` and `high_review` articles from the persisted news feed over a rolling 24-hour window. It also requires a recent successful `news_collector` heartbeat. Any high-priority item changes the input to `review_required` and includes its title, source, trust tier, severity, tags and URL for human verification. Missing or stale news collection remains unknown/stale/degraded and blocks the snapshot.

The same state is exposed in `/v1/system/status`; the watchdog raises a deduplicated operational alert for stale monitoring or review-required incident reports. The portal displays the number of reports requiring review.

This is keyword triage over configured RSS/Atom feeds, not confirmed incident intelligence and not exhaustive coverage of the crypto ecosystem. A feed with no flagged articles is not proof that no incident exists. Critical decisions still require verification against primary protocol, exchange and chain sources. No LLM can clear this gate.


## Read-only portfolio NAV and exposure input

A local, git-ignored `config/portfolio.yaml` can contain public asset quantities and quote references only. The example template is `config/portfolio.example.yaml`. Supported price sources are:
- `binance`: a stored 1-minute candle for a configured market symbol (default collector symbol: BTCUSDT; add additional symbols to `PORTFOLIO_BINANCE_SYMBOLS`).
- `stablecoin`: a fresh DeFiLlama quote for the configured USD stablecoin symbol.
- `thorchain_pool`: a fresh Midgard `assetPriceUSD` observation for the configured pool.

`GET /v1/protection/portfolio` and the protection input snapshot calculate market value, total NAV and concentration only when every configured position has a fresh valid quote. Missing configuration, missing quotes, stale prices or invalid quantities never produce a partial NAV presented as complete. The configuration parser rejects private keys, seed phrases and unknown fields. No wallet signing or transaction execution is involved.

This is a manual quantity configuration, not wallet balance discovery. It does not yet include LP position composition, unclaimed fees, debt/liabilities, derivatives, cross-chain balances or off-chain assets. Until the actual holdings configuration is supplied and independently reconciled, portfolio coverage remains unknown and the protection gate stays blocked.


### Portfolio privacy boundary

Until authenticated user-specific access is implemented, public API responses from `/v1/protection/portfolio`, `/v1/protection/inputs`, `/v1/protection/events` and `/v1/system/status` redact quantities, position names and total NAV. The complete internal snapshot is retained in the database audit record for risk evaluation and review; the public event API applies the same redaction before returning payloads. The portal therefore shows coverage status, not private account values. This is a conservative privacy boundary, not a substitute for production authentication, authorization, TLS and database access controls.
