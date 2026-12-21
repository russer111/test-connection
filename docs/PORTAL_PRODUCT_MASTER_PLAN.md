# Portal Product Master Plan
## THORCHAIN BTC ACCUMULATOR → Crypto Intelligence & Capital Protection Platform

**Document status:** Product and implementation blueprint  
**Date:** 2026-12-17  
**Repository:** `russer111/test-connection`  
**Working branch:** `foundation/modular-bot`

---

## 1. Product vision

Build a reliable, modular crypto-market intelligence portal with an Android-friendly interface, Telegram notifications, specialist analytical assistants, DEX/LP research, historical research and an independent capital-risk control layer.

The initial product is centred on BTC accumulation and THORChain, but the architecture must support additional assets, protocols, chains, DEXs and research modules without rebuilding the platform.

The product is not merely a trading bot and not a promise of profit. Its core value is to turn fragmented market, protocol, on-chain, historical and news information into traceable analysis, understandable scenarios, timely alerts and risk-aware decision support.

**Working product positioning:** Crypto Intelligence & Capital Protection Platform.  
**Working project name:** THORCHAIN BTC ACCUMULATOR (may later become the name of the first strategy/module rather than the whole portal).

## 2. Product principles

1. Reliability, evidence quality and user trust before growth or monetisation.
2. Read-only data ingestion and paper/simulation mode first.
3. AI explains and researches; deterministic policy code controls permissions and safety gates.
4. Every important metric and alert has provenance, timestamp, freshness and confidence/missing-data indicators.
5. Never market forecasts, APY or backtests as guaranteed results.
6. No hidden paid influence over news ranking, risk scores, pool rankings or research conclusions.
7. No secrets, seed phrases, raw private keys or withdrawal-enabled credentials in source control, logs, Telegram or ordinary databases.
8. Build one shared platform with modular services, not disconnected mini-applications.
9. Keep the system portable and recoverable: versioned code, migrations, backups, audit logs, documented restore procedures.
10. No live trading, autonomous LP actions, custody or discretionary management in the initial releases.

## 3. Target users and jobs to be done

### Initial internal operator
Needs a single reliable view of BTC/THORChain/DEX conditions, research history, opportunities, risk state and actionable alerts.

### Advanced retail user
Wants understandable market context, charts, historical comparisons, protocol/LP research, configurable alerts and specialist assistants.

### Professional / team user (later)
Needs broader coverage, API access, shared dashboards, longer history, exports, auditability and operational reliability.

The first release should serve the internal operator exceptionally well. External user features and billing must not distract from validating the underlying data and risk systems.

## 4. Portal information architecture

### 4.1 Market Overview
- BTC and tracked-asset prices, market breadth and volatility.
- THORChain network/pool summary.
- Selected market structure and liquidity indicators.
- Major news/events and upcoming known protocol events.
- Data freshness, provider health and global risk state.
- Short daily/weekly research summaries.

### 4.2 BTC Accumulator
- Configurable accumulation rules, cadence, thresholds and target allocation.
- Read-only quotes and estimated execution costs.
- Historical replay, paper ledger, simulated fills and benchmark comparison.
- Signal explanation, invalidation conditions and risk-gate result.
- No live order execution in initial release.

### 4.3 THORChain Intelligence
- Network state, pools, depth, volume, fees, swaps and liquidity changes.
- Protocol mechanics, tokenomics, releases, governance and incident history.
- Pool-level and network-level charts.
- Data quality and source attribution.

### 4.4 DEX Liquidity / LP
- Multi-chain pool discovery and filtering.
- Organic fees separated from token incentives.
- Net-yield scenarios after divergence loss, gas, rebalancing and exit costs.
- Comparison against HODL benchmark.
- Read-only wallet/position tracking in a later phase.
- Transaction plans and user wallet signing only after separate review; bounded automation much later.

### 4.5 Crypto News Intelligence
- Unified feed from official protocol/exchange sources, primary announcements, security feeds, reputable publishers and licensed APIs/RSS.
- Canonical URL, publisher, publication and ingestion timestamps.
- Deduplication and event clustering without losing original source links.
- Event categories: protocol/security, regulation, macro, exchange, token/market, chain outage, governance, funding/institutional, product/release.
- Separate fact, source claim, AI interpretation and speculation.
- Confidence, severity, likely affected entities and possible impact pathways.
- Correction/update tracking and source-health indicators.
- Telegram alerts for high-severity events.

