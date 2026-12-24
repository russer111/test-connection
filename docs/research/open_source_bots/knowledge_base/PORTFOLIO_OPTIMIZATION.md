# Portfolio optimization and portfolio-level risk

**Research date:** 2026-12-25  
**Scope:** portfolio construction and constraints, not signal generation or execution.  
**Status:** research-only.

## Why this layer matters

The platform is multi-asset and multi-currency. A trade can be attractive in isolation while worsening total portfolio risk through correlated exposure, concentration, liquidity consumption or turnover. A portfolio layer should therefore evaluate the *combined* portfolio and the marginal effect of a proposed position.

Do not optimize for the highest historical return or Sharpe ratio in isolation. Portfolio construction is a constrained risk-budgeting problem whose estimates are uncertain and regime-dependent.

## Source review

### PyPortfolioOpt

- Repository: https://github.com/PyPortfolio/PyPortfolioOpt
- Inspected file: `pypfopt/efficient_frontier/efficient_frontier.py`
- Inspected blob SHA: `04e9d627deee532cbbdc366785809034f2b3f663`
- Source: https://github.com/PyPortfolio/PyPortfolioOpt/blob/main/pypfopt/efficient_frontier/efficient_frontier.py
- Additional inspected file: `pypfopt/objective_functions.py`
- Blob SHA: `b7d14ce1dcd4793bbf4f550e34f6a4af4d8457ad`
- Source: https://github.com/PyPortfolio/PyPortfolioOpt/blob/main/pypfopt/objective_functions.py
- License: project metadata advertises MIT; verify exact LICENSE and dependency licenses before any reuse.
- Confidence: **SOURCE-VERIFIED** for the two files above; not a full repository audit.

Observed:
- The optimizer exposes per-asset weight bounds and validates covariance matrix dimensions.
- The efficient-frontier object supports minimum volatility, maximum Sharpe, quadratic utility, target risk/return and additional convex objectives.
- Objective functions include portfolio variance, return, Sharpe, L2 regularization, quadratic utility, transaction cost and tracking error.
- The inspected transaction-cost objective is a simple proportional L1 penalty on weight changes. It is a useful baseline but does not model order-book depth, nonlinear impact, partial fills, venue fees, latency or discrete exchange lot sizes.
- The implementation uses NumPy/CVXPY floating-point optimization. That is suitable for statistical optimization, not as the authoritative money ledger.

Project use:
- Prototype bounded allocation constraints and compare them with simple risk-parity / equal-risk baselines.
- Add a turnover penalty so a small expected improvement does not trigger excessive rebalancing.
- Treat expected returns and covariance as uncertain inputs; use shrinkage, robust/scenario analysis and out-of-sample evaluation.
- Reject solver output if infeasible, non-finite, stale, outside hard limits or materially changed by rounding/venue minimums.

### cvxportfolio

- Repository: https://github.com/cvxgrp/cvxportfolio
- Inspected file: `cvxportfolio/constraints/constraints.py`
- Blob SHA: `9b12ffe722de5973c28269dd6b66ed98303b373a`
- Source: https://github.com/cvxgrp/cvxportfolio/blob/master/cvxportfolio/constraints/constraints.py
- Inspected file: `cvxportfolio/risks.py`
- Blob SHA: `0ba7c9d8ed48e072c44105ea308d20c4d0715279`
- Source: https://github.com/cvxgrp/cvxportfolio/blob/master/cvxportfolio/risks.py
- License: **GPL-3.0** in the inspected current source headers. Treat as license-restricted; do not copy code into a differently licensed product without legal review.
- Confidence: **SOURCE-VERIFIED** for the two files above.

Observed:
- Constraints include long-only, leverage, dollar neutrality, factor neutrality, participation-rate limits, max/min weights, max holdings and turnover.
- Turnover is modeled as half the L1 norm of the trade-weight vector, excluding cash.
- Full covariance risk can be forecast from historical returns; the implementation factorizes covariance and projects it onto the positive-semidefinite cone when needed.
- The code has time-varying estimator abstractions and caches factorized covariance for repeated optimization.

Project use:
- Adopt the *conceptual taxonomy* of constraints, not the GPL implementation.
- Useful hard constraints for our platform: maximum asset weight, maximum venue exposure, maximum correlated-cluster exposure, maximum turnover, maximum participation in observed liquidity, minimum cash reserve, and per-strategy risk budget.
- A factor/correlation model should be allowed to reduce position sizes even when each individual signal passes.
- Risk estimates should have a freshness timestamp and data-quality state; stale covariance must not silently authorize new exposure.

