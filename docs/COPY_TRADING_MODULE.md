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


## Data acquisition and trader discovery strategy

### Source hierarchy

Use a multi-source model; do not make a single leaderboard vendor the system of record.

1. **Exchange-native public leaderboards and copy-trading feeds** — first-party sources for eligible lead traders, published performance windows, follower metrics and any public trade/position history. Initial adapters to evaluate: OKX, Bybit, Bitget, Binance and other venues only after verifying public access, regional availability, terms and data completeness. Exchange leaderboards are discovery inputs, not trusted final rankings.
2. **Public on-chain account activity** — Hyperliquid and other address-transparent venues. Discover candidate addresses from public rankings/events, then independently reconstruct fills, positions, funding, transfers and account equity where data supports it. Record API history caps and missing-event risks; distinguish documented API from undocumented web-app feeds.
3. **Independent data aggregators** — evaluate providers such as Kopyon as optional ingestion accelerators for multi-venue leaderboards, position history and event streams. Before production use, verify vendor identity, contract and redistribution rights, per-source coverage, freshness, historical depth, rate limits, uptime, data provenance, correction policy, exportability and total cost. Maintain our own canonical schema and direct-source reconciliation; provider must be replaceable.
4. **User-submitted trader/account identifiers** — allow a user to add a public wallet or trader profile for monitoring, but mark it unverified until activity and identity mapping are validated. Never request a trader's private API key or wallet secret.

### Canonical trader and event model

Normalize all sources into a common record with: venue/source, account or lead-trader identifier, instrument, market type, event/fill id, timestamp, side, quantity, price, fee, funding, realized PnL, position state, leverage/margin where available, equity/account-value observations, transfers, source timestamp, ingestion timestamp, raw-payload hash, provenance and completeness flags. Preserve raw immutable source payloads for audit and reprocessing, subject to licensing and retention constraints.

Deduplicate by source-native event identifiers; where unavailable, use carefully scoped composite keys and flag ambiguous duplicates. Handle pagination, rate limits, clock skew, corrections, deleted profiles, missing fills and API outages. Do not silently interpret absent data as zero.

### Trust tiers and ranking eligibility

- **A — independently reconstructable:** public on-chain or sufficiently complete source events; PnL/equity can be recomputed with stated limitations.
- **B — exchange-reported:** first-party exchange performance data with documented windows and methodology, but incomplete raw fills or account flows.
- **C — vendor-normalized:** aggregator-provided data not yet independently reconciled.
- **D — self-reported/unverified:** profile or manually supplied figures only.

Show source tier, last update, history length and coverage beside every trader. Do not mix tiers without disclosure. C/D profiles are not eligible for the main verified ranking.

### Our own ranking, not a copied leaderboard

Build separate rankings by strategy type and market (spot, perps, discretionary, systematic, low-frequency, etc.). Apply minimum observation windows and trade/sample counts. Use net-of-known-cost performance, maximum drawdown, downside/tail risk, volatility, leverage, exposure concentration, consistency across regimes, capacity/liquidity and data completeness. Penalize short histories, missing data and unstable behavior. Show multiple views (conservative, balanced, high-risk) rather than one opaque "best trader" score. Avoid survivorship bias by retaining delisted/failed profiles in historical datasets.

Follower count, social popularity, headline ROI and exchange promotional rank are context only, never proof of skill. Detect transfers that distort PnL, unrealized-only gains, martingale/grid escalation, hidden leverage, strategy drift and suspicious performance jumps.

### Rollout order

1. Build direct read-only adapters for one exchange-native source and one on-chain source; proposed pilot: OKX/Bybit/Bitget copy-trading public data plus Hyperliquid public account data, subject to endpoint and licensing verification.
2. Add a vendor adapter behind the same interface only if it materially improves breadth or history and passes due diligence.
3. Persist daily account/equity snapshots and event history ourselves from day one, so future rankings are based on our own longitudinal record rather than a vendor's current leaderboard.
4. Launch trader catalogue as discovery/research only; then paper-copy replay; only later consider separately authorized live copying.

### Required data-quality tests

Test source freshness, pagination completeness, event deduplication, timestamp ordering, transfer-adjusted PnL, fees/funding accounting, partial fills, open-position valuation, missing-history warnings, vendor/direct-source divergence and profile delisting. Expose data-quality status in API and UI.


## Implementation progress — first public source adapter

The first read-only Hyperliquid account-history adapter has been added:
- `src/bot/providers/hyperliquid.py` calls the documented public `POST /info` endpoint for `userFills` and `portfolio` observations.
- It validates public account addresses, normalizes fill timestamps, side, quantity, price, closed PnL and available fee fields, and retains source/event identifiers.
- The adapter does not authenticate, sign, submit, or cancel orders. It accepts no private key or API secret.
- The upstream fill-history limits are explicitly acknowledged: at most 2,000 fills per response and a limited recent history (the documented time-range endpoint caps available history at 10,000 fills). The adapter does not claim lifetime completeness.
- Portfolio and fill observations are marked not eligible for the verified ranking until transfers, funding, open positions, fees and historical coverage are reconciled. This avoids treating partial fills as a complete account return series.
- Tests cover normalization/order, fee fields, partial completeness, invalid addresses and malformed source payloads.

Commits:
- `16330aa953ed108bf626ceb9690cf5926ca3ba7b` — public Hyperliquid adapter.
- `49f2c4b9cea551fef5fe20444b0c3fe57c1501ef` — initial adapter tests.
- `9bc36b7b4effe7833f0d88eea613a7a3ad340186` — test request assertion correction.

