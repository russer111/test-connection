# Risk Policy and Dashboard Contract

**Status:** implementation contract for the capital-preservation risk layer.  
**Mode:** historical research, read-only, sandbox/testnet and paper only.  
**Live execution:** not implemented or authorized.

## Responsibilities

- `strategy_performance.py` calculates descriptive equity-curve metrics: cumulative return, maximum drawdown, drawdown duration, recovery time, and worst observation-to-observation return.
- `risk_policy.py` evaluates an explicitly supplied risk profile and health inputs. It returns a deterministic state and recommended control decision; it does not place, cancel, or route orders.
- `strategy_evaluation.py` ranks only candidates whose hard gates and score inputs are complete. Risk-policy decisions must be represented in the caller's hard-gate evidence before a candidate can be considered eligible.

## Risk states

| State | Meaning | New simulated entries | Strategy action |
|---|---|---|---|
| NORMAL | All health controls pass and thresholds are below defensive levels | May be considered by upstream policy | Continue simulation |
| DEFENSIVE | Defensive drawdown threshold reached | Block | Continue monitoring; require risk reduction before re-entry |
| PROTECT | Protective drawdown or asset exposure limit reached | Block | Stop strategy and require human review |
| EMERGENCY | Emergency drawdown or daily loss threshold reached | Block | Stop strategy and require human review |
| BLOCKED | Missing/invalid profile or unhealthy/stale controls | Block | Fail closed and require human review |

These are simulation control states. They do not automatically liquidate positions or guarantee that a real venue could execute an exit.

## Profile ownership

The profile must be explicit, versioned and reviewed outside strategy optimization. It includes:

- defensive, protect and emergency drawdown thresholds;
- maximum daily loss;
- maximum per-asset exposure.

The implementation validates threshold ordering and percentage ranges. It deliberately does not choose default thresholds. A missing or invalid profile is BLOCKED.

## Fail-closed conditions

New simulated entries are blocked and the strategy is stopped when:

- market data is not fresh;
- the central Risk Gateway is unhealthy;
- the event journal is unhealthy;
- accounting is not reconciled;
- the profile or input snapshot is absent or invalid.

No missing health signal is interpreted as healthy. The upstream controller must persist the decision and its reason codes.

## Dashboard fields

The portal should display:

- current risk state and timestamp;
- active risk-profile identifier/version;
- current drawdown, maximum drawdown, daily loss and asset exposure;
- drawdown start, trough, elapsed duration and recovery status;
- data freshness, Risk Gateway health, event-journal health and reconciliation state;
- entry-block/strategy-stop decision and exact reason codes;
- last acknowledged stop and human-review status.

Unknown metrics must render as unknown, never as zero. The dashboard is observational; only the central Risk Gateway/controller may enforce simulated-entry policy.

## Implementation boundary and next integration

The pure calculation, policy and equity-integration modules are implemented with unit tests. `risk_integration.py` derives current drawdown from the observed equity curve and creates the mandatory `risk_limits` strategy hard gate from the authoritative policy decision; callers cannot supply or override that gate. Invalid equity history is BLOCKED. Daily loss and exposure remain explicit inputs and are not guessed from the equity curve.

Risk decisions can now be persisted through `MarketStore.record_risk_event` into the append-only `risk_audit_events` table. Event keys are idempotent; reusing a key with different state/profile/payload is rejected. Payloads must be finite JSON. Migration `0019_risk_audit_events` adds the production PostgreSQL schema, and SQLite test initialization includes the table. The authenticated operator endpoint `GET /v1/admin/risk/events` exposes the recorded history with no-store headers.

The storage and authenticated read path are implemented, but decision production is not yet automatically wired to a running paper engine or central order-intent gateway. A database-backed risk profile and visual portal Risk Dashboard also remain integration tasks.

No wallet seed, private key, funded exchange credential or production order endpoint is required or permitted for this work.


## Runtime decision journaling adapter

`bot.risk_runtime.evaluate_and_record_risk_decision` is the fail-closed entry point for a paper controller to evaluate one equity/risk snapshot and append its decision. It performs a journal read probe before evaluation, passes the result into the policy health gates, and then persists the decision with strategy ID, profile version, reason codes, equity drawdown metrics, exposure/loss inputs and health flags.

If the journal probe fails, the resulting decision is BLOCKED even if a subsequent append happens to recover. If the append fails or returns an invalid event ID, the adapter downgrades the returned decision to BLOCKED, disallows new simulated entries, requests a strategy stop and requires human review. The event payload excludes credentials and private keys and uses null for invalid numeric measurements.

The adapter is covered by SQLite persistence tests and failure-injection tests for read and write outages. It is an integration boundary ready for a paper controller; it is not yet invoked by a running trading engine, and it does not itself enforce strategy stops or submit/cancel orders. The future central paper Risk Gateway must call this adapter before accepting each simulated order intent and must independently reject entries when the returned decision is not NORMAL or `audit_persisted` is false.


## Persistent paper portfolio read API

The virtual portfolio ledger is exposed through authenticated, read-only operator routes:

- `GET /v1/admin/paper/portfolios` returns bounded portfolio summaries.
- `GET /v1/admin/paper/portfolios/{strategy_id}?event_limit=100` returns one portfolio, open positions, and recent append-only ledger events.

Both routes require the same strong `ADMIN_API_TOKEN` Bearer credential as the risk audit endpoint and set `Cache-Control: no-store, private`. Responses explicitly identify the data as virtual accounting and never imply live exchange balances or execution.

Accounting currently supports USD-quoted pairs and weighted-average cost. Cash, quantities, fees, and realized PnL are persisted transactionally. Fresh mark-to-market valuation, unrealized PnL, and immutable USD equity snapshots are implemented as a callable collection path; multi-currency conversion is not implemented. Until a complete fresh snapshot exists, the API must not present cash balance as total portfolio equity. The endpoints are read-only and cannot create portfolios, submit orders, or enable live trading.