### skfolio

- Repository: https://github.com/skfolio/skfolio
- Official overview: https://skfolio.org/
- GitHub: https://github.com/skfolio/skfolio
- Current project description says portfolio optimization and risk models, scikit-learn-compatible pipelines, model selection, cross-validation and stress testing.
- License advertised as BSD-3-Clause.
- Confidence: **DOC-VERIFIED** only in this pass; source implementation not yet inspected. Candidate for a deeper source pass.

Potential use:
- Compare cross-validation and stress-test workflows for risk model selection.
- Evaluate whether the API can support walk-forward estimation without leakage.
- Inspect exact model assumptions and data alignment before any prototype.

## Proposed portfolio-risk model for our platform

Keep two layers separate:

### A. Hard safety constraints (non-negotiable)

- Total portfolio gross/net exposure caps.
- Per-asset and per-venue exposure caps.
- Correlated-cluster and common-factor concentration caps.
- Strategy-level capital and loss budgets.
- Maximum turnover per rebalancing interval.
- Minimum available cash / reserve.
- Maximum participation rate relative to trusted executable depth.
- Maximum tolerated spread, slippage estimate and quote age.
- Maximum open-risk and worst-case loss under a gap scenario.

Hard constraints are checked after optimization as well as before it. An optimizer is advisory; the risk gateway is authoritative.

### B. Soft allocation objective (research)

Possible objectives to compare:
- minimum variance;
- volatility targeting;
- equal risk contribution / risk parity;
- CVaR / expected shortfall;
- drawdown-sensitive objectives;
- turnover- and transaction-cost-aware utility;
- robust optimization under uncertain expected returns.

No single objective is universally best. Compare each against equal-weight and current portfolio baselines on identical out-of-sample windows.

## Validation checklist

- Use synchronized returns with explicit missing-data policy.
- Never forward-fill a missing price across a market outage without marking it as synthetic/stale.
- Include delisted/failed assets where relevant to avoid survivorship bias.
- Estimate covariance using past-only data; test positive-semidefinite handling.
- Stress correlation spikes and common-factor crashes.
- Include fees, spread, impact, funding/borrow costs where applicable.
- Enforce turnover and liquidity constraints.
- Evaluate drawdown, CVaR/expected shortfall, CDaR, tail loss, turnover, concentration and recovery time.
- Compare out-of-sample to equal-weight and no-rebalance baselines.
- Test sensitivity to small changes in expected returns and covariance; unstable allocations are a warning.
- Convert proposed weights into venue-valid decimal quantities and re-check all hard limits after rounding.
- Keep a complete decision record: input dataset IDs, timestamp, model version, constraints, solver status, proposed weights, rejected weights and reason.

## Adoption decision

**Prototype candidate:** constrained portfolio allocation and turnover-aware rebalancing.  
**Not approved:** automatic rebalancing, live order generation, use of model output as a standalone trade signal, or any relaxation of the central risk gateway.


## Deeper source pass: skfolio and cvxportfolio execution-cost models (25 Dec 2026)

### skfolio MeanRisk source

- Pinned source commit: `f12502222bce8f38522a54537272beee593bdd20`
- File: `src/skfolio/optimization/convex/_mean_risk.py`
- Blob SHA: `56b2f3792b046537e548d99a6a18aef0f3f00e0f`
- Source: https://github.com/skfolio/skfolio/blob/f12502222bce8f38522a54537272beee593bdd20/src/skfolio/optimization/convex/_mean_risk.py
- SPDX header: BSD-3-Clause.
- Confidence: **SOURCE-VERIFIED** for this file.

The MeanRisk estimator explicitly supports multiple objective families: minimize risk, maximize expected return under risk limits, maximize utility and maximize a return/risk ratio. Its documented risk measures include CVaR, EVaR, worst realization, CDaR, maximum/average drawdown, EDaR and Ulcer Index, in addition to variance and downside measures. The parameter surface also exposes per-asset min/max weights, portfolio budget, long/short limits, cardinality/group-cardinality, transaction costs and maximum turnover.

The source describes transaction costs as a linear weight-change penalty, and `max_turnover` as a per-investable-asset absolute weight-change cap relative to previous weights. For assets leaving the investment universe, it assumes full liquidation for costs/turnover and does not apply the normal turnover cap. This edge case matters: universe membership changes can create liquidation cost outside the usual rebalance limit.

**Project value:** a broad risk-measure menu can help compare objectives, but we should begin with a small interpretable set (variance/volatility, CVaR, drawdown-sensitive measure) and keep hard limits independent. A CVaR limit is a historical/model-based tail-risk constraint, not a guarantee against a larger future gap.