Status at this documentation update: adapter and tests are committed; the GitHub Actions workflow for the test commit is still running. No production feed, trader leaderboard, verified ranking, database persistence, copy-trading UI, or paper-copy execution has been completed yet.


## Implementation progress — OKX public leaderboard source

A second read-only source has been added for trader discovery:
- `src/bot/providers/okx_copytrading.py` calls the documented public endpoint `GET /api/v5/copytrading/public-lead-traders`.
- It normalizes the exchange's published 90-day PnL and PnL ratio, AUM, win ratio, lead-days, follower count, instrument list, profile image and leaderboard data version.
- Supports venue sort options and bounded pagination (maximum 20 rows per page); rejects unsupported filters, unsuccessful API codes, malformed rows and non-finite numeric values.
- Default host is `https://eea.okx.com` for EU-region accounts; base URL is configurable for other eligible regions. OKX documentation says EU-registered accounts on my.okx.com must use the EEA API domain.
- This is exchange-reported leaderboard data (trust tier B), not independent account-level proof. All returned traders remain `ranking_eligible=false` pending independent history reconstruction, costs, transfers, open-position and copy-follower outcome reconciliation.
- Tests cover endpoint/parameters, metric normalization, explicit trust/ranking status, API errors, malformed numeric data and filter validation.

Official API documentation describes `public-lead-traders`, sort types, page limit, data version, 90-day PnL fields and update-version behavior. The same documentation exposes daily PnL, trader stats and lead-position history endpoints for later profile enrichment. These will be integrated only with explicit coverage labels; the leaderboard is a discovery feed, not our final ranking.

Commits:
- `f6d307691b2a93a1f1e87853cc544863a2348d10` — OKX public leaderboard adapter.
- `7b2b040ef39d0b7b272669a25f8c7f0b82195294` — adapter tests.
- `35c2f554d0ac11c7dfee9adc97aff5802bcf3e74` — remove unused test import.

CI for these commits was still running when this note was prepared. No live OKX connection test or production integration has been claimed.



## Implementation progress — first portal/API slice

- Added `GET /v1/copy-trading/leaderboard` as a read-only wrapper around the OKX public leaderboard adapter. It validates market/sort/page/lead-days filters and returns normalized trader cards with provenance, data version, trust tier B and `ranking_eligible=false`.
- Added a dedicated portal navigation entry and a mobile-responsive copy-trading panel with exchange sort options, Spot/Swap selector, 90-day PnL, PnL ratio, win ratio, AUM, lead-days and follower count.
- The panel explicitly states that exchange leaderboard data is discovery-only, not independently verified performance and not a promise of follower returns. No copy order button or execution path is present.
- The panel uses textContent for returned strings and exposes source errors rather than silently displaying stale results.
- API tests use an injected fake provider and verify provenance flags, normalized metrics and invalid-filter rejection.

Commits:
- `c5bb5119b9bd8495aa133b812dd0bc8bc86b34f6` — read-only leaderboard API.
- `a3ded08752076a9b4fd8dc3c5cb43227ececbda8` — API tests.
- `ed82c83cbfac1150a12ebfdc9d01d90fd94b5dd3` — portal section/navigation.
- `fcef2246cf1d19f216cd4c636fd87e75c23d8cf4` — frontend API integration.
- `b01330d9275c3a7ef87863ca74b756a04b40888c` — responsive styling.

The full CI run `50106944601` for commit `35c2f554` completed successfully: **136 passed, 1 warning**, lint, shell/JS syntax, encrypted PostgreSQL backup/isolated restore, Compose validation and full Compose smoke all succeeded. Earlier run `50106930342` failed only at Ruff due to an unused import in the new OKX test; it was removed in `35c2f554`, and the full subsequent run passed. API/UI commits above were still in CI at the time of this documentation update.



## Implementation progress — OKX trader profile enrichment

The first profile drill-down is now implemented in addition to the leaderboard:
- `GET /v1/copy-trading/traders/{unique_code}` calls five documented public OKX endpoints: `public-stats`, `public-pnl`, `public-current-subpositions`, `public-subpositions-history`, and `public-preference-currency`.
- Profile data includes win ratio, profit/loss days, follower PnL and average lead-position notional, daily cumulative PnL observations, current positions, available closed positions and asset preferences.
- The API validates the 16/18-character OKX unique code, instrument type, period and page size. Public source failures are returned as service-unavailable responses.
- Portal leaderboard rows now have a “Подробнее” action. The profile view shows statistics, open positions and up to ten available closed positions.
- All profile observations remain trust tier B and `ranking_eligible=false`. The UI/API explicitly disclose that the closed history is capped at the recent three months and one page, that transfers/external cash flows are not reconciled, and that no complete lifetime equity curve is verified.
- Critical methodology point: OKX `public-pnl` returns accumulated PnL/PnL ratio observations by day, not independent daily returns. We preserve the series as cumulative observations and do not compute drawdown or risk-adjusted scores from it until the return semantics and coverage can be validated.
- No live copying, exchange credentials, order signing or execution has been introduced.

New commits:
- `07a42120148fd969162e238a87ac0d12d0b626e5` — public profile aggregation.
- `cbc04090cbc9965b1f7152c65484115dfd0c4e5b` — provider tests.
- `c5c7c7ffe0f2219426d3552864496cda7ba291f3` — profile API.
- `e0ce0b532ccbde90a685fe23903a517156bf7315` — API tests.
- `ee81e0e33bf8a4ea7cf3f29fab32188941368f9c` — portal profile container.
- `3ed827bc2bf2a010e7e0fa6bea1e7777b8569337` — profile interaction.
- `4a713e215b1c8f72b43cbacf1f61c60690cd074f` — profile styling.
- `a706422c45b303cbd95ac0184e687ad82a228264` — test cleanup.

