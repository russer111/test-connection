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

These pure modules are not yet wired to persisted paper-trading events, a database-backed risk profile, the central order-intent gateway or a portal Risk Dashboard. Those integrations require a versioned schema, authenticated internal service contract, durable audit events and end-to-end tests.

No wallet seed, private key, funded exchange credential or production order endpoint is required or permitted for this work.
