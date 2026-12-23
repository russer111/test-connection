# Capital Growth and Multi-Currency Trading Objective

**Status:** binding project-wide economic and accounting principle. This document clarifies the scope of the BTC accumulator and supersedes any wording that treats BTC accumulation as the objective of every strategy.

## 1. Overall objective

The overall objective of the platform is to grow the user's initial capital and increase risk-adjusted net profit through sufficiently researched, measured and validated opportunities across suitable crypto assets, trading pairs, venues and protocols.

The system must actively research and compare opportunities rather than assume that all capital should remain in BTC, that every profitable trade must be routed through BTC, or that BTC is the universal performance unit.

Capital preservation, transparent evidence, realistic cost modelling and deterministic risk limits remain mandatory. Profit is an objective, never a promise. No-trade is valid when the expected edge or data quality is inadequate.

## 2. Two distinct levels of objective

### THORChain BTC Accumulator

The THORChain-specific module has a dedicated BTC accumulation objective. It evaluates THORChain routes and BTC-related swaps in BTC/satoshis, including executable quote economics, pool depth, swap fees, slippage, quote expiry and route risk.

BTC-denominated valuation and BTC accumulation benchmarks belong to this module and to BTC-specific observer/accounting paths.

### Shared trading and analytics platform

The wider platform is multi-asset, multi-venue and multi-quote-currency. It must search for sufficiently attractive opportunities in spot markets, DEXs and other approved trading domains, including but not limited to:

- USDC- and USDT-quoted pairs;
- other approved stablecoin or asset-quoted pairs where their risks and liquidity are understood;
- cross-venue and cross-pair relative-value opportunities;
- volatility, trend, breakout, mean-reversion, scalping and arbitrage hypotheses where the evidence supports testing.

Examples such as SOL/USDC, SOL/USDT, TRX/USDT, TON/USDT and BNB/USDT are illustrative, not a closed allowlist. Asset and venue eligibility must be determined by current liquidity, depth, data quality, contract/token risk, costs and validation evidence.

## 3. Rotation and conversion between assets

The system may recommend temporarily rotating capital between BTC, USDC, USDT or another approved asset when a measured scenario indicates that doing so may improve expected net results or reduce risk.

Examples include moving from BTC into a stablecoin during an adverse BTC regime, trading a well-supported stablecoin-quoted opportunity, retaining stablecoin proceeds, or later rotating back into BTC when conditions justify it. The reverse direction is equally possible.

A conversion is not automatically beneficial. Before recommending it, compare the complete path, including:

- entry and exit spread, fees, gas and route/platform charges;
- slippage, market impact, liquidity and executable depth at the intended size;
- stablecoin depeg, issuer, custody, bridge and chain risks where relevant;
- settlement/finality, latency, failed/reverted transaction costs and counterparty risk;
- opportunity cost, exposure concentration and the cost of a later reverse conversion.

Do not force a conversion to BTC after a profitable trade. Do not force retention in stablecoins either. Rotation is an optional, evidence-based capital-allocation decision subject to the central risk engine and the applicable authorization boundary.

## 4. Strategy-native accounting and portfolio reporting

Each strategy and paper portfolio must have an explicit accounting currency / quote asset and preserve native amounts:

- A SOL/USDT strategy records trade P&L, fees, equity and drawdown in USDT.
- A SOL/USDC strategy records them in USDC.
- A THORChain BTC accumulator records its objective and BTC-specific result in BTC/satoshis.
- Other strategies use their actual quote or settlement asset, with explicit treatment of multi-leg conversions.

USDC and USDT are distinct exposures. Chain-specific, bridged and wrapped variants must not be silently treated as interchangeable.

A separate portfolio reporting layer may calculate consolidated views in USD, BTC or other selected reference units using timestamped, provenance-backed conversion rates. These are reporting and risk-aggregation views; they must not rewrite native strategy P&L or imply that a conversion trade occurred.

The accounting model must distinguish realized and unrealized P&L, fees, funding where applicable, gas, inventory, open exposure, drawdown and conversion costs. Comparisons across strategies must use consistent valuation timestamps and disclose FX/crypto conversion assumptions.

## 5. Shared intelligence, strategy-specific decisions

Market data, charting, technical indicators, fundamentals, news, on-chain analytics, order books, liquidity analysis, Whale Intelligence evidence and other research services may be shared across strategy modules.

However, every proposal must remain specific to its instrument, venue, pair, quote asset, timeframe, execution method and risk sleeve. Correlated indicators must not be counted as independent evidence. Relative strength versus BTC is a useful optional feature, not a universal objective or mandatory conversion instruction.

The same central deterministic risk engine may enforce portfolio-wide limits, but strategy-level risk, accounting and performance evaluation must respect each module's native assets and quote currency.

## 6. Research and acceptance requirements

Before a method is considered suitable for Paper Trading, require:

- point-in-time source data with provenance, freshness and quality controls;
- reproducible calculations and explicit strategy/instrument/venue configuration;
- chronological out-of-sample and walk-forward validation;
- realistic entry and exit costs, slippage, price impact, latency, partial fills and failed execution assumptions;
- drawdown, tail risk, expectancy, profit factor, sample size and regime robustness—not win rate alone;
- comparison with relevant strategy-native baselines and portfolio-level risk effects;
- explicit invalidation conditions and a documented reason to trade or not trade.

No single indicator, chart pattern, wallet, news item or model-generated score may authorize a trade or bypass risk controls.

## 7. Safety and implementation boundary

This objective does not authorize live execution, leverage, shorting, transaction signing, wallet connection, automated transfers, new paid data subscriptions or activation of deferred modules. Existing paper-only, read-only, server-side security and explicit approval gates remain in force.

Implementation order remains governed by the project roadmap and the active BTC Paper Observer atomicity / market-data reliability work. This document records the project-wide objective; it does not interrupt or reorder the current core engineering milestone.