Official API reference: https://www.okx.com/docs-v5/en/ (Copy Trading → Lead trader daily pnl, Lead trader stats, current lead positions, lead position history and currency preferences). The docs state the closed lead-position history endpoint only provides the most recent three months and rate limits these public endpoints to 5 requests per 2 seconds per IP. Current implementation makes five profile requests concurrently; before scaling to multi-user production, a shared per-IP rate limiter and bounded concurrency must be added.



### OKX public API rate limiting
The adapter now routes both leaderboard and trader-profile requests through a per-client shared asynchronous limiter, spacing requests by at least 400 ms (maximum five requests per two-second window) to respect the documented public endpoint IP limit. Five profile enrichments are still concurrent at the orchestration layer, but the limiter serializes their outbound HTTP starts. Multi-process deployments will require a distributed per-IP limiter because an in-process lock cannot coordinate separate workers/containers.



## Implementation progress — append-only profile history storage

- Added SQLAlchemy model `CopyTraderSnapshot` and migration `0008_copy_trader_snapshots`.
- Profile observations are stored as append-only JSON snapshots keyed by venue, public trader code, instrument type, source and observation timestamp. A duplicate observation is idempotently ignored.
- Storage enforces trust tier B and `ranking_eligible=false` even if an upstream payload attempts to claim a higher trust level. The database readiness check now requires the new table.
- The profile API persists each successfully fetched public profile before returning it. This starts building our own longitudinal observation history, rather than relying solely on the exchange's current response.
- Added storage tests for idempotency, payload retention and fail-closed provenance flags; API fixture updated to include snapshot identity/timestamp.
- No continuous scheduler or automatic leaderboard polling has been added yet. History grows when a profile is viewed; next step is a bounded discovery/refresh worker with per-IP rate limiting and explicit retention policy.

Commits:
- `dd8eeb2617c90fdea9c7ca990a4a965c74cb189c` — storage model and methods.
- `ad18a356fe279c0e5bdd64f9e515878fdb20f563` — Alembic migration 0008.
- `ff29ba4cb4644d7bbbf7e5eabb92ddbc41c817f9` — persist profiles from API.
- `182ff9617514eb74f4e25bc131d43a771e56de04` — storage tests.
- `37e9c6124268c9520a2351934466b822653b4fd4` — API test fixture.
- `1d2e97af4192b4ea794162be95b96c7caf6871df` — transcript archive before persistence stage.



## Implementation progress — bounded discovery collector

- Added `src/bot/copy_trading_collector.py` as a one-shot, read-only discovery cycle. It fetches a bounded top slice from the official OKX leaderboard (up to 20 traders per selected market), then requests and stores each trader's public profile.
- Supports SWAP/SPOT markets, configurable maximum traders per market, minimum lead days, and profile observation period.
- A failed market leaderboard or individual profile is counted/logged and does not silently mark the whole collection as successful. The result reports discovered, saved and failed counts.
- CLI: `python -m bot.copy_trading_collector`.
- Environment controls: `COPY_TRADING_MARKETS=SWAP,SPOT`, `COPY_TRADING_DISCOVERY_LIMIT=10`, `COPY_TRADING_MIN_LEAD_DAYS=3`, `COPY_TRADING_PROFILE_PERIOD=4`.
- The worker is deliberately one-shot, not a permanent daemon; scheduling/retention and distributed rate limiting must be deployed separately. No production scheduler has been enabled.
- Added tests for bounded discovery, snapshot persistence and invalid limits.

Commits:
- `e1861ffabd9b8bcc8fad51ba71aef73a22d307a8` — one-shot collector.
- `d11d84a2c68188d64929870e099433272fff46ce` — collector tests.
- `e2e133ee7cd51d66e6254c2cc02e4ac582176902` — CI backup restore check updated to require Alembic head `0008_copy_trader_snapshots`.
- `e4971804524fa39540a0b6aceaf44540b93dab5a` — API source errors separated from persistence errors for clearer failure handling.

CI sequencing notes:
- Earlier runs for the new persistence stage exposed two expected integration-order issues: before migration 0008 was added, PostgreSQL readiness correctly failed because the new table was absent; after migration 0008, the encrypted-restore CI assertion still expected the old migration head `0007_orderbook_samples`. The workflow assertion has now been updated to expect `0008_copy_trader_snapshots`.
- An API test run before the fixture update also returned 503 because the fake profile omitted the newly required observation timestamp/identity fields. The fixture was corrected in `37e9c6124268c9520a2351934466b822653b4fd4`.
- Final full CI for the latest collector, API, migration and workflow changes remains pending; do not treat intermediate failures as resolved until a complete latest run passes.


## Commercial access model — free preview and paid use

The copy-trading portal section follows a freemium access model:

- **Free preview (discovery only):** visitors can see a limited, shared, cached leaderboard sample, a small set of headline fields, source/provenance labels, methodology explanations and selected public profile excerpts. Free access is informational only; it does not provide unlimited search, full history, bulk export, alerts, watchlists or copy simulation.
- **Paid access:** authenticated subscribers can use full trader profiles and available history, richer filters and comparisons, performance/risk visualizations, watchlists, alerts and paper-copy simulation as those capabilities become available.
- **Higher paid tier (VIP/Pro):** may include advanced risk breakdowns, expanded monitoring quotas, portfolio-level paper-copy analysis and priority refresh capacity. Exact entitlements and prices are a later commercial decision; do not hard-code prices into this specification.

### Load and cost controls