Coverage cannot honestly be described as literally "all sources". Source availability, licensing, latency, language, API limits and reliability differ. Maintain a source registry and explicitly show coverage gaps.

### 4.6 Historical Research & Patterns
- OHLCV and selected on-chain/protocol time series.
- Multi-timeframe charts, indicators, regimes, correlations and drawdowns.
- Event studies and historical analogues with sample counts.
- Backtests with fees, slippage, funding/gas where relevant.
- Walk-forward and out-of-sample validation; avoid look-ahead and survivorship bias.
- Store forecasts/signals with the evidence available at the time and measure subsequent outcomes.
- Label historical analogues as context, not predictions.

### 4.7 Capital Protection Center
- Portfolio and strategy exposure by asset, chain, protocol and correlated group.
- Volatility, spread, depth, price impact, slippage, depeg and liquidity-outflow monitoring.
- Protocol exploit, chain halt, oracle failure, governance/admin change and data-provider outage alerts.
- Stale/conflicting critical data fails closed: do not create a false green/normal state.
- Per-module pause, global pause and kill switch.
- Explain every risk-state transition and preserve an audit trail.
- Initially issue alerts and simulated protective proposals only. Any live action requires separate explicit opt-in, exact permissions, strict limits, independent security review and legal review where relevant.

### 4.8 AI Specialist Advisors
Initial specialist roles:
- BTC / accumulation research assistant.
- THORChain protocol analyst.
- DEX / LP pool analyst.
- News and event analyst.
- Historical patterns / quantitative research assistant.
- Portfolio risk explainer.
- General market briefing assistant.

Each assistant should use shared, permission-aware retrieval over the same versioned knowledge base and approved data services. Answers should cite underlying source records, distinguish facts from interpretation, disclose uncertainty and avoid unsupported personalised transaction recommendations. AI cannot bypass the central risk engine.

### 4.9 Alerts, Telegram and user settings
- Telegram bot for opt-in notifications, critical alerts and daily summaries.
- Web portal notification centre with read/unread and event history.
- User-configurable watchlists, thresholds, quiet hours and severity.
- Notification delivery is decoupled from ingestion: Telegram outage must not stop market monitoring.
- Protect bot tokens and user identifiers; provide unsubscribe and notification controls.

## 5. Shared platform architecture

Prefer a **modular monolith for the first working release**, with clear internal boundaries. Split into separately deployed services only when measured scale or reliability needs justify it.

### Logical flow

Providers / APIs / WebSockets  
→ ingestion adapters  
→ normalized events and observations  
→ validation, deduplication and provenance  
→ historical store + operational database + cache  
→ analytics / research / news intelligence  
→ strategy proposals and risk evaluation  
→ API  
→ responsive web portal / PWA + Telegram

### Proposed components

- **Frontend:** responsive web application, mobile-first layouts, installable PWA where practical. Native Android application can follow using the same backend; avoid building two separate product stacks initially.
- **Backend API:** typed Python API (FastAPI is a reasonable candidate) with versioned endpoints and authentication.
- **Workers:** scheduled and streaming ingestion, news processing, historical backfills, analytics and notification jobs.
- **Core domain:** normalized asset, chain, pool, source, article, event, observation, signal, risk state, user and audit contracts.
- **Database:** PostgreSQL for durable multi-user data. Start with SQLite only for local prototype if appropriate. Consider TimescaleDB or partitioned PostgreSQL for time-series scale after measuring volume.
- **Cache / queue:** Redis or a managed equivalent only when needed for caching, jobs and distributed locks; avoid making it a single point of failure.
- **Object storage:** raw licensed/public datasets, reports and encrypted backups with retention controls.
- **Observability:** structured logs, metrics, traces, health checks, uptime monitoring and alerting.
- **Deployment:** Docker-based, environment-configured, reproducible deployments. Keep provider-specific assumptions out of domain logic.

### Data source policy
Start with a small number of reliable sources and expand deliberately. Evaluate official APIs, rate limits, terms, attribution, commercial redistribution rights, latency and historical coverage before integrating. Use aggregators for discovery, but verify important on-chain balances, quotes and protocol states against authoritative chain/protocol data when feasible.

## 6. Security, privacy and operational reliability

