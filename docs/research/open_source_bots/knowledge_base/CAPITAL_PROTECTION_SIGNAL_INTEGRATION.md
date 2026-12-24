# Capital-protection signal integration: research and gap analysis

**Status:** source-verified integration design; no production wiring.  
**Priority:** P1 before broad strategy/pair coverage.  
**Canonical files reviewed:** src/bot/risk_snapshot.py blob a00a839383d36160bf3a06a447ff0f267b115bf6; src/bot/paper_controller.py blob 30296f0fc84523a387e5c9ed79cd1627ecd71b9d; src/bot/risk_runtime.py blob 4291375492486ca8845b574c73e6fa2d30923dcd; src/bot/risk_policy.py blob 7ce6eab52b1af4aa52b0cbb9b15d310b9697f6fb.

## Positive controls already present

risk_snapshot.py contains read-only calculations for:
- six closed 1-minute BTC candles: five-minute move and realized volatility;
- THORChain pool liquidity change between observations;
- THORChain BTC pool vs Binance reference price divergence;
- configured USD stablecoin depeg;
- high-priority news keyword triage with a freshness heartbeat;
- a versioned aggregate snapshot that records missing/unhealthy inputs.

The aggregate deliberately returns new_risk_allowed=false and execution_authorized=false even when all observations are healthy. It describes itself as observability/manual-review only. This is a good fail-safe boundary.

## Integration gap

The reviewed PaperRiskContext contains only a RiskProfile, equity observations, daily loss, asset exposure, market-data quality, gateway health and accounting flag. PaperExecutionController passes these to risk_runtime, but does not pass a build_risk_snapshot result. RiskRuntime persists the market-data quality report and supplied risk inputs, but not the BTC volatility, pool liquidity change, oracle divergence, stablecoin depeg or protocol incident snapshot.

Therefore the risk_snapshot module is currently a separate observability calculation, not an active hard gate or risk-state input. This is not a defect if explicitly treated as a dashboard-only feature; it is incomplete relative to the project's capital-protection objective if users assume those metrics stop new risk.

## Signal classification

Do not turn every anomaly into an automatic trading stop. Use three classes with explicit provenance and calibrated policy:

### Hard safety gates
- source data stale, sequence gap or insufficient independent price quorum;
- THORChain pair/chain halted, new swaps paused, quote expired or unbounded price tolerance;
- material valuation missing or stablecoin/quote conversion stale;
- ledger unreconciled, risk journal unavailable, unresolved order/intent state;
- pool liquidity below a documented minimum for the intended trade size or quote minimum/dust not met.

### Risk-state inputs (calibrated thresholds)
- five-minute BTC move and realized volatility;
- pool liquidity change and oracle divergence;
- stablecoin depeg magnitude and duration;
- order-book depth deterioration and spread/impact;
- portfolio concentration and cross-currency exposure.

Each signal needs source independence, timestamp/age, lookback, units, threshold version, confidence and explicit missing-data behavior. A single suspicious data point should not be treated as proof of manipulation.

### Human-review indicators
- keyword-triaged incident/news reports;
- large visible order-book walls appearing/disappearing;
- unusual flow imbalance or liquidation-like activity without independent confirmation;
- sudden disagreement between venues or between pool price and external reference.

News and visible-book heuristics are not verified facts. They should trigger review or a conservative risk-state change only after corroboration and calibration.

## Specific implementation caveats found

- BTC risk metrics use float conversions for candle closes and returns.
- Pool liquidity and oracle divergence calculations convert values to float.
- Stablecoin depeg calculations convert prices to float and explicitly do not check reserve attestations.
- Oracle and depeg thresholds are marked uncalibrated.
- Protocol incident logic uses keyword-triaged items and explicitly says human verification is required; absence of reports is not proof of no incident.
- The aggregate snapshot does not authorize risk even when healthy, which should remain true until a separate reviewed integration is approved.

## Recommended integration contract

Create a RiskEvidenceBundle that binds:
- snapshot schema/policy version and generated_at;
- each signal's status, source lineage, observed_at, age, raw payload hash and calculation version;
- threshold values and whether calibrated;
- selected/excluded sources and disagreement metrics;
- missing/unhealthy inputs;
- exact MarketObservation and intent fingerprint.

RiskRuntime should persist the bundle and derive a decision from explicit policies. Hard gates block immediately. Calibrated risk-state inputs may move NORMAL -> DEFENSIVE/PROTECT. Human-review indicators should not be promoted to hard gates without validation. Missing critical data blocks; missing optional news may degrade to manual review depending on strategy policy.

## Acceptance tests

1. Any critical source stale/missing or sequence-invalid blocks new risk.
2. THORChain halt/pause, expired quote and liquidity-tolerance failure block DEX signals.
3. Stablecoin depeg threshold requires a fresh quote and explicit reserve-attestation status; unknown reserve status is not treated as safe.
4. Pool liquidity change is compared with trade notional and expected exit liquidity, not a generic percentage alone.
5. Oracle divergence uses independent upstream roots and calibrated threshold.
6. News keyword hits create human-review state, not an automatic claim that an incident is confirmed.
7. Order-book wall disappearance is never labeled spoofing without corroboration.
8. All signal thresholds, sources, age windows and calculation versions are persisted with risk decision.
9. Same evidence bundle and policy version produce deterministic decisions.
10. A healthy observability snapshot alone never authorizes a trade.

No canonical code, DB schema, Railway, secrets, wallets or live execution changed.