- Exchange ingestion is centralized and scheduled; page views must read from our database/cache and must never trigger one upstream request per visitor.
- Free preview uses a deliberately small, shared snapshot with a defined refresh cadence and stale-data timestamp. Anonymous traffic must not increase OKX/other venue API calls.
- Paid entitlements unlock richer already-collected data and higher product quotas, not arbitrary unbounded upstream polling. Any premium refresh request is queued, deduplicated and subject to a global per-venue/IP request budget.
- Enforce rate limits and quotas server-side by account/tier; hiding UI controls is not access control. Cache identical queries, paginate with hard limits, and apply retention policies.
- Degrade gracefully when a source is stale, rate-limited or unavailable; show last-updated time and data-quality status instead of retry storms.
- Separate subscription/billing state from trader ranking and risk scores. Payment, sponsorship or referral status must never influence ranking eligibility, performance metrics or capital-protection decisions.
- No payment provider, subscription enforcement or paywall is claimed implemented by this product decision. Implement only after choosing a provider and defining authentication, billing webhooks, entitlement checks, cancellation/refund handling, tax/VAT and EU consumer-law requirements.

### Access boundaries

Free preview must not expose private user portfolios, watchlists, account-level analytics or personal alerts. Paid access remains read-only until paper-copy is implemented and separately tested. A subscription does not authorize live trading or exchange credentials. Live copy execution remains disabled pending the existing security, explicit-consent and legal gates.


## Scheduled refresh worker — conservative deployment defaults

The one-shot OKX discovery collector can also run as a dedicated scheduled service:

- Docker Compose service: `copy-trading-collector`; it is separate from the public API and runs only the read-only discovery/snapshot job.
- Default refresh interval: 21,600 seconds (6 hours). The allowed interval is 900–86,400 seconds; more aggressive polling is rejected.
- Default discovery budget: five leaders per market (SWAP and SPOT), with the existing OKX per-client request spacing. The interval and discovery budget are configurable through environment variables.
- The worker writes shared snapshots to PostgreSQL. Portal page views continue to read the shared database; they do not start a per-visitor collection job.
- The service starts after database migrations, restarts on process failure and logs each failed cycle. A failure does not trigger a rapid retry loop; the next attempt occurs on the configured schedule.
- This is a single-instance scheduler. Do not scale it horizontally until a distributed lease/lock and shared per-IP rate limiter are implemented. Deploy only one replica per environment.
- No live trading or user exchange credentials are involved.

Configuration:
- `COPY_TRADING_LOOP=1` enables loop mode for the collector process.
- `COPY_TRADING_REFRESH_INTERVAL_SECONDS=21600` sets the refresh cadence.
- `COPY_TRADING_DISCOVERY_LIMIT=5` caps discovered leaders per market.
- `COPY_TRADING_MARKETS=SWAP,SPOT` selects supported markets.


## API-side request coalescing and cache

To keep public browsing from turning into one OKX request per visitor:
- The API now uses a shared in-process TTL cache for identical leaderboard queries (10 minutes) and trader profile queries (30 minutes).
- Concurrent requests for the same cache category are serialized while the cache is refreshed; successful source responses are reused for subsequent visitors during the TTL. Failed upstream responses are not cached as successful data.
- Trader profile snapshots continue to be persisted to PostgreSQL; repeated cache hits are idempotent under the existing observation key.
- This is a single-API-process cache, suitable for the current single-instance Compose deployment. Before running multiple API replicas, replace/extend it with Redis or a database-backed shared cache and a distributed request limiter.
- TTL caching reduces repeated calls but is not a substitute for authentication, per-account quotas or a future subscription entitlement layer.

## Cache freshness and stale-if-error behavior

The API copy-trading cache now distinguishes three states in each response:
- `fresh`: the upstream exchange response was fetched during this request.
- `cached`: a successful response was reused within its configured TTL.
- `stale`: the upstream request failed after the TTL expired, so the last successful response is served with its age in seconds.

Stale data is never presented as current: consumers must display the cache status and age. If no successful response exists, the API continues to return an upstream-unavailable error. Errors are not cached as successful responses. This behavior reduces short upstream outages and avoids making the portal disappear during a transient exchange API failure; it does not make old data suitable for a new trading decision. The central protection gate remains fail-closed and must not treat a stale copy-trading profile as permission to add exposure.


## Reconstructed trader equity metrics — first implementation

A standalone conservative metrics engine is now available in `src/bot/copy_trader_metrics.py`. It accepts positive, timezone-aware account-equity observations and calculates cumulative return, maximum drawdown, annualized volatility and a Sharpe-style ratio. It deliberately does not convert headline ROI, closed PnL or OKX cumulative PnL-ratio observations into an equity curve.

A profile can become a ranking candidate only when all gates pass: tier-A source provenance, at least 180 calendar days and 120 return observations, no observation gap above 36 hours, reconciled transfers, and reconciled fees/funding. Tier-B exchange-reported profiles remain research-only even when the arithmetic is available. Insufficient or malformed data is rejected or explicitly labelled; missing observations are not treated as zero.

This is a pure calculation component with unit tests, not yet wired to live ingestion or the portal. Existing OKX and Hyperliquid profiles remain ranking-ineligible until a trustworthy equity reconstruction pipeline supplies the required inputs. A ranking-candidate result is not a recommendation to copy a trader.


### Sampling-frequency guard for risk statistics

Annualized volatility and the Sharpe-style statistic are emitted only when consecutive equity observations are approximately daily (20–28 hours apart). Irregular, intraday or multi-day observations are not silently treated as daily returns; annualized fields remain null and ranking eligibility is blocked. This guard is deliberately conservative. A future generalized estimator must explicitly model elapsed time and irregular sampling before relaxing this rule.


Input validation also rejects mixed naive/aware timestamps before sorting and rejects finite equity values whose ratio overflows to a non-finite return. These checks prevent malformed history from failing with an incidental sorting error or leaking infinity into downstream risk statistics.