## Paper portfolio mark-to-market calculation boundary

The pure valuation service `bot.paper_valuation.value_paper_positions` calculates USD position value and unrealized PnL only when every open position has exactly one fresh CoinGecko quote matched through an explicit ticker-to-CoinGecko-ID mapping. It rejects missing mappings, duplicate provider IDs, symbol mismatches, invalid/non-positive prices, stale quotes, future timestamps and naive timestamps. A partial valuation may show individually valued positions for diagnosis, but aggregate market value, unrealized PnL and total equity remain null until every position is valued. It does not infer a provider asset identity from a ticker symbol. Buy fees are already included in weighted-average cost basis and are not deducted a second time.

The calculation layer is complemented by `bot.paper_valuation_collector.collect_paper_equity_snapshot`, which reads the persisted virtual portfolio, requests CoinGecko quotes only by explicitly pinned provider IDs, validates quote identity and timestamps, and writes an immutable snapshot only for a complete valuation. Non-stale provider cache entries may be used only when each quote's own timestamp remains within the configured age limit. Missing mappings, stale provider fallback, partial valuations and symbol mismatches never produce an equity snapshot. The collector is a callable service with test coverage; it is not yet scheduled or exposed as a mutating HTTP route. No sample or synthetic quote is used in production, and no live execution is enabled.


## Immutable paper equity history

Migration `0021_paper_equity_snapshots` adds append-only, idempotent equity snapshots. Only complete USD valuations are accepted; the persisted equity must reconcile exactly to cash plus marked market value, and live execution must remain explicitly disabled. Snapshot keys are unique and payload-hashed: exact replay is safe, changed content under an existing key is rejected. The read path returns the persisted equity curve and peak-to-trough maximum drawdown. It does not interpolate missing snapshots or fabricate prices. The authenticated read endpoint `GET /v1/admin/paper/portfolios/{strategy_id}/equity` exposes the latest bounded snapshots in chronological order. The collector currently runs only when explicitly invoked by application code; scheduling, operational monitoring, and Risk Runtime consumption remain separate integration gates.


## Paper equity curve in the operator portal

The paper portfolio detail view now requests the authenticated, bounded equity-history endpoint and renders a read-only SVG curve from persisted snapshot points. It displays the snapshot count, latest observed time, latest equity and stored maximum drawdown. The browser validates the response source and numeric equity values, uses DOM text nodes for labels, and sends the admin token only in the Authorization header; the token remains memory-only. An empty history is explicitly described as no saved complete snapshots, not as zero equity. The visualization does not trigger collection, alter the ledger, invoke the Risk Runtime, or enable live execution. The collector remains callable but unscheduled.


## Liquidity and market-behavior intelligence

The platform must analyze market microstructure alongside fundamental and technical inputs. The research and implementation contract is maintained in `docs/LIQUIDITY_MARKET_BEHAVIOR_INTELLIGENCE.md`.

Before a strategy may open a simulated position, its decision evidence must account for available data on order-book depth and imbalance, executed order flow, open interest, funding, futures basis, mark/index divergence, liquidation events, cross-venue dislocations and liquidity withdrawal. Missing or stale critical inputs must be explicitly classified; strategies must not silently interpret unavailable data as neutral.

The intelligence layer may issue probabilistic alerts for liquidity sweeps, failed breakouts, absorption, liquidation cascades and suspicious order placement/cancellation patterns. These are hypotheses with confidence and evidence, not claims about a participant's identity or intent. A single order-book wall, price wick, cancellation or liquidation cluster is not proof of manipulation.

When a configured market-dislocation or data-quality gate is breached, the central Risk Gateway must block new simulated entries or request a strategy pause. The platform does not automatically liquidate or place orders. Every decision must retain timestamped source references, feature values, confidence, reason codes and model/version identifiers for replay and audit.


## Opt-in paper equity valuation scheduler

The API lifespan may start `bot.paper_valuation_scheduler.run_paper_valuation_scheduler` when `PAPER_VALUATION_ENABLED=true`. The default is `false`; leaving it unset or false creates no background task. When enabled, configuration must include:

- `PAPER_VALUATION_STRATEGY_ID`: the exact existing virtual portfolio identifier;
- `PAPER_ASSET_IDS`: a non-empty JSON object mapping each portfolio ticker to its exact, lowercase CoinGecko provider ID (for example, `{"BTC":"bitcoin","RUNE":"thorchain"}`);
- `PAPER_VALUATION_INTERVAL_SECONDS`: integer from 60 through 86400 (default 300);
- `PAPER_QUOTE_MAX_AGE_SECONDS`: integer from 15 through 600 (default 180).

The scheduler performs one collection immediately at startup and then runs sequentially at the configured interval. Collection is fail-closed: missing mappings, stale or mismatched quotes, incomplete valuation, and storage errors do not create an equity snapshot. It never submits orders or changes the virtual ledger.

**Deployment constraint:** this scheduler is process-local, not protected by a distributed lease. Run exactly one API process/replica with this setting enabled. Multiple workers or replicas would start duplicate collection loops and may create redundant snapshots (snapshot idempotency limits duplicate writes but is not a distributed scheduler lock). Do not enable it in a multi-worker or multi-replica deployment until a database-backed lease/leader-election mechanism is implemented and tested. Keep it disabled in production until the operator has verified the portfolio ID and every provider mapping.

The scheduler is an operational collection aid only. It does not feed or authorize the Risk Gateway, does not imply a validated trading strategy, and does not change the paper-only/live-disabled boundary.
