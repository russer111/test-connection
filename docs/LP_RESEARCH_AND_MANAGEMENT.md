# DEX Liquidity Pool Discovery & LP Position Manager

## Product goal

Add an LP module to the portal with two distinct capabilities:
1. Discover and rank DEX pools that may compensate for their risks.
2. Monitor user-designated LP capital and, only after explicit authorization, help manage positions (collect fees, rebalance ranges, reduce/withdraw liquidity).

This is not a guaranteed-yield product. A displayed APY is an estimate, not a forecast or promise.

## Important product distinction

A pool with the highest displayed APR is not necessarily the best pool. The ranking must estimate net, risk-adjusted return for the user's holding horizon and position size.

For every candidate show:
- chain, DEX, protocol version, pool address and token contract addresses
- token pair, token age/verification signals, decimals and transfer-tax/blacklist flags where discoverable
- TVL and its change, 24h/7d/30d volume, fee tier, fees generated and volume/TVL
- estimated LP share of fees, incentive emissions separately, and whether incentives are vested/liquid
- price history, realized volatility, correlation, liquidity depth and expected price impact
- pool type: constant-product, stable-swap, concentrated liquidity, custom curve / hook
- for concentrated pools: current tick, active liquidity, fee tier, candidate price ranges and estimated in-range time
- gas costs for entry, fee collection, rebalance and exit
- protocol/contract audit and incident links, admin/upgrade controls, oracle dependencies, hook address and risk flags
- data timestamp, source, confidence and missing-data warnings

## Yield model

Do not rank by headline APR alone.

For each pool estimate over a selectable horizon:
- trading fees attributable to the position, based on recent fee generation and estimated share of active liquidity
- incentive rewards, reported separately from organic fees
- gas and transaction costs for entering, collecting, rebalancing and exiting
- expected impermanent loss / divergence loss under multiple price paths
- for concentrated liquidity, probability of leaving the chosen range and the cost of re-entry
- token price risk, depeg risk, liquidity/exit slippage and contract risk

Display at least three scenarios: conservative, base and stress. Show assumptions and confidence. Avoid extrapolating a short-lived reward spike as a sustainable APR. Compare LP outcome against simply holding the deposited assets (HODL benchmark), in the same quote currency and horizon.

## Pool discovery pipeline

1. Universe ingestion from supported chain/DEX indexers and protocol subgraphs/APIs.
2. Token and pool identity verification; never trust ticker/symbol alone.
3. Filter obvious hazards: honeypot/blocked transfers, extreme taxes, low liquidity, suspicious ownership/admin controls, stale oracle, unverified or malicious hooks, abnormal volume/TVL and very young pools.
4. Calculate organic fee yield separately from token incentives.
5. Simulate position economics and exitability at user-selected size.
6. Apply risk score and user filters; show why a pool passed or failed.
7. Refresh data and invalidate stale recommendations.

Possible initial data sources:
- Uniswap subgraphs/official APIs and on-chain contracts for v2/v3/v4
- GeckoTerminal for multi-chain pool discovery and OHLCV/liquidity context
- DefiLlama for protocol/pool and yield context where API access and endpoint terms permit
- chain RPC / indexers for authoritative balances, ticks, fee growth, events and transaction simulation

Treat aggregators as discovery/analytics sources, not as the final authority for balances, quotes, token behavior or transaction execution. Verify important values against chain data.

## Position manager

Each tracked position has:
- owner wallet and chain
- protocol, pool address, position/NFT identifier (where applicable)
- token amounts, deposited cost basis and current mark-to-market value
- range/ticks for concentrated liquidity
- fees accrued and collected, reward balances and claimed rewards
- gas spent, transaction hashes and realized/unrealized P&L
- benchmark HODL value and divergence loss estimate
- status: active, out-of-range, at-risk, paused, exit-pending, closed

Monitor:
- price vs range boundaries and distance to each boundary
- fee generation rate and fee yield after gas
- liquidity/TVL and volume changes
- token depeg, volatility spikes, liquidity withdrawal and contract/security alerts
- position concentration and total exposure by token, chain, protocol and correlated assets

## Automated management policy

Use a state machine, not a free-running agent.