### Snapshot persistence integrity

Profile snapshots are append-only and remain trust tier B / ranking-ineligible. Persistence now requires a valid timezone-aware ISO-8601 observation time, normalizes venue/instrument/source identifiers and UTC timestamps, and rejects identity values that exceed database column limits. The unique snapshot key remains venue + trader ID + instrument type + source + observation timestamp. If the API and scheduled collector race to persist the same observation, the unique constraint is treated as an idempotent duplicate only after the winning row is confirmed; unrelated integrity failures are re-raised.


### Hyperliquid funding and cash-flow event ingestion

The read-only Hyperliquid adapter now exposes bounded time-range methods for `userFunding` and `userNonFundingLedgerUpdates`. Funding events validate finite USDC amounts; non-funding events preserve the original delta payload so deposits, withdrawals and transfers are not flattened into an assumed common schema. Events are normalized with UTC timestamps and a stable SHA-256 event identifier derived from the complete canonical event payload. The source transaction hash is retained separately; this avoids collisions when one transaction contains multiple ledger deltas. A response containing 500 records is explicitly marked `possible_truncation=true`, because the official Info API documents a 500-element/time-range response ceiling; such a page is not evidence of complete history. Requested-range violations, malformed events and boolean timestamps fail closed. Hyperliquid requires the actual master/sub-account address for the account being queried; an agent wallet address can legitimately return an empty result. These methods are ingestion primitives only: they do not yet reconcile cash flows against fills, funding and account-value observations, and no Hyperliquid account is ranking-eligible.

Official source documentation: `https://hyperliquid.gitbook.io/Hyperliquid-docs/for-developers/api/info-endpoint` (user fills and time-range pagination) and `https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals` (funding history and non-funding ledger updates). The docs describe user fills by time as at most 2,000 records per response and the 10,000 most recent fills; time-range endpoints generally require pagination and explicit completeness tracking.


## Implementation progress — Hyperliquid ledger persistence foundation

The Hyperliquid public ledger adapter now retains the complete source event payload in addition to the normalized delta. The next persistence layer adds:

- Alembic migration 0009_hyperliquid_ledger_storage with an append-only hyperliquid_ledger_events table, unique on venue + account + event ID.
- A separate hyperliquid_ledger_ingestions table keyed by account, source and requested time window. It records fetch time, event count, possible truncation and an explicit complete flag.
- Idempotent storage methods that preserve raw payload and normalized delta, keep the source transaction hash separately, normalize UTC timestamps and force ranking_eligible=false.
- Defensive checks for account/venue mismatch, SHA-256 event ID shape, page time bounds, timezone-aware timestamps, source/type lengths and completeness metadata types.
- A page is stored as incomplete by default. A caller may mark a window complete only after pagination has independently established exhaustion; a 500-row possibly truncated page cannot be marked complete.

This stage persists pages but does not yet implement automatic pagination, collector scheduling, cursor-progress guarantees or reconciliation with fills/account-value history. No account is promoted to the verified ranking, and no signing or trading endpoint exists. CI and migration validation must pass before this change is merged.


## Implementation progress — bounded Hyperliquid ledger pagination

The read-only ledger adapter now has paginated history methods for funding and non-funding ledger updates:

- The initial request starts at the caller's requested timestamp. When a response reaches the 500-item boundary, the next request reuses the last returned event timestamp as the next inclusive startTime, as specified by Hyperliquid.
- Overlapping boundary events are deduplicated by the canonical SHA-256 event ID. The original requested time window is retained in the aggregate history object so the complete range can be stored as one ingestion record.
- Pagination has a configurable hard page limit (default and maximum 20). A short page marks the requested range complete; a full page at the limit remains incomplete.
- Repeated full pages with no new event IDs stop with cursor_no_progress. If multiple new events share the same timestamp, the same inclusive cursor can be retried, but only within the page limit.
- A temporary HTTP error returns the successfully collected partial events with complete=false and stop_reason=upstream_error. Malformed payloads and invalid event timestamps still raise rather than being silently accepted.
- The aggregate history object matches the storage page contract and can be persisted through save_hyperliquid_ledger_page; complete can be true only when the paginated request actually exhausted the range.

The 20-page hard cap is a per-invocation budget, not a distributed IP limiter. Hyperliquid documents a 1,200-weight-per-minute REST budget per IP and additional weight for several history endpoints; a future shared collector must serialize/budget requests across workers and users before parallel production ingestion.

This does not remove Hyperliquid's lifetime history limits. User fills by time remain capped at 2,000 records per response and the 10,000 most recent fills; a separate bounded fills-history adapter and reconciliation are still required. No leaderboard ranking is enabled by this work.


## Implementation progress — Hyperliquid fills-by-time history

A bounded read-only adapter for the documented userFillsByTime endpoint has been added:

- Requests preserve individual fills (aggregateByTime=false), use inclusive startTime/endTime, retain the raw fill payload and normalize side, direction, size, price, closed PnL, fee, fee token and transaction hash.
- Stable trade IDs (tid) are used where supplied; if absent, the complete canonical payload is SHA-256 hashed. Overlapping pages are deduplicated by this event ID.
- Numeric values must be finite; quantity and price must be positive; boolean/non-integer timestamps, unknown sides, missing symbols and malformed identifiers are rejected.
- Pagination reuses the last fill timestamp as the next inclusive cursor, retries same-timestamp blocks within a hard limit of twenty pages and stops on a repeated page with no new IDs.
- The API exposes at most 2,000 fills per response and only the 10,000 most recent fills. The history is capped at 10,000 unique fills; because the general time-range API can also paginate at 500 distinct blocks, one run is bounded to 20 pages. Reaching 10,000 unique fills produces an explicitly incomplete history with history_cap_reached=true; no lifetime completeness is claimed. A short page means the requested range was exhausted within the available API window, not that lifetime history exists.
- Transient HTTP failures return previously collected fills as partial history. Malformed source payloads still fail closed.