- Secrets only in a proper secret manager or protected environment variables; never commit `.env`.
- Separate read-only data credentials from any future transaction signer.
- No seed phrase collection or custodial wallet model.
- Least privilege, 2FA for administrators, secure session handling and tenant isolation.
- Rate limits, input validation, dependency scanning, audit logs and incident response process.
- GDPR/privacy-by-design: data minimisation, purpose limitation, retention schedule, export/delete workflows and appropriate consent.
- Backups: encrypted database backups, code mirror, independent archive storage, retention generations and scheduled restore tests.
- Provider failures: bounded retries, backoff, circuit breakers, stale-data handling and degraded-mode indicators.
- Recovery objective (RPO/RTO) should be set and tested before public launch; do not promise uptime until measured.
- Risk engine must remain operationally independent from the AI/news summarisation path.

## 7. Capital-protection model

Use a layered model:

1. **Market controls:** volatility jumps, gaps, spread widening, depth deterioration, slippage and abnormal volume.
2. **Asset controls:** depeg, abnormal correlation, token transfer restrictions and concentration.
3. **Protocol controls:** exploit/security reports, chain halt, RPC disagreement, contract/admin/hook changes, abnormal TVL outflows.
4. **Data controls:** stale feeds, missing candles, sequence gaps, source disagreement and provider outages.
5. **Portfolio controls:** exposure, drawdown, correlated exposure and position/strategy limits.
6. **Action controls:** block new proposals, pause a module, pause all automation, or request human review.

Risk states should be explicit, e.g. NORMAL → ELEVATED → HIGH → CRITICAL / PAUSED, with documented transition rules, hysteresis/cooldowns and audit records. A pause can stop new system actions but cannot guarantee an exit from illiquid or halted markets.

Initial behaviour is alert + simulation + pause of internal paper strategies. No autonomous real-money defensive trade in the MVP.

## 8. Research quality and model governance

- Every metric has a definition, formula, unit, source and update cadence.
- Store point-in-time data so historical studies do not use information unavailable at the time.
- Use train/validation/test separation and walk-forward tests.
- Include realistic fees, spreads, slippage, gas, funding, latency and partial-fill assumptions where applicable.
- Report sample size, uncertainty, drawdown, exposure and failure cases, not only win rate or headline return.
- Compare with simple baselines (buy-and-hold, DCA, cash/stable benchmark as appropriate).
- Version strategies, parameters, models and risk policies.
- Track signal outcomes and false positives; allow rollback of model/data pipeline versions.
- AI summaries must link to source evidence and cannot create facts unsupported by retrieved data.

## 9. Monetisation and product tiers

Adopt **freemium + subscription** as the primary future business hypothesis. Introduce it only after internal reliability and a closed beta.

### Free
- Public/basic market dashboard and selected delayed/basic metrics.
- Public news feed and educational explainers.
- Limited history, watchlists and basic alerts.
- Clearly labelled advertising only when traffic and user experience justify it.

### Pro
- Expanded dashboards and historical depth.
- Custom watchlists and alerts.
- Selected specialist advisors and higher usage quotas.
- More charts, event context and exports.

### Premium
- Full research modules, DEX/LP economics and portfolio analytics.
- Advanced historical studies and scenario tools.
- Higher AI, alert and export limits.
- Custom dashboards and reports.

### VIP / Professional
- Highest usage limits, advanced reports, team features, priority support and optional API access.
- Avoid selling personalised regulated crypto advice or discretionary management unless the legal model and any required authorisation/partner structure are in place.

### Additional channels, later
- Clearly disclosed sponsorships and advertising.
- Disclosed affiliate referrals after conflicts and compliance review.
- B2B/API licensing, white-label dashboards and research reports after data rights and service levels are established.

Previously discussed price ranges (€9–19 Pro, €29–59 Premium, €79–149 VIP per month) are hypotheses only. Validate willingness to pay, retention, support burden and unit economics before publishing prices.

### Monetisation safeguards
- Server-side plan entitlements; hiding a button in the frontend is not access control.
- Meter AI calls, alerts, API requests, history depth and exports.
- Billing provider abstraction, transparent renewal/cancellation and graceful downgrade.
- Advertising and sponsorship systems isolated from rankings, risk scores and editorial decisions.
- No paid favourable pool rating, token promotion disguised as research, or undisclosed affiliate conflict.

## 10. Promotion and audience development

Do not buy significant traffic before product retention and reliability are proven.

### Pre-launch
- Publish a clear product website and transparent methodology pages.
- Create useful educational material: THORChain explainers, BTC accumulation research, LP risk guides, event-analysis examples and incident post-mortems.
- Build an opt-in email/Telegram waitlist; do not spam.
- Invite a small group of technically capable beta users and collect structured feedback.

