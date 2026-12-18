# Demo-only trading engine acceptance and adaptation policy

**Status:** mandatory engineering policy; demo / paper / backtest only.
**Project:** THORCHAIN BTC ACCUMULATOR.
**Branch:** `foundation/modular-bot`.

## 1. Non-negotiable operating boundary

All third-party trading engines and all project-owned strategies operate only in one of these modes:

1. Historical backtest on versioned datasets.
2. Exchange-provided sandbox or testnet, where the venue explicitly supports it.
3. Engine-native paper trading with virtual balances.
4. Project-owned deterministic simulator using public market data and simulated fills.

Live trading is disabled. No real exchange credentials, wallet seed phrases, private keys, withdrawal permissions, or funded accounts may be supplied to an engine. A venue testnet is not assumed to be equivalent to production. If a mode cannot be proven to be simulated, it is not enabled.

The project must fail closed: unknown mode, unknown endpoint, missing simulation flag, unexpected credential request, or ambiguous order destination means the engine is not started.

## 2. Adaptation is allowed — but controlled

The project may modify third-party bot configuration, strategy code, adapters, and (where necessary) upstream engine code to meet our requirements. Before changing upstream code:

- Prefer an adapter or configuration layer over forking the engine.
- Keep modifications in a clearly isolated patch/fork with upstream commit and patch rationale recorded.
- Preserve upstream license notices and comply with the applicable license.
- Add regression tests for every behavior changed.
- Never weaken risk controls, simulation guarantees, event auditability, or fail-closed behavior to make an engine easier to integrate.
- Rebase and review upstream security fixes before adopting a newer release.

Any strategy sourced from an external repository is untrusted until reviewed, pinned, tested, and explicitly admitted to the local strategy catalog.

## 3. Mandatory engine acceptance gates

An engine cannot advance to the next gate until the previous gate passes.

### Gate A — provenance and static review

- Identify canonical upstream repository, exact release/tag and immutable commit.
- Verify license, notices, dependency lock, container image digest and build provenance.
- Review install scripts, plugins, strategy loaders, network destinations and update mechanisms.
- Generate or inspect an SBOM and scan dependencies/image for known vulnerabilities.
- Run as non-root with resource limits, restricted filesystem, no Docker socket and explicit egress policy.
- Confirm no app secrets, GitHub token, host credentials or wallet material are mounted.

### Gate B — simulation proof

- Demonstrate the exact setting and endpoint that enforce backtest/paper/sandbox mode.
- Verify startup logs and runtime status report simulation mode.
- Verify orders only reach a local simulator or documented venue testnet.
- Verify the engine cannot switch to production endpoints through a config typo, environment override, UI action or restart.
- Verify that no real API key is required for the selected paper mode. If an engine requires a key, stop and reassess; do not provide a funded account key.
- Test that an attempted live-mode configuration is rejected before process start.

### Gate C — adapter and lifecycle contract

Normalize and test:
- engine name, version, strategy ID and immutable strategy revision;
- instance ID and explicit simulation mode;
- market, venue and quote/base asset identity;
- signal and order intent;
- order state, partial fill, fill, cancel and reject;
- positions, virtual balances, equity and realized/unrealized PnL;
- event time, receive time, source freshness and unique event ID;
- heartbeat, disconnect, reconnect, restart and fatal error.

Duplicate/replayed events must be idempotent. Unknown symbols, stale market data, invalid precision, unsupported order types and malformed events must be rejected with an auditable reason.

### Gate D — realism and risk

Test with identical datasets, virtual capital, fees and risk settings across candidates:
- maker/taker fees, spread, slippage and partial fills;
- lot size, tick size, minimum notional and precision;
- funding, gas and bridge/transfer costs where applicable;
- latency, stale feed, API throttling and reconnect behavior;
- sudden volatility, liquidity withdrawal, price gaps and venue outage;
- daily loss, max drawdown, per-asset exposure, max order size and max open orders;
- kill switch, restart recovery and fail-closed behavior.

A displayed spread or reported pool liquidity is not proof of executable arbitrage. Missing cost or depth inputs must be marked unknown, not silently treated as zero.

### Gate E — out-of-sample and paper bake-off

- Use chronological train / validation / test splits; prohibit look-ahead and future-candle leakage.
- Include walk-forward and parameter sensitivity checks.
- Use realistic fee/slippage assumptions and document all omissions.
- Include enough trades and market regimes to make metrics meaningful; flag small samples.
- Report net PnL, max drawdown, exposure, turnover, profit factor, Sharpe/Sortino with caveats, rejected intents and tail losses.
- Compare each engine against a simple baseline and against buy-and-hold where appropriate.
- Require a sustained paper observation period and zero unresolved critical safety defects.

Passing a paper test is not a promise of future profitability or proof of production execution quality.

## 4. Central risk gateway

Every engine emits intents; it never submits a real order. The platform gateway validates each intent against current risk state before allowing it to reach a simulated execution adapter.

The gateway must independently enforce:
- global and per-strategy enable/disable state;
- explicit simulation-only mode;
- maximum virtual order notional and asset exposure;
- daily loss and drawdown stops;
- market-data freshness and volatility/dislocation stops;
- duplicate-intent suppression and maximum concurrent orders;
- manual and automated kill switch.

If the gateway, risk snapshot, event journal or market-data freshness check is unavailable, new simulated orders are blocked. Engine-local risk settings are supplementary and never authoritative.

## 5. Engine-specific pilot sequence

### Freqtrade

1. Pin and review an exact stable release and image digest.
2. Start with one spot market and one simple, transparent strategy.
3. Verify dry-run configuration and private API binding; never expose its control API publicly.
4. Test backtest, dry-run lifecycle, fills, balances, restart and kill switch.
5. Adapt strategy only after baseline results are reproducible.