The twenty-page cap is also a conservative per-invocation request budget: the documented per-IP limit is 1,200 REST weight per minute, and userFillsByTime adds weight per 20 returned fills. Twenty pages of 500 fills consume about 900 weight; if pages return 2,000 fills, the 10,000-fill cap is reached after five pages (about 600 weight). The client also enforces a 1,000-weight estimated budget per invocation and reserves the worst-case 120 weight before each page request; if heavy boundary overlap would exceed that budget, it returns partial history with request_weight_budget rather than continuing. This does not replace a shared limiter across all services and users.

The fills adapter is not yet wired to a persistent fills table or the collector, and it does not by itself reconcile open positions, funding, external transfers or equity. Ranking eligibility remains disabled.


## Implementation progress — persistent Hyperliquid fills

Migration 0010 adds two tables:

- hyperliquid_fill_events stores individual fills, unique by venue + account + event ID. It preserves raw payload, stable trade ID, UTC timestamp, symbol, side, direction, transaction hash, fee fields and exact Decimal text values. Decimal values are stored as strings to avoid silently rounding high-precision quantities/prices in SQLite.
- hyperliquid_fill_ingestions stores the requested time window, page completeness, possible truncation, source-history-cap flags, stop reason, API history limit and estimated request-weight budget.

The storage method is idempotent, validates account/venue, event IDs, timestamp bounds, finite Decimals, side/symbol and completeness metadata, and forces ranking_eligible=false. Partial histories (cursor stall, request-weight budget, page limit, HTTP error or API cap) remain explicitly incomplete. Both SQLite unit tests and PostgreSQL migration/integration tests cover the new persistence path.

The provider's fills history is now persistable but is not yet wired to a continuously running collector or a user-facing API endpoint. No account is marked verified, and no trade execution or wallet signing is introduced.


## Implementation progress — Hyperliquid account-value history

The public portfolio endpoint returns separate day/week/month/allTime and perp-specific windows, each with accountValueHistory, pnlHistory and volume (vlm). The adapter now parses these points as exact finite Decimal values, validates timestamps and duplicate points, preserves the original window payloads, and keeps account-value and PnL series separate.

Migration 0011 adds:

- hyperliquid_portfolio_observations: normalized account_value and pnl points, keyed by venue/account/window/metric/timestamp. Values are stored as exact Decimal text; repeated fetches update the canonical point while retaining each raw response in ingestion history.
- hyperliquid_portfolio_ingestions: append-only fetch observations with window payloads, point/window counts and the explicit partial-until-reconciled completeness status.

SQLite and PostgreSQL tests cover parsing, exact-value persistence, duplicate refresh, negative-equity rejection and raw window retention. ranking_eligible remains false. These series are evidence about account value and PnL, not yet a verified return calculation: deposits, withdrawals, internal transfers, funding, fees and fills still need reconciliation. The day/week/month/allTime windows are retained separately and are never combined as if they were independent accounts.


## Implementation progress — Hyperliquid cash-flow classification and reconciliation coverage

A read-only reconciliation module now classifies the official non-funding ledger event types without promoting them to verified cash flows:

- deposit / withdraw: external cash-flow candidates only; withdrawal fee remains a separate field and is not silently netted.
- internalTransfer / subAccountTransfer / spotTransfer / accountClassTransfer: internal-transfer candidates. They are not treated as external flows without a verified account-family scope.
- liquidation: liquidation/risk event, not an external cash flow.
- vaultCreate / vaultDeposit / vaultDistribution / vaultWithdraw: unresolved vault flows.
- vaultLeaderCommission / rewardsClaim: income candidates, not deposits.
- spotGenesis: unresolved initial-balance event.
- Unknown event types and malformed/mismatched fields remain unresolved.

The reconciliation report summarizes allTime account-value change, candidate deposits/withdrawals, internal/vault/unresolved event counts, funding net, fill closed PnL and fees, and source completeness/cap flags. Candidate net external flow is withheld when internal transfers, vault flows, unknown events or invalid candidate amounts make the scope ambiguous.

The report deliberately does not calculate profit, ROI, Sharpe, or a verified return. Account-value change is not profit; open-position mark changes, all cash-flow scope, vault accounting and full source reconciliation are not yet proven. verified_return_available and ranking_eligible remain false for every report.


## Implementation progress — master/subaccount family scope

The official info endpoint exposes userRole and subAccounts. The provider now reads both:

- Only role=user proceeds to subAccounts discovery. The master address and each returned subAccountUser/master pair are validated; duplicate members, malformed rows and mismatched master addresses fail closed.
- Roles subAccount, agent, vault and missing are retained as unverified scope; the code does not guess the master address from a subaccount.
- A verified family contains the master and all subaccounts returned by the source at the observation time. It does not imply vault ownership or prove that a subaccount cannot be added later; snapshots are time-bounded evidence.

Migration 0012 adds append-only hyperliquid_account_family_snapshots with role, master, members, observed_at, scope flag and both raw source payloads. Storage validates that verified members exactly match the raw subaccount list. PostgreSQL and SQLite tests cover discovery, mismatch/duplicate rejection and snapshot persistence.

The reconciliation classifier now calls internalTransfer, subAccountTransfer and spotTransfer internal only when both source/destination addresses and the event account are members of a verified family. Otherwise the transfer remains unresolved and candidate net external flow is withheld. accountClassTransfer is treated as internal between spot/perp classes for the allTime account view. This does not resolve vault accounting or turn deposit/withdraw candidates into verified external flows.