### Closed beta
- Recruit relevant users from crypto research, THORChain/DeFi communities and professional networks, respecting community rules.
- Publish changelogs, known limitations and incident reports.
- Measure activation, returning users, alert usefulness, false positives and support effort.
- Ask beta users which workflows save time or improve situational awareness.

### Public launch
- Launch a genuinely useful free tier.
- Search-friendly evergreen research pages and public methodology.
- Regular market briefings and protocol research with source citations.
- Demonstrations and product walkthroughs; transparent performance and limitations.
- Community participation in relevant Telegram, Discord, X and other channels without spam or misleading claims.
- Referral programme only after abuse controls and economics are understood.

### Growth optimisation
- Measure acquisition source, activation, retention cohorts, free-to-paid conversion, churn, support cost and infrastructure/data cost per active user.
- Improve onboarding and first-session value before scaling paid ads.
- Partnerships only where commercial relationships and data provenance are disclosed.
- Never promote guaranteed returns or imply that an alert prevents losses.

## 11. Legal and compliance workstream

Before serving external users, obtain qualified legal advice for intended jurisdictions, initially assessing the EU/Netherlands.

Review at minimum:
- Whether any advisor output or workflow becomes personalised crypto-asset advice or another regulated crypto-asset service under MiCA.
- Authorisation/partner requirements, suitability and conduct obligations where applicable.
- Marketing communications, performance claims and financial promotions.
- GDPR, cookies/consent, retention, security and data subject rights.
- Consumer subscription disclosures, cancellation, refunds and VAT.
- Advertising, sponsorship and affiliate disclosure.
- Data-provider licences and redistribution rights.
- Terms, privacy policy, risk disclosures and incident communications.

Disclaimers do not change the substance of a regulated service. Keep the initial public product informational, non-custodial and non-executing until the legal position is reviewed.

## 12. Phased implementation plan and release gates

### Phase 0 — Product foundation and reproducible development
Deliver:
- Confirm product requirements, data contracts and module boundaries.
- Repository cleanup, configuration, local developer setup and automated test workflow.
- Docker development environment and initial database migrations.
- Master product plan, architecture, backup and recovery documentation.
- Minimal responsive portal shell and health/status endpoint.

Exit gate: reproducible local start, CI tests passing, configuration documented, backup/restore procedure demonstrated.

### Phase 1 — THORChain/BTC data MVP
Deliver:
- Reliable read-only Midgard/THORNode adapters and provider health.
- BTC/THORChain snapshots, pool metrics and basic historical ingestion.
- Normalized schemas, timestamps, source provenance and data freshness.
- First responsive Market Overview and THORChain pages.
- Telegram test alerts and a simple status dashboard.

Exit gate: monitored data pipeline, gap/staleness tests, visible provider status and no live execution.

### Phase 2 — History and BTC paper strategy
Deliver:
- OHLCV/history store and chart API.
- BTC accumulation rules, cost-aware quote estimates and paper ledger.
- Replay engine and benchmark comparisons.
- Paper forward test lasting at least 2–4 weeks, with documented results and limitations.

Exit gate: reproducible replay, realistic simulated costs, tests and a clear audit trail.

### Phase 3 — News intelligence MVP
Deliver:
- Source registry and initial official/primary sources plus selected reputable feeds.
- RSS/Atom/API ingestion, canonicalisation, deduplication and event clustering.
- Source timestamps, confidence/severity labels and corrections.
- Portal news feed and Telegram high-severity notifications.

Exit gate: source traceability, measured alert latency, duplicate handling, failure tests and no fabricated event summaries.

### Phase 4 — Research and specialist analytics
Deliver:
- Versioned fundamental knowledge base for BTC, THORChain and relevant DeFi/DEX.
- Historical patterns, event studies, multi-timeframe indicators and scenario research.
- Walk-forward evaluation and model/strategy versioning.
- First specialist advisors grounded in approved data and source references.

Exit gate: reproducible studies, leakage checks, uncertainty and evidence shown to users.

### Phase 5 — Capital Protection Center
Deliver:
- Independent deterministic risk engine and central policy gate.
- Exposure/liquidity/volatility/depeg/data-health breakers.
- Per-module/global pause and kill switch.
- Risk dashboard, alert history and simulated protective proposals.
- Fault-injection tests for outages, price gaps, depegs, exploits, chain halts and conflicting data.

Exit gate: critical stale data fails closed; kill switch works without AI/news/Telegram; all risk transitions are auditable.

