# Accelerated Delivery Plan — Working Portal and Thin Android Client

**Decision date:** 2026-12-23  
**Status:** Proposed execution baseline  
**Repository:** `russer111/test-connection`  
**Working branch at review:** `feature/btc-paper-valuation-history`

## 1. Objective

Deliver the earliest genuinely usable internal release of the crypto intelligence and paper-trading portal, followed by its thin Android client. Optimize elapsed time to a working end-to-end product, not the number of modules or lines of code.

The platform-wide objective remains multi-asset and multi-currency capital growth with evidence-based risk control. THORChain BTC accumulation is one strategy module only. Strategy P&L remains in its native quote/accounting currency; BTC-equivalent portfolio display is optional reporting.

This release is read-only and Paper Trading only. It must not place live orders, sign transactions, hold user keys, or move funds.

## 2. Important discovery: do not rebuild the portal

The current branch already contains a substantial product shell:

- FastAPI serves the portal from `src/bot/static/index.html`, `app.js` and `styles.css`.
- The existing UI already has market overview, top-100/search, THORChain pools, order book/liquidity, copy-trading overview, news, capital-protection views and paper portfolios.
- The API already exposes corresponding routes for system health, market data, order book, research, THORChain, news, copy-trading and protection.
- PostgreSQL, Alembic migrations, Docker Compose, a separate DEMO Compose stack and automated CI are already present.
- The latest checked CI run for the branch head at review (commit `2cf95937a6f741a7691328edeec3a820735d1d72`, run `51353550961`) passed. The single CI job took about 2 minutes 25 seconds.

**Decision:** keep the existing FastAPI + PostgreSQL + static portal implementation for the first release. Do not replace it with a new React/Vue frontend, a new full-stack template, or microservices. A framework migration would add work without solving the current delivery bottleneck. Improve the existing UI incrementally; adopt a richer frontend only if measured limitations justify it.

## 3. First-release boundary

### Must work end to end

1. Secure sign-in for the internal owner/operator; server-side authorization on protected routes.
2. Responsive market overview with a small configurable multi-asset watchlist and native quote currencies.
3. Asset search/detail, candles, order-book/depth view where the source is healthy, and visible freshness/provenance.
4. THORChain pool/network view and the dedicated BTC Accumulator page.
5. Paper portfolio balances, positions, fills, fees, native-currency P&L, drawdown and event journal.
6. Signal/proposal explanation, risk-gate decision and reason for rejection/uncertainty.
7. News/event feed with source links and source-health indicators.
8. System-health page showing provider, collector, scheduler and database state.
9. Telegram delivery for a small set of high-severity alerts, without making Telegram a dependency for ingestion.
10. A mobile-friendly portal that remains usable on a phone.

The first watchlist should be deliberately small and configurable. Do not make the entire Top-100 universe, every news source or every exchange a release blocker. The data model and APIs must remain multi-asset/multi-currency from the beginning.

### Explicitly defer

- Live order execution, wallet signing, custody, withdrawals and autonomous transactions.
- Full commercial billing/subscriptions and public multi-tenant onboarding.
- Advanced TMI indicators and chart-pattern research beyond the minimum useful charts.
- AIH and AI Model Intelligence & Orchestration (both remain paused).
- Transaction Security Guard work (remains paused).
- Whale Intelligence, Copy Trading execution, DEX Scalping Lab and automated LP management.
- Broad strategy expansion before the first end-to-end Paper Trading workflow is reliable.

Existing research and design documents remain preserved; deferral is not cancellation.

## 4. Delivery sequence and target

These are engineering targets assuming focused, regular work and no major new infrastructure or security blocker. They are not guarantees.

| Increment | Target | Exit condition |
|---|---:|---|
| A. Release-path audit and scope lock | 2–4 working days | One agreed release head, a short blocker list, no ambiguous merge/rebase operation |
| B. Working web alpha | 1–2 weeks | Deployed API + database + existing portal; login, health, market data and visible data-quality state work |
| C. Complete Paper Trading vertical slice | 1–2 weeks | Proposal → risk gate → simulated fill → append-only ledger → portfolio/history UI works in one reproducible scenario |
| D. Operator-ready internal MVP | 1–2 weeks | THORChain/BTC module, small multi-asset watchlist, news, alerts, health, backup/restore and failure-state handling are usable |
| E. Thin Android client | 2–4 weeks, partly parallel | Minimal authenticated client consumes the same server API; no strategy, database or provider secrets in APK |

**Planning range:** a useful internal web MVP in approximately 4–8 weeks of focused engineering; web MVP plus a minimal native Android client in approximately 6–10 weeks if Android work can overlap. A mobile-installable PWA may provide phone access earlier, but it does not replace the required thin Android APK.

The 2–4 week Paper Trading forward-observation period should run after the first stable alpha and can overlap with UI and Android work. It must not be shortened into a claim of strategy profitability.

## 5. Execution model that reduces elapsed time

### 5.1 Build vertical slices, not layers in isolation

Each increment must cross the full path:

`provider → validation/provenance → storage → API → portal → audit/health`

For the trading workflow:

`market observation → strategy proposal → deterministic risk gate → Paper broker → append-only ledger → portfolio UI`

Do not spend several weeks completing a subsystem that cannot yet be exercised through the portal.

### 5.2 One modular monolith, few deployables