States:
- OBSERVE: read-only monitoring and alerts.
- SIMULATE: calculate a proposed action and compare it with doing nothing.
- APPROVAL_REQUIRED: present exact transaction, assets, maximum spend, slippage, gas cap and expected post-action exposure for user signature.
- EXECUTE: only a separately enabled transaction adapter can submit the exact approved action.
- VERIFY: confirm receipt, final balances, position state and emitted events from chain.
- PAUSE: stop automation on stale data, RPC disagreement, unexpected token behavior, failed simulation, gas spike, reorg or risk limit breach.

Initial release supports OBSERVE and SIMULATE only. Later add approval-required transactions. Fully autonomous rebalancing is a later opt-in capability and must be bounded by user-defined policy.

Never grant unlimited token approvals by default. Prefer exact/limited allowances, supported Permit2 or protocol-native scoped approvals where appropriate, and revoke unused approvals. Do not store seed phrases or raw private keys in the bot, database, Telegram or GitHub. Transaction signing should remain in the user's wallet or a separately audited signer with strict spend limits. No withdrawal authority is needed for read-only analytics.

## Rebalance logic

Do not rebalance merely because price touched a range boundary. Compare:
- projected fees if left unchanged
- probability and expected duration out of range
- expected loss from adverse selection / inventory shift
- cost to collect fees, remove liquidity, swap inventory and mint a new range
- gas, slippage, MEV and failed-transaction risk
- tax/accounting implications where applicable

Only propose a rebalance when conservative expected benefit exceeds all costs by a configurable margin. Add cooldowns, minimum position size and maximum rebalance frequency to prevent churn.

For v3/v4 concentrated liquidity, an out-of-range position stops earning swap fees until price returns to its range. Narrower ranges may improve capital efficiency but need more active management. v4 hooks add custom logic and therefore require hook-specific risk inspection; a warning-free hook is not a security guarantee.

## User interface

New portal section: **DEX Liquidity**

- Discovery table with filters: chain, DEX, pair, pool type, minimum TVL, volume, fee APR, age and risk tier.
- Pool detail page: fee history, volume/TVL, price chart, liquidity distribution, token/security information and scenario calculator.
- Compare view: candidate LP vs HODL vs stablecoin benchmark.
- My Positions: wallet-connected positions, total capital, fees earned, gas spent, net P&L, range state and alerts.
- Automation panel: per-position budget, allowed actions, max gas, slippage ceiling, rebalance cooldown, drawdown stop, emergency pause and transaction approval history.

Never label an estimated APR as guaranteed or show rewards without distinguishing organic fees from emissions.

## Risk controls and kill switches

- Per-position and portfolio-wide capital caps
- Max exposure per token, chain and protocol
- Min TVL and minimum exit liquidity at the user's intended position size
- Max slippage and max gas per action
- Stablecoin depeg and volatility circuit breakers
- No new deposits when data is stale or sources disagree
- Pause on token transfer restrictions, proxy/admin changes, suspicious hook behavior, exploit alerts or major liquidity outflows
- Require a fresh simulation and explicit confirmation after any material change to pool contract, hook, token implementation or automation policy
- Emergency stop disables new transactions; withdrawal remains a user-directed wallet action unless separately authorized

## Recommended implementation sequence

### LP-0 — Read-only discovery
Multi-chain pool list, metrics, token metadata, risk flags, freshness indicators and filters. No wallet connection required.

### LP-1 — Economics simulator
Fee-yield estimate, HODL comparison, divergence-loss scenarios, concentrated-range simulation, gas and exit-cost model. Historical backtest with out-of-sample periods.

### LP-2 — Wallet and position tracking
Read-only wallet connection; index existing LP positions and display fees, range state and P&L. No signing.

### LP-3 — Assisted management
Generate rebalance/collect/withdraw transaction plans; simulate them and ask user to sign in wallet. No autonomous signing.

### LP-4 — Bounded automation
Only after independent security review: per-position policy, limited approvals, audited signer/automation adapter, spend caps, monitoring, emergency pause and transaction verification. Start with small allocations.

## Acceptance criteria

- Every pool card displays timestamped source data and separates fees from incentives.
- Rankings are reproducible and explainable; missing metrics lower confidence rather than silently becoming zero.
- Candidate returns include HODL comparison and conservative/stress scenarios.
- Position P&L reconciles deposits, withdrawals, collected fees, rewards, gas and current balances.
- No transaction is submitted in LP-0 through LP-2.
- In LP-3 the user sees the exact chain, contract, calldata summary, token amounts, max slippage and gas cap before signing.
- Automation can be paused globally and per position; all actions are auditable.