### Phase 6 — DEX/LP discovery and simulator
Deliver:
- Pool discovery, token/protocol risk metadata and liquidity depth.
- Net-yield estimates, HODL comparison and conservative/base/stress scenarios.
- Concentrated liquidity range and exit-cost simulation.
- Explainable pool ranking and data confidence.

Exit gate: rankings reproducible, incentives separated from organic fees, no transactions submitted.

### Phase 7 — Accounts, user preferences and closed beta
Deliver:
- Secure accounts, tenant isolation, watchlists, preferences and notification settings.
- Basic admin/support console, privacy workflows and audit logs.
- Beta onboarding, feedback collection and usage/quality metrics.
- Mobile-first PWA usability review.

Exit gate: security/privacy review, operational support, backup restoration and beta reliability targets met.

### Phase 8 — Commercial launch
Deliver:
- Free plan and server-side entitlements.
- Billing abstraction, subscription lifecycle and cancellation.
- Pro/Premium/VIP packaging only after willingness-to-pay validation.
- Terms/privacy/cookie/consumer/tax/legal work completed for launch jurisdictions.
- Clearly labelled ads/sponsorship only when audience and retention justify them.

Exit gate: support readiness, transparent methodology, cost-aware unit economics and legal approval.

### Phase 9 — Scale and advanced integrations
Possible later work:
- Read-only wallet and LP position tracking.
- API/B2B products, team accounts and white-label dashboards.
- Additional chains, protocols, data providers and languages.
- User-approved transaction plans and wallet-signed actions after security review.
- Any bounded automation only after separate legal, operational and independent security approval.

## 13. First implementation sprint — what to do now

Do not attempt to build every module simultaneously. Start with a thin, end-to-end vertical slice that proves the architecture:

1. Verify the current repository and existing scaffold; establish the actual test baseline.
2. Add a minimal backend API with health, provider status and read-only market snapshot endpoints.
3. Add database schema/migrations for assets, sources, observations and ingestion status.
4. Implement one reliable THORChain data ingestion path and one BTC price/history source, with provenance and stale-data handling.
5. Build the first mobile-responsive portal shell: Market Overview, THORChain and system health.
6. Add a Telegram notification test path.
7. Add automated tests and CI; run them and record exact results.
8. Package the prototype with Docker and a documented local deployment.
9. Demonstrate a restore from backup before adding more complexity.

**Definition of done for the first slice:** the user can open the portal on an Android phone, see timestamped BTC/THORChain data, understand whether sources are healthy or stale, view a basic chart/status, and receive a test Telegram alert. No trading execution is required.

## 14. Current verified baseline and limitations

As of 2026-12-17, the initial read-only portal shell and FastAPI API have been extended with persistent market data:
- Binance public market-data adapter for BTCUSDT OHLCV candles (read-only, no credentials).
- Midgard current pool snapshots and historical pool depth/price buckets.
- Async SQLAlchemy persistence with SQLite local default and PostgreSQL/asyncpg support.
- API endpoints for BTC candle history and THORChain pool history; cached BTC candles can be returned with an explicit stale flag if the provider is unavailable.
- Background collector process polling recent 1-minute BTC candles and available THORChain pools (default 60-second cadence).
- Docker Compose stack for PostgreSQL, portal API and separate collector.
- Responsive dashboard now displays BTC daily closing-price history and the THORChain pool table.
- Tests cover provider parsing, persistence/upsert, collector orchestration and API history routes.

The first CI run for the storage additions found one incorrect test expectation: the pool-history route correctly returned both a current observation and a historical bucket. The assertion was corrected. GitHub Actions run `50063693533` then completed successfully: **14 passed, 1 warning; Ruff all checks passed**. This run exercised SQLite persistence, API routes, provider parsing and collector orchestration. The enhanced GitHub Actions run `50063829953` completed successfully: **15 passed, 1 warning**, Ruff all checks passed, the PostgreSQL 16 persistence integration test passed, and the Docker image built successfully. This confirms SQLite and PostgreSQL storage compatibility at the tested schema/code version and that the image can be built. It does not yet verify a full Docker Compose service startup, live external provider connectivity, backup/restore, or production hosting.

Important boundaries: data collection is public and read-only; there is no trading or wallet signing. BTC chart values are daily closes, not live ticks. BTC backfill beyond the latest 1,000 candles, Alembic migrations, production database backup/restore automation, data-quality scoring, alerting and provider failover remain future work.