## Implementation progress — Hyperliquid vault exposure snapshots

The public Info API exposes userVaultEquities (current equity held by a user in each vault) and vaultDetails (vault leader/metadata, vault-level portfolio windows, follower state and follower rows). The adapter now:

- parses user vault equity as finite, non-negative Decimal and rejects duplicate vault addresses;
- fetches vaultDetails with the user's address so followerState can be retained;
- validates vault address, leader, follower addresses, follower equity/PnL and lockup timestamps;
- bounds detail requests (default 20, hard maximum 50) and marks details_complete=false when the user's vault list exceeds that limit.

Migration 0013 adds append-only user-vault equity snapshots, vault-details snapshots and discovery-ingestion metadata. Raw responses are preserved. SQLite and PostgreSQL tests cover exact Decimal values, follower parsing, invalid data, bounded discovery and snapshot persistence.

Important distinction: userVaultEquities is a point-in-time user holding, not a historical user-return series. vaultDetails.portfolio is the vault's aggregate performance, not the user's follower equity curve. These datasets are stored separately and must not be added together or treated as user profit without a validated accounting model. Vault deposits/withdrawals remain unresolved until they can be matched to the user's vault-equity movements.


## Implementation progress — vault reconciliation coverage

Added build_hyperliquid_vault_reconciliation_coverage as a separate read-only report. It reports current user vault position count and total current vault equity, the number of vaultDetails records with follower-state evidence, ledger vault-event counts by type, and whether an event's vault address appears in the current equity snapshot.

A current-address match is explicitly not treated as proof of the user's position at the historical event time. The report does not net vaultDeposit/vaultWithdraw/vaultDistribution/vaultLeaderCommission amounts against current equity, and vault_events_reconciled, verified_return_available and ranking_eligible remain false. Missing/incomplete ledger or vault discovery sources are surfaced as flags. This prevents vault aggregate portfolio performance from being confused with the user's follower return.


## Implementation progress — copy-trader metric sampling and input validation

The standalone equity-curve metrics now reject boolean/non-numeric/non-finite equity values, non-boolean reconciliation flags, invalid threshold types and non-EquityObservation inputs. Timezone-aware timestamps are sorted and duplicate instants are rejected even when represented with different UTC offsets.

Annualized volatility and Sharpe-style ratio are published only when observations are approximately daily and sufficiently regular. The annualization factor is derived from the observed mean sampling interval (365*24 / mean gap hours), rather than assuming every interval is exactly 24 hours. Irregular or intraday samples do not receive daily annualized metrics and cannot qualify for ranking. Zero-volatility series return no Sharpe ratio rather than infinity.

These are still research metrics over an externally reconstructed equity curve. They do not reconstruct equity from exchange headline ROI, vault aggregate returns, or unreconciled cash flows. A ranking candidate is not automatically a published ranking.

## Hyperliquid scheduled collector

The optional `bot.hyperliquid_collector` service performs bounded, read-only ingestion for explicitly configured public account roots. It is disabled at the data-source level until `HYPERLIQUID_ACCOUNTS` contains one or more owner-supplied 0x addresses; an empty setting performs no upstream requests. Never configure a private key or signing secret.

For each explicit root it records the account-family snapshot first. Only addresses returned by that verified family response are then collected; if family discovery fails, the collector does not guess or expand scope. The collector sequentially fetches fills, funding, non-funding ledger updates, portfolio history, and vault discovery for each selected family member. Existing storage methods persist append-only ingestion metadata and idempotent event/observation data. Every source retains its own pagination/completeness status; incomplete windows are not promoted to complete.

Safety bounds: at most 10 configured roots, 25 members per family per cycle (default 20), 1–20 pages per paginated source (default 8), 1–3,650 lookback days, and 1–50 vault detail lookups (default 20). Info requests are serialized with a default 250 ms minimum interval. The service refreshes every six hours by default (allowed 15 minutes–24 hours). Errors are isolated per source/account and surfaced in structured cycle counters/logs; the next scheduled cycle is not triggered early by retries.

The collector does not compute ROI, verified returns, rankings, or copy allocations. It does not submit orders or move funds. Current account-family scope is a snapshot, not proof of historical ownership. API history caps and source-specific truncation remain visible; vault portfolio aggregates are not substituted for follower equity. Ranking eligibility stays disabled until independent reconciliation is complete.

## Immutable reconciliation audit runs (migration 0014)

Each coverage report can now be frozen as an append-only, content-addressed audit run in `hyperliquid_reconciliation_runs`. The payload includes the exact ingestion row IDs used for account-family, fills, funding, non-funding ledger, portfolio and vault discovery sources, plus the normalized coverage report, generation timestamp, schema version and explicit unresolved flags. A SHA-256 hash of canonical JSON makes identical payload persistence idempotent while different source snapshots or report contents create a distinct run.

The writer validates account consistency, the complete six-key source-reference map, positive integer references (or null when a source is absent), timezone-aware generation time and schema version. It rejects any attempt to set `verified_return_available` or `ranking_eligible` true at either the envelope or report level. The audit is explicitly classified `coverage_only_unverified`; storing a report does not imply the six sources are all complete or that candidate cashflows are verified.

