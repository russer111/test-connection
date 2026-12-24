# Position sizing, execution costs and defensive controls

**Research date:** 2026-12-25  
**Status:** reference patterns plus an original isolated prototype; no execution integration.

## Main principle

Position size is not a fixed percentage of account balance. It is the maximum quantity whose modeled loss under a defined adverse move and execution-cost envelope remains inside the remaining risk budget, while also satisfying notional, liquidity, concentration, venue and operational limits.

The smallest of all applicable caps wins.

## Source-backed findings

### PyPortfolioOpt objective functions

Source:
- https://github.com/PyPortfolio/PyPortfolioOpt/blob/main/pypfopt/objective_functions.py
- Blob SHA: `b7d14ce1dcd4793bbf4f550e34f6a4af4d8457ad`

The inspected module contains portfolio variance, return, Sharpe, quadratic utility, L2 regularization and a simple transaction-cost objective based on L1 weight turnover. This is a useful portfolio-level friction term, but not a fill simulator.

### Freqtrade stoploss behavior

Official source/documentation:
- https://github.com/freqtrade/freqtrade/blob/develop/docs/stoploss.md
- https://www.freqtrade.io/en/stable/stoploss/

The documentation distinguishes exchange-hosted and bot-managed stoploss. Exchange-hosted protection can remain active when the bot is disconnected, but availability and semantics are venue/order-type dependent. It is not a guarantee of exact exit price or fill. Stop-limit may fail to fill in a fast market; market stop can incur severe slippage. Stoploss settings also need correct fee and leverage interpretation.

### EA31337 / EarnForex Position Sizer

- EA31337: https://github.com/EA31337/EA31337
- Position Sizer: https://github.com/EarnForex/PositionSizer
- EA31337 documentation describes automatic lot sizing based on account margin, risk controls, multi-timeframe strategies and dynamic stop behavior.
- EarnForex Position Sizer describes sizing based on account risk, instrument, commission, margin, potential portfolio risk and profit.
- Confidence: **DOC-VERIFIED** in this pass; do not treat descriptions as verified implementation behavior.
- EA31337 is GPL-3.0 per its README; PositionSizer license must be checked at exact revision before code reuse.

## Risk sizing formula

For a long spot position, a simple conservative first approximation is:

`risk_per_base_unit = entry_price * (stop_distance_fraction + round_trip_fee_fraction + slippage_fraction)`

`quantity_by_risk = remaining_risk_budget_quote / risk_per_base_unit`

Then apply independent caps:

- maximum notional;
- maximum available quote balance;
- remaining portfolio/strategy risk;
- maximum participation in executable liquidity;
- instrument minimum/maximum quantity and step size;
- venue minimum notional;
- exposure and concentration limits.

This approximation intentionally does not model nonlinear market impact, gaps, pool impermanent loss, funding, borrow, gas, THORChain outbound delay, MEV or partial fills. Add explicit terms when relevant; do not hide them inside a generic "slippage" constant.

For short/derivative positions, liquidation, maintenance margin, funding, borrow and nonlinear P&L require a separate model. Do not reuse the spot formula.

## Independent protection layers

1. **Market/data gate:** reject stale quotes, broken sequence/checksum, missing depth, excessive spread, inconsistent timestamps or low confidence in liquidity.
2. **Trade economics:** calculate expected net edge after fees, slippage, gas, pool fees, price impact, latency and expected fill probability.
3. **Position sizing:** cap risk by stop/gap scenario, available balance, notional, liquidity and correlated exposure.
4. **Pre-trade risk gateway:** atomically reserve capital/risk; enforce idempotency, instrument/venue/strategy caps and max open positions.
5. **Circuit breakers:** stop new entries on daily/rolling drawdown, loss streak, volatility shock, stale data, venue outage or reconciliation mismatch.
6. **Position protection:** separate exit policy from entry lock. A global "no new entries" switch must not accidentally prevent safe position management.
7. **Order/position reconciliation:** reconcile exchange state, local state, partial fills, cancels, unknown orders and restart recovery.
8. **Independent audit:** recompute realized/unrealized P&L and fees from immutable fills; compare to venue account statements.

## Failure cases that tests must cover

- Stop triggered but no fill; stop-limit remains resting.
- Market exit fills partially at worse-than-modeled prices.
- Quote disappears between sizing and order submission.
- Order is accepted remotely but acknowledgement is lost.
- Process restarts with a pending order or partial fill.
- Duplicate event or repeated client order ID.
- Venue reports unknown order temporarily.
- Portfolio risk reservation races with another strategy.
- Price gap crosses the stop; loss exceeds nominal budget.
- Fee tier or fee currency differs from assumptions.
- Liquidity depth is spoofed, stale or withdrawn before execution.
- Cross-venue assets become highly correlated during stress.

## Original prototype

See `prototypes/risk_budget.py` and tests. This is newly authored standard-library code, not copied from an upstream project. It demonstrates decimal arithmetic, conservative per-unit risk, caps and quantity-step rounding. It is not a production sizing engine and is not connected to any exchange or wallet.

## Adoption decision

Prototype only. Any future order flow must recompute the sizing result inside a central atomic risk gateway immediately before order creation, using fresh market data and current portfolio reservations.


## Deeper execution-cost findings (25 Dec 2026)

The cvxportfolio simulator source makes a useful separation between estimated transaction costs and hard liquidity participation:
- Proportional fee/spread term scales with absolute traded value.
- Market-impact term scales with volatility and approximately `|trade value|^(3/2) / sqrt(forecast volume)`.
- A separate maximum fraction of realized period volume can cap the simulated trade.
- Missing volume data causes the impact model to reject the calculation rather than quietly omit a required input.

For our platform, adapt the *conceptual separation*, not GPL code. On CEX market-data feeds, use depth at executable prices and conservative replenishment assumptions rather than blindly treating candle volume as available liquidity. For DEX/AMM routes, model pool reserves, fee tiers, price impact, outbound delay and route-state expiry separately; historical traded volume is not equivalent to current pool depth.

A further skfolio finding: portfolio turnover limits may not apply to positions outside the investment universe, which are instead assumed to be fully liquidated and costed. Our own rebalancer must explicitly test delistings, pair deactivation and venue migration so that forced liquidation costs do not escape the normal turnover guard.
