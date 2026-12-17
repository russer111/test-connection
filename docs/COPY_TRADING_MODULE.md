# Copy-trading module — product and safety specification

## Product decision

Copy-trading is a required first-class portal module, not an optional future widget. It belongs alongside market intelligence, portfolio analytics, LP research and capital protection.

## Product scope

The module should provide:

1. **Strategy/trader discovery** — searchable catalogue with venue, market, instruments, strategy description, track record length, risk profile, capacity/liquidity limits and supported execution mode.
2. **Evidence-based performance** — independently reconstructed equity curve; realized and unrealized PnL; net returns after fees/funding/slippage; max drawdown; volatility; Sharpe/Sortino where statistically meaningful; win/loss distribution; exposure and leverage; turnover; time-in-market; worst day/week; tail losses; consistency across market regimes.
3. **Transparent history** — full trade/event history where legally and technically available, timestamps, deposits/withdrawals, open positions, benchmark comparison and data coverage. Clearly distinguish verified exchange data from self-reported or incomplete history. Never rank by ROI alone.
4. **Risk matching** — user-defined allocation cap, per-trader and aggregate exposure limits, leverage ceilings, allowed assets/venues, max drawdown stop, daily/weekly loss limits, concentration limits, liquidity/slippage constraints and cooldowns.
5. **Simulation first** — paper-copy mode with realistic latency, fees, funding, partial fills, minimum order sizes, precision, rejected orders and slippage. Compare simulated follower results against leader results; explain divergence.
6. **Copy controls** — pause/resume, stop copying, close-only / reduce-only policy where venue supports it, emergency global kill switch, and clear handling of open positions when copying stops.
7. **Monitoring and audit** — alerts for leader behavior changes, leverage/exposure spikes, abnormal turnover, drawdown breaches, API/data outages, venue incidents and divergence between leader and follower. Immutable audit trail for user approvals and actions.
8. **Portal and Telegram** — strategy profile, risk dashboard, active copies, follower-vs-leader performance, alerts and a clear copy status.

## Capital protection integration (mandatory)

Copy-trading must use the same central protection engine as the rest of the platform. A leader signal is only a proposal; it cannot bypass the platform's risk gate. Block new copied exposure whenever required market/order-book inputs are stale, unsynchronized, warming up, degraded or under review; when volatility, liquidity, spread, slippage, oracle, stablecoin or protocol incident checks require review; when portfolio valuation/coverage is incomplete; or when the user has paused copying. Existing positions require a separately defined reduce-only/exit policy and must not be silently abandoned.

The global kill switch must stop new copied orders across all strategies. Define fail-closed behavior for lost data, lost exchange connectivity, rate limits, partial fills, duplicate events, out-of-order events and uncertain order state. Never promise protection against all losses.

## Execution and security phases

- **Phase 0 — read-only research:** catalogue, metrics, verified data provenance and risk explanations.
- **Phase 1 — paper-copy:** simulated follower ledger and realistic execution-cost model; no exchange credentials required.
- **Phase 2 — user-authorized live copy:** only after security review, legal review, authenticated user-specific authorization, explicit per-strategy and per-allocation consent, encrypted credential storage, least-privilege API keys, withdrawal permissions disabled, venue allow-listing, order-size limits, idempotency, reconciliation and emergency stop tests. No seed phrases or private wallet keys.
- **Phase 3 — advanced portfolio controls:** allocation optimization and multi-strategy portfolio risk, still subordinate to user limits and global protection gate.

Live copy-trading is **not enabled** by this specification. Existing platform default remains read-only/paper mode; no order signing or submission is authorized by this product decision.

## Strategy quality and anti-abuse

Detect or flag survivorship bias, cherry-picked histories, deleted/hidden trades, unrealized-profit presentation, martingale/grid escalation, averaging down, hidden leverage, correlated strategies, low-liquidity instruments, wash-like activity, sudden style drift, and suspicious performance discontinuities. A high return is not evidence of low risk. Require minimum history and sample-size labels; mark insufficient evidence rather than inventing confidence.

## Commercial and legal requirements

Clearly disclose fees, performance-fee calculation, conflicts of interest, referral/sponsored placement and ranking methodology. Sponsored placement must never alter risk scores or organic rankings. Before offering personalized copy-trading or routing orders in the Netherlands/EU, obtain specialist legal analysis of MiCA and other applicable financial-services, marketing, consumer-protection and data-protection requirements. Disclaimers alone do not remove regulatory obligations.

## Acceptance criteria

- Copy-trading has a dedicated portal navigation entry and documented API/data model.
- Leader metrics are net of known execution costs and show data quality/provenance.
- Paper-copy can replay signals and model partial fills, fees, funding and slippage.
- A single risk-gate decision can block new copied exposure for every strategy.
- Pause, stop, per-strategy limits and global kill switch are tested.
- Uncertain execution state never triggers blind duplicate orders.
- User-specific credentials and positions are never exposed in public endpoints or logs.
- Live execution remains disabled until separate explicit approval and security/legal gates.