Migration 0015 adds `hyperliquid_collection_source_snapshots`: an append-only, content-addressed copy of each provider result (account family, fills, funding, non-funding ledger, portfolio and vault discovery). The collector first persists the normalized operational ingestion, then freezes the exact provider result into this immutable table and uses that table's ID in the reconciliation audit. Account-family evidence is stored once per included account so each member's audit reference is scoped to that same account, even though the captured family payload identifies the requested root and full reported membership. Repeated identical payloads for the same account/source reuse their content-addressed snapshot; changed payloads create a new row. The serialized payload preserves raw source objects, decimal values as strings and timezone-aware timestamps; payloads are capped at 10 MB. Existing operational ingestion rows may be upserted, so their IDs are deliberately not used as immutable audit references.

This is an audit trail, not a PnL engine. It does not net candidate deposits/withdrawals, infer historic vault ownership, calculate return, or activate rankings. Missing or failed source snapshots remain null rather than silently substituted with a newer snapshot. The audit builder still refuses to run when all four report inputs (portfolio, fills, funding and non-funding ledger) are absent; such a cycle is counted as an audit failure rather than manufacturing a zero-coverage report.


### Hyperliquid collection-cycle manifests (migration 0016)

Each explicit root-account collection starts a durable `hyperliquid_collection_cycles` record before the upstream family request. A cycle transitions from `running` to exactly one terminal state: `completed`, `partial` or `failed`. If a process stops unexpectedly, the unfinished `running` row remains visible for operational diagnosis rather than disappearing.

The final cycle payload records each selected account, the exact six-key immutable source snapshot references, per-source persistence state, reconciliation audit-run ID, coverage flags, scoped error codes and bounded summary counters. Storage verifies every referenced snapshot belongs to the exact account/source and every audit ID belongs to the same account. A completed account must have all six source snapshots and a persisted audit; partial collection is explicit. Repeated finalization with identical content is idempotent; conflicting finalization is rejected.

The configured root is always retained inside the account-family cap even if the provider returns it later in its member list. Duplicate members already collected through an earlier overlapping root are recorded as `skipped_duplicate` rather than silently omitted. Reaching the family cap marks the root cycle partial and records the truncation.

A cycle's `completed` state means all bounded collection sources were persisted and the coverage audit was stored; it does not mean source history is complete or that returns are verified. Pagination limits, history caps and reconciliation uncertainty remain in the report's coverage flags. Verified return and ranking remain disabled.


### Administrative collection-cycle API

`GET /v1/admin/hyperliquid/collection-cycles` exposes cycle status and provenance for operational diagnostics only. It requires `Authorization: Bearer <ADMIN_API_TOKEN>`. If `ADMIN_API_TOKEN` is absent or shorter than 32 characters, the endpoint returns HTTP 503 and remains disabled; missing or invalid bearer credentials return HTTP 401. Token comparison uses constant-time comparison. Responses set `Cache-Control: no-store, private` and `Pragma: no-cache`.

Optional query parameters: `root_account` (validated EVM address) and `limit` (1–100). The response contains cycle status, timestamps, bounded counters, scoped error codes, per-account source snapshot IDs/statuses, audit IDs and coverage flags. It deliberately omits raw provider source payloads. Verified return and ranking flags are always false.

Provision a strong random token only through the hosting provider's secret manager when administrative access is actually needed. Never commit a real token or place it in frontend JavaScript, query strings, logs or source control. The endpoint is not a public customer API and must remain disabled until secret provisioning and deployment access controls are reviewed.


The same administrative bearer token also protects `GET /v1/admin/hyperliquid/accounts/{account}/reconciliation-runs`. It returns persisted coverage reports, their content hashes and exact six-source references for one validated account. Responses are private/no-store and expose report-level candidate flow and coverage evidence only; they do not expose raw provider payloads. The route hard-codes `verified_return_available=false` and `ranking_eligible=false`. This remains an operator diagnostics interface, not a public performance or trader-ranking feed.


### Hyperliquid accounting semantics and double-counting controls

The reconciliation audit now persists a structured `accounting_semantics` block based on the official documentation:

- Hyperliquid describes portfolio PnL as account value plus deposits minus withdrawals. Account value includes unrealized PnL from cross/isolated positions and vault balances.
- Portfolio graph observations are sampled on deposits/withdrawals and every 15 minutes. Hyperliquid explicitly says these graphs are not recommended for precise accounting because interpolation may not reflect unrealized-PnL changes between samples. Therefore this series is indicative evidence only, not a transaction-level verified-return ledger.
- Funding payments are posted to the account balance. Do not add the funding history total a second time to an account-value-change calculation.
- Hyperliquid's documented frontend `closedPnl` includes the fee for closing trades; for opening trades it is fee-only. Do not blindly add the separately reported fill fee total to `closedPnl` or to account-value PnL.
- Vault balances are already represented in account value; vault deposit/withdrawal/distribution/commission events require ownership and timing reconciliation and must not be added again without a proven accounting treatment.

The audit payload records these constraints and adds explicit flags for sampled portfolio precision, included unrealized PnL/vault balances, funding/fee balance effects and double-counting hazards. These constraints do not compute a return. `verified_return_available` and `ranking_eligible` remain false.

Official references:
- [Portfolio graphs](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/portfolio-graphs)
- [Entry price and PnL](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/entry-price-and-pnl)
- [Funding](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding)
- [Info endpoint](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint)

### Persisted vault coverage in each reconciliation audit

Each Hyperliquid reconciliation run now includes a separate `vault_coverage` object built from that account's exact non-funding ledger result and vault-discovery result before the audit is persisted. It records the current user vault-equity observation, position count and total, detail coverage and user matches, plus vault-event counts and matches against current positions. This is coverage evidence only: a current position match is not historical proof, vault event amounts are not reconciled to equity movements, and the object always keeps `vault_events_reconciled`, `verified_return_available` and `ranking_eligible` false. Missing source results remain explicitly represented rather than replaced by a newer snapshot.