Keep one Python codebase, one PostgreSQL database and explicit module boundaries. Initially deploy only:
- API + static portal;
- PostgreSQL;
- one separately restartable worker/collector process only where continuous work requires it.

Do not split into microservices or add Redis/Kafka/Kubernetes unless measurements prove a need. A single repository and shared typed contracts reduce integration overhead.

### 5.3 Reuse existing UI and APIs

- Audit the existing disabled navigation items and activate them only when their backing API and data-quality contract are complete.
- Replace placeholder/demo values with real persisted observations; never silently display stale or single-source data as healthy.
- Add a small number of focused screens and API endpoints only where there is a concrete end-to-end gap.
- Keep the existing vanilla JavaScript/CSS portal for the first release. Do not introduce a frontend build system solely for appearance.

### 5.4 Split work into parallel, independently testable tracks

- **Core/data:** finish the remaining observer/ledger integrity blockers; wire the approved Paper Observer in an isolated DEMO environment only after its gates pass.
- **Portal/API:** connect existing views to real API responses, show freshness and missing-data states, finish mobile responsiveness.
- **Operations:** Railway deployment, health/readiness, migrations, logs, backups and restore evidence.
- **Android:** begin only against a stable API contract; minimal sign-in, overview, alerts and deep links. All privileged decisions remain server-side.

Parallel tracks must share a short API contract and acceptance test; do not create competing data models or duplicate risk logic.

### 5.5 Keep CI fast without weakening release confidence

The latest measured CI run was already about 2m25s, so CI duration is not the primary bottleneck today. Preserve the current SQLite/PostgreSQL, lint, frontend syntax, encrypted backup/restore and Compose smoke checks. If the suite grows, split independent jobs and cache dependencies; keep database/risk/ledger tests mandatory for relevant changes. Use a separate scheduled/release soak suite for longer provider and runtime checks rather than slowing every small documentation/UI change.

### 5.6 Short-lived, reviewable changes — but no unsafe history surgery

The current PR #34 is still Draft/open, contains 194 changed files and 1,125 commits, and GitHub currently reports `mergeable=false`. Do not merge it blindly, rebase it, force-push it or rewrite history. First reconcile the exact branch graph and establish a safe release path. After that, keep new work in small, narrowly scoped changes with explicit acceptance criteria and CI evidence. Protect the known-good state and retain the existing backup policy.

## 6. Deployment approach

Use the existing Railway project and services before creating anything new. At review, the development environment contains API and PostgreSQL services; their latest recorded deployments are SUCCESS, but the API deployment has no public URL and this does not establish that the current branch is deployed or that the portal is publicly reachable.

Next operational gate:
1. Confirm the API service's source repository, branch, root/build/start commands and environment variables.
2. Deploy the reviewed release commit to the isolated development environment only.
3. Run migrations, `/health` and `/ready` checks, then a real portal/API smoke scenario.
4. Verify logs, provider freshness, database persistence and restart recovery.
5. Add a public domain only after authentication, TLS, rate limits and access controls are verified.
6. Keep spend monitoring enabled; do not add services or paid data subscriptions merely to accelerate the first release.

A Railway health check should be treated as deployment readiness, not proof that market data, the Paper Observer or the user workflow is functioning.

## 7. Definition of “working”

The MVP is not accepted because the page loads or the CI is green. It is accepted only when an operator can:

- sign in;
- see current market data with source, timestamp and quality state;
- inspect an asset and a THORChain pool;
- view a paper portfolio in its native accounting currency;
- follow a proposal through the deterministic risk decision;
- see a simulated fill and reconciled ledger/history;
- receive an alert;
- identify a failed/stale provider without the UI showing a false healthy state;
- restart the application and retain the same history;
- restore a verified backup in an isolated environment.

No live trading is part of this acceptance test.

## 8. Immediate next work

1. Reconcile PR #34 and the active branch state; do not merge or rewrite history.
2. Produce a concise implementation gap matrix for existing portal screens and API routes: working, partial, disabled, missing, provider-blocked.
3. Identify the smallest safe end-to-end Paper Trading scenario and make it the release-critical vertical slice.
4. Verify Railway source linkage and deploy the reviewed commit to development only when the release head is agreed.
5. Start the mobile PWA/Android work only after the API/auth contract is stable.

## 9. External engineering references

- [FastAPI documentation](https://fastapi.tiangolo.com/) — typed API development and automatic OpenAPI documentation.
- [FastAPI full-stack template](https://github.com/fastapi/full-stack-fastapi-template) — reference for common patterns only; not a recommendation to replace this repository's existing stack.
- [Android app architecture](https://developer.android.com/topic/architecture) and [Jetpack Compose](https://developer.android.com/develop/ui/) — UI/data separation and a minimal native client.
- [Railway monorepo deployments](https://docs.railway.com/deployments/monorepo), [health checks](https://docs.railway.com/deployments/healthchecks) and [PostgreSQL](https://docs.railway.com/databases/postgresql) — deployment and runtime operations.
- [GitHub Actions environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) — deployment gates and environment-scoped secrets.
- [DORA continuous delivery capabilities](https://dora.dev/capabilities/continuous-delivery/) — automated tests, deployment automation and small-batch integration.

---
This plan accelerates delivery by narrowing the first release and reusing what already exists. It does not relax capital-protection, data-provenance, server-side security, Paper Trading or backup requirements.