Existing documents to maintain alongside this plan:
- `docs/ARCHITECTURE.md`
- `docs/ROADMAP.md`
- `docs/ANALYTICS_INTELLIGENCE_AND_CAPITAL_PROTECTION.md`
- `docs/LP_RESEARCH_AND_MANAGEMENT.md`
- `docs/COMMERCIALISATION_STRATEGY.md`
- `docs/BACKUP_AND_CHANGE_POLICY.md`
- `docs/MARKET_DATA_AND_STORAGE.md`
- `docs/CHAT_ARCHIVE_AND_RECOVERY.md`
- `docs/CHAT_TRANSCRIPT.md`

## 15. Immediate decisions

Recommended defaults:
- Product: modular crypto intelligence portal, with THORChain/BTC as first focus.
- Interface: responsive web/PWA first; native Android app later on the same backend.
- Backend: Python modular monolith and versioned API.
- Durable database: PostgreSQL; local SQLite only for a small prototype if useful.
- Notifications: Telegram plus portal notification centre.
- Initial operational mode: read-only + paper/simulation.
- Commercial model: free entry tier plus future subscriptions; ads only after meaningful retained traffic.
- Deployment: Docker-portable; select actual host after a current cost/reliability comparison and restore test.
- Backups: GitHub plus independent private mirror/archive; GitLab remains pending user setup.

**North-star outcome:** a trustworthy portal that helps users understand the crypto market and manage information and operational risk—not a black-box bot promising profits.


## 16. Reliability-first execution policy (added 2026-12-17)

Reliability is the primary product requirement, not a later infrastructure task. A stale or contradictory feed must never be shown as healthy merely because the API responds. When a critical dependency or data-quality check fails, dependent signals and automated proposals must fail closed, visibly degrade and require recovery/revalidation.

A dedicated mandatory workstream is documented in [Reliability Engineering & Operations](RELIABILITY_ENGINEERING_AND_OPERATIONS.md). It covers failure behaviour, readiness versus liveness, provider timeouts/retries/circuit breakers, data freshness and gap detection, database migrations, encrypted off-host backups, restore drills, monitoring, incident response and staged release gates.

### Newly verified CI milestone

GitHub Actions run `50064091967` completed successfully on the working branch. It passed:
- SQLite and PostgreSQL test suites.
- Ruff lint.
- Docker Compose configuration validation.
- Full Compose build/start smoke test with PostgreSQL, API and collector, including successful HTTP checks of `/health` and `/v1/system/status`.

This is a meaningful integration check, but it does not prove production uptime or disaster recovery. Production hosting, Alembic migrations, dependency-aware readiness, encrypted off-host backup/restore, external monitoring, provider failover, live deployed-provider connectivity, load/security testing and measured SLOs remain release gates.

### Mandatory next implementation order

1. Add Alembic migrations and a single controlled migration step; remove reliance on concurrent startup schema creation.
2. Separate liveness/readiness and make readiness verify the database and required schema.
3. Add provider timeout/retry/backoff/circuit-breaker policies, source freshness and gap detection, plus collector heartbeat/watchdog.
4. Implement encrypted off-host PostgreSQL backups and a repeatable isolated restore drill; GitLab/off-site code mirror remains pending its repository URL.
5. Add external uptime/metrics/alerting and an incident/rollback runbook.
6. Only then deepen news ingestion, historical analytics and deterministic Capital Protection; add fault-injection tests before any public beta.

Proposed SLO values in the reliability document are targets for later measurement, not current guarantees. No production deployment, APK or capital-protection guarantee is claimed.

### Reliability foundation implementation update (2026-12-17)

Implemented and CI-verified:
- Alembic initial schema migration for BTC candles and THORChain pool snapshots.
- A one-shot Compose migration service; API and collector wait for successful migration and no longer race to create the production PostgreSQL schema.
- Database-aware /ready endpoint distinct from process liveness /health; system status reports storage ready/degraded based on an actual DB/schema check.
- PostgreSQL integration test applies Alembic migration before exercising persistence.
- Encrypted PostgreSQL backup and guarded restore scripts plus disaster-recovery runbook. Scripts are syntax-checked in CI, but have not yet been run against a real off-site provider or restore target.

GitHub Actions run 50067422019 completed successfully: 15 tests passed (1 warning), Ruff passed, Compose configuration validated, migration service completed, API /health and /ready returned success, system status reported storage ready, and the full API/collector/PostgreSQL stack smoke test passed.

Next reliability tasks: prove encrypted off-site backup and isolated restore, add source freshness/gap checks and collector heartbeat/watchdog, add external monitoring/alert routing, and fault-inject DB/provider interruptions. No production deployment or measured SLO is claimed.
### Reliability and recovery milestone update (2026-12-17)