### skfolio backtesting evaluation semantics

- File: `docs/user_guide/backtesting_and_evaluation.rst`
- Blob SHA: `004f72450629e7d93de521035ef92dca4d8a76a4`
- Source: https://github.com/skfolio/skfolio/blob/f12502222bce8f38522a54537272beee593bdd20/docs/user_guide/backtesting_and_evaluation.rst
- Confidence: **DOC-VERIFIED** (official versioned source docs).

The docs distinguish target-weight evaluation from drifted holdings between rebalances, and arithmetic accumulation from compounded wealth. They explicitly describe different goals: measuring allocation skill, estimating strategy implementation performance, relative comparison, and reconstructing historical holdings/trades/wealth/drawdown. For realized portfolio drawdown, drifted holdings and compounded wealth are the relevant reconstruction conventions; allocation-skill analysis may deliberately use target weights. These are not interchangeable reports.

**Project value:** every backtest report must declare whether it measures target allocation skill or an implemented strategy, whether holdings drift between rebalance events, and whether returns compound. Otherwise two reports can produce different drawdowns from identical target weights without either being a code bug.

### cvxportfolio cost model and simulator source

Pinned source commit: `351c782b9b8b395c1a5f886b77e0d55f1bc9396e`.

- `cvxportfolio/costs.py`, blob `4477807cbf6d17cb9ed2a4925eeffaf7bfd9e246`: https://github.com/cvxgrp/cvxportfolio/blob/351c782b9b8b395c1a5f886b77e0d55f1bc9396e/cvxportfolio/costs.py
- `cvxportfolio/simulator.py`, blob `2db444754a937780764ed2974d972c57e0b6eed7`: https://github.com/cvxgrp/cvxportfolio/blob/351c782b9b8b395c1a5f886b77e0d55f1bc9396e/cvxportfolio/simulator.py
- Confidence: **SOURCE-VERIFIED** for the files above; GPL-3.0 source header applies.

The generic transaction-cost model describes three terms per asset: proportional traded value (fees/half-spread), a volatility- and volume-scaled nonlinear market-impact term proportional to `sigma * |x|^(3/2) / sqrt(V)`, and a bias term. Optimization uses forecast volume; simulation uses realized volume. The implementation refuses to use the impact term if required volume data are missing, rather than silently pretending the model is complete.

The simulator separately exposes:
- `max_fraction_liquidity`: cap trade size to a configured fraction of realized volume when volume data are available;
- `reject_trades_below`: ignore tiny trades below a cash-value threshold;
- optional trade rounding when prices are available;
- configurable simulator costs applied to each backtest step.

These are important distinctions: transaction-cost estimation is not the same thing as a hard participation cap, and both are different from actual order-book fill simulation. A volume participation limit based on historical bar volume is also not a substitute for live L2 executable depth or pool reserves.

**Project value:** our paper/backtest engine should separately model (1) explicit fees/spread, (2) nonlinear impact as a function of size, volatility and available volume/depth, and (3) a hard participation ceiling. If required volume/depth is missing or stale, do not disable the risk term silently; mark the run invalid or fall back to a documented conservative bound.

### Zipline Reloaded maintenance status correction

The current Zipline Reloaded README says the project remains available for bug, security and compatibility fixes, while new feature development has moved to ML4T Backtest. This changes its priority: Zipline Reloaded remains a useful legacy/event-driven reference, but new feature work should evaluate the successor rather than assume Zipline itself is actively expanding. Source: https://github.com/stefan-jansen/zipline-reloaded (README blob `b0b6e2ad8215e4dbc4c9571d60a14f6b9e439bb7`).


## Fresh documentation check: optimizer fallback safety (25 Dec 2026)

The current official skfolio optimization guide documents fallback estimators and a special `previous_weights` fallback. Important nuance: when the current investable universe is known, assets no longer in the universe receive zero weight, but remaining weights are kept unchanged and are not rescaled or rechecked against the primary optimizer's constraints. This can deliberately leave part of the portfolio in cash and may produce a fallback allocation that does not satisfy the primary optimizer's current constraints.

Project requirement: fallback output is a separate decision path, not an automatic safe default. Before accepting it, validate asset universe, total gross/net exposure, concentration, cash residual, liquidity and all hard risk limits independently. If validation fails, do not silently substitute weights; retain the prior safe allocation or block new risk pending review.

Source: https://skfolio.org/user_guide/optimization.html (official docs, accessed 2026-12-25). DOC-VERIFIED; docs can evolve, revalidate on version pin.