### Hummingbot

1. Pin and review an exact stable release and image digest.
2. Select a strategy only after confirming that its specific connector and strategy support paper trading.
3. Start with one market and conservative virtual limits.
4. Test market making separately from cross-venue and AMM arbitrage.
5. Do not assume AMM arbitrage is paper-supported merely because other Hummingbot strategies have paper connectors; verify the exact version/strategy.
6. Include gas, fees, depth, latency and failed/partial execution assumptions in any arbitrage evaluation.

Jesse and NautilusTrader remain later research candidates. Do not add all engines at once: each additional engine increases attack surface, operational cost and test burden.

## 6. Required portal visibility

Every engine and paper instance must show:
- engine/version and pinned release;
- strategy and config revision;
- mode: BACKTEST, PAPER, or TESTNET;
- virtual starting balance and current equity;
- last heartbeat and market-data age;
- open simulated orders and positions;
- realized/unrealized PnL with fee assumptions;
- risk-limit state and stop reason;
- test/acceptance gate status;
- audit events and last error.

The UI must display a persistent simulation-only label. It must not use wording or visual treatment that implies a real order was placed.

## 7. Release decision

An engine may be marked **PAPER_ACCEPTED** only after all applicable gates pass and the test evidence is stored. This status authorizes continued paper use only. It does not authorize live trading.

Live execution is outside the scope of this policy and requires a separate design, security review, legal/venue review, explicit user approval and a new release decision. Until then, production endpoints and live order paths remain disabled.

## 8. Current state

At policy creation:
- no third-party trading engine has been installed or started by this repository;
- no Freqtrade or Hummingbot container is enabled in the main Compose stack;
- no exchange credentials or wallet secrets are required or authorized;
- the next implementation step is a platform-owned adapter contract and mock engine tests, followed by isolated paper pilots.

## 9. Sustained paper evidence and future micro-live pilot

The paper observation period must be long enough to cover changing market conditions, not merely a short successful streak.

Default minimum before a strategy can be considered for a separate live-pilot review:
- at least 90 consecutive calendar days in paper mode after the final material strategy/configuration change;
- at least 100 completed simulated trades where the strategy's intended frequency makes that sample realistic; if not, extend the observation period and document why the sample is sufficient;
- results across more than one market regime, with no unresolved critical/high-severity safety or accounting defects;
- complete event journal and reproducible reports for net-of-fee performance, drawdown, exposure, rejected orders, outages and risk stops;
- no unexplained divergence between strategy signals, adapter events, simulated fills, balances and reported PnL.

A material change to strategy logic, execution assumptions, risk limits or engine version resets the relevant paper observation clock unless a documented impact assessment and regression evidence justify otherwise. Paper results are evidence for review, not a guarantee of live performance.

### Separate authorization required for any real-money pilot

A future micro-live pilot is a new project phase and is not authorized by PAPER_ACCEPTED. Before it can begin, all of the following are mandatory:
1. A separate written design and security review for the live execution path, credential custody, permissions, network boundaries, monitoring and incident response.
2. Venue-specific terms, API permissions, jurisdictional/legal obligations and any product-specific restrictions reviewed.
3. Explicit user approval of the exact venue, asset, strategy revision, maximum capital at risk, per-order limit, daily loss limit, drawdown stop and pilot duration.
4. Dedicated, least-privilege trading credentials; withdrawals and transfers disabled wherever the venue permits. Secrets must be stored outside engine containers and never exposed to strategy code or logs.
5. Independent live-order authorization gateway, pre-trade checks, idempotency, reconciliation against venue statements, immutable audit trail and tested emergency stop.
6. A very small, pre-agreed amount that the user can afford to lose in full; no automatic top-ups, leverage, borrowing or increase in allocation.
7. Initial operation under close human supervision, with automatic halt on stale data, reconciliation mismatch, unexpected order, risk-limit breach, service degradation or abnormal market conditions.
8. A time-bounded pilot with explicit success, failure and rollback criteria. Any increase in capital or expansion to another asset/venue/strategy requires a new approval.

Until every item is completed and separately approved, the platform remains read-only / backtest / paper / testnet only. No live credentials, funded accounts or production order endpoints are to be enabled as part of routine development or CI.


## Guarded paper broker boundary

The platform-owned `PaperBroker.simulate` now requires three inputs: a trade proposal, a matching market observation and a `RiskRuntimeResult` produced by the audited risk runtime. It rejects missing/unpersisted audit events, invalid event IDs, any portfolio state other than NORMAL, a portfolio decision that does not explicitly permit simulated entries, mismatched venue/symbol identities, stale or invalid market observations, and failed pre-trade risk checks.

A successful simulated fill carries the risk event ID and risk state so that paper accounting can link the fill to its authorizing audit record. This broker is simulation-only and has no venue client, wallet, signing key or live-order path. The guarded broker tests cover successful paper simulation and rejection of missing audit, DEFENSIVE state, stale market data and market identity mismatch.

This is a guarded broker boundary, not a complete running strategy engine: no autonomous strategy currently submits proposals to it. The next controller integration must create and persist a fresh risk decision for each order intent, call this broker, and reconcile every accepted simulated fill against balances and PnL. Any live trading path remains out of scope and disabled.


### Audit-to-order binding

Every `TradeProposal` now carries a `risk_event_key` identifying its unique order intent. The persisted runtime result carries the normalized strategy ID and event key that were actually journaled. `PaperBroker` requires both values to match the proposal before simulating a fill. A risk event from another strategy or another order intent is rejected, even when its portfolio state is NORMAL. This prevents accidental reuse of a previously persisted approval across unrelated proposals.