Further implemented and verified:
- Collector heartbeat table and recurring state updates; API status exposes heartbeat age, last success and error. Stale after 180 seconds; absent heartbeat remains unknown.
- Per-source collector outcomes and degraded state on failures.
- Bounded retries with exponential backoff/jitter and Retry-After handling for Binance and THORChain transient network, rate-limit and server failures.
- BTC candle freshness age and missing-bucket detection exposed in API responses.
- Encrypted PostgreSQL backup and guarded restore tested end-to-end in CI using age, PostgreSQL 16 tools, local rclone destination, a separate restore database and restored row/schema checks.

GitHub Actions run 50070634559 passed: 20 tests (1 warning), Ruff, shell syntax, encrypted backup/restore, Compose config, and full Compose stack smoke test including collector process and heartbeat. Run 50070504852 also passed the backup/restore and stack integration checks before the final two data-quality tests were added.

Production boundary: the backup test uses an ephemeral database and local rclone filesystem, not an actual cloud account. No independent off-site remote, production host, external heartbeat alerting, measured RPO/RTO, or production SLO is in place. The collector heartbeat is recorded, but a separate external watchdog/alerting service is still required.

## Copy-trading and trader-discovery source policy

The dedicated source matrix is maintained in `docs/COPY_TRADING_DATA_SOURCES.md`.

- OKX public lead-trader discovery is integrated as an exchange-reported, trust-tier-B feed; the EEA host is used for EU accounts. It is not independently verified performance.
- Hyperliquid account-address collection is integrated for configured public addresses, but there is no assumed public leaderboard. Coverage audits remain unverified.
- Binance Futures Smart Money and Copy Trading leaderboards are recognized official discovery products, but no supported public API contract was identified in the reviewed developer documentation. Do not scrape authenticated pages or reverse-engineer private endpoints.
- Bybit's reviewed copy-trading API is for authenticated order workflows, not public trader discovery. Never request trade-enabled API keys for public-data ingestion.
- Exchange discovery ranks must never be presented as the platform's independently verified ranking. If no trader passes the verified-ranking gate, show that no verified ranking is available.

## 12. THOR AI HUB — separately packaged AI assistant module

The detailed module contract is maintained in [THOR AI HUB architecture](AI_HUB_ARCHITECTURE.md), with the implementation foundation in [AI Hub implementation notes](AI_HUB_IMPLEMENTATION_NOTES.md) and the customer identity/tenant boundary in [AI Hub identity and tenancy design](AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md). It defines Crypto Tutor, Market Analyst, Client Support, Portfolio & Risk Explainer and Technical Assistant; a shared AI Gateway/provider adapter; permission-aware knowledge retrieval; read-only portal tools; tenant isolation; server-side entitlements and usage metering.

Commercial packaging is Free / Pro / Premium / VIP-Team. Free retains useful beginner education and basic support; paid tiers add higher usage, deeper validated research, longer history, exports and priority support. Existing price ranges remain hypotheses until usage cost, retention and willingness to pay are measured.

This is a partially implemented engineering foundation but remains unavailable to customers: no public AI route, customer authentication, tenant-scoped storage, chatbot UI, subscription checkout or runtime integration is implemented. The current admin Bearer token is not customer authentication. The identity/tenant design is a required gate before any customer-facing route. No model API, billing system or production runtime is deployed. No assistant receives trading, wallet, signing, order or risk-control tools. Public launch requires privacy, security, data-licensing and EU/NL legal review.

Identity-provider candidates and the AUTH-1 decision gates are recorded in [AI Hub identity-provider review](AI_HUB_IDENTITY_PROVIDER_REVIEW.md); no vendor has been selected.


### THOR AI HUB AUTH-2 update (2026-12-19)

The first vendor-neutral identity schema foundation is implemented: internal users, external issuer/subject mapping, tenants, memberships and active membership resolution. Migration `0025_portal_identity_tenants` follows the AI usage ledger migration. CI #1227 passed SQLite/PostgreSQL tests, lint, encrypted backup/restore, Compose validation and both smoke suites. This remains backend foundation only: no OIDC token verifier, customer login/session, tenant-scoped customer resource API or public AI route exists. AUTH-3 remains a security gate; no production deployment or provider selection is implied.



### THOR AI HUB AUTH-3 update (2026-12-19 — foundation in progress)

A provider-neutral access-token verifier and tenant-bound opaque session repository have been added, together with migration `0026_portal_sessions`. Token verification is pinned to configured issuer/audience and a fixed HTTPS JWKS endpoint; sessions store only hashes, are short-lived/revocable and revalidate active membership. Test coverage has been added; the latest CI run is pending.

AUTH-3 is not complete and does not enable customer login: no identity provider, authorization-code/PKCE flow, browser session cookie/CSRF middleware, customer resource API, tenant-scoped data migration or public AI route exists. Continue only after CI passes and the next security slice covers browser session handling, cross-tenant resource authorization, request tampering and rollback. No production migration or Railway change.


## Delivery priority update — 2026-12-19

THOR AI HUB is retained as a future portal module but is paused. Current engineering priority is the THORCHAIN BTC ACCUMULATOR core: reliable market-data ingestion and reconciliation, durable historical storage, data-quality observability, analytics, strategy validation, independent risk controls, terminal visibility and extended DEMO/Paper testing. Do not expand AIH, add provider spend, or deploy AI/customer-auth changes until the core work is advanced and the user explicitly reprioritizes it. AIH implementation status and limitations are recorded in `docs/AI_HUB_IMPLEMENTATION_NOTES.md`.


## 4.10 DEX Scalping Lab — deferred module

Add a separate DEX-only spot scalping research module for non-custodial, user-wallet-oriented workflows. Its goal is conservative quote-currency-denominated trading returns (primarily USDC/USDT), not mandatory BTC conversion, high trade count or speculative turnover. It operates from a separately capped DEX risk sleeve and remains isolated from the core BTC accumulation allocation. The module must be willing to remain inactive when no opportunity clears all quality and risk gates.

**Deferred execution gate:** implementation must not start until (1) the core trading engine is debugged, integrated and accepted; (2) paused TSG has been explicitly resumed, completed and reviewed; (3) paused AIH has been explicitly resumed, completed and reviewed; and (4) the user explicitly authorizes this module. This roadmap entry does not resume AIH or TSG and does not change their paused status.

Initial product boundaries:
- Spot DEX only; no CEX deposit/account dependency, no leverage, perpetuals, lending or borrowing.
- Read-only data collection, historical replay and strategy research first; paper trading only after data qualification.
- No wallet signer, seed phrase/private-key handling, transaction signing or broadcasting in the initial scope.
- Candidate venues: Solana Jupiter routing with selected Raydium/Orca/Meteora pools; Uniswap, PancakeSwap and Aerodrome on selected EVM networks; route/intent research through 1inch, UniswapX and CoW Protocol. THORChain is a later BTC-native route study, not presumed suitable for sub-second execution.
- Keep a small, measured allowlist of established protocols, chains, token contracts and pools. Re-evaluate rolling volume, executable depth, fees, pool age, contract/admin risk, chain reliability and source quality; do not select by name or volume alone.
- Candidate strategy families (momentum/continuation, liquidity imbalance, mean reversion and cross-pool divergence) remain hypotheses requiring out-of-sample and paper validation.
- All proposals pass through the existing central deterministic risk engine. Calculate conservative net edge in the pair's quote asset after pool/platform fees, gas/priority fees, price impact, slippage, latency, MEV exposure and failure costs. Maintain USD/BTC-equivalent reporting for portfolio-level risk only; conversion to BTC is optional treasury management, not a trade requirement.
- Segregate the DEX sleeve in user-controlled per-chain wallets/sub-wallets; never auto-top-up it from the BTC reserve, bridge funds during a trading session or silently refill gas from core assets. Track P&L, gas and drawdown independently by chain and quote asset.
- Research priority: Solana, Base and BNB Chain first; TRON as secondary; TON initially observation-only until pool-level depth proves sufficient; Ethereum mainnet mainly for larger-size route research due gas economics. These are dynamic priorities, not a permanent allowlist.
- Token universe: Tier A liquid core, Tier B liquid volatile (smaller limits and higher edge hurdle), Tier C new/thin/meme tokens excluded from real-capital strategies by default.
- Fail closed on stale/conflicting data, uncertain costs, unsafe token/pool, RPC disagreement, failed simulation or inadequate depth. No-trade is an acceptable result.
- Any future wallet signing capability requires a separate threat model, transaction decoder, contract/program allowlist, minimal approvals, isolated signer, human-readable transaction review, independent security review and new explicit user authorization.

Detailed design and research sources: [DEX Scalping Lab blueprint](DEX_SCALPING_LAB_BLUEPRINT.md).
