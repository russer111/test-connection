# Modular Crypto Research & Trading Bot

An extensible, multi-asset and multi-currency platform for market monitoring, research and (initially) paper trading. Its project-wide objective is to grow the initial capital through sufficiently researched, risk-controlled opportunities across assets, pairs, venues and quote currencies. THORChain BTC accumulation is one dedicated strategy module—not the objective of the entire platform. Strategies may operate and account in BTC, USDC, USDT or other approved native quote assets; capital rotation between them is optional and evidence-driven.

## Safety-first defaults
- Paper trading / read-only market data only. No live order execution is implemented.
- Public market data only; no exchange credentials are required.
- Every strategy emits a proposal. A central deterministic risk gate decides whether it may be simulated.
- AI may summarize evidence, but cannot authorize transactions or override risk limits.
- Secrets belong in environment variables, never in Git.

## Planned modules
1. Market data adapters: THORNode/Midgard, exchange WebSockets/REST, DEX and on-chain data.
2. Normalization and historical store: common instruments, timestamps, OHLCV, order books, pool depth, fees and provenance.
3. Opportunity scanners: THORChain BTC accumulation plus independent multi-asset/multi-quote opportunity discovery, volatility/range expansion, cross-venue divergence, spot/DEX strategies, LP discovery and position analytics.
4. Intelligence layer: versioned fundamental knowledge base, historical event/pattern research, chart analytics, continuous news ingestion, source confidence and portal/Telegram event feed. Future research module: Whale Intelligence (wallet/position history and predictive-value research), sharing validated wallet-performance infrastructure with the separately planned Copy Trading module.
5. Risk engine: exposure, liquidity, spread, slippage, loss limits, stale/conflicting-data circuit breakers, scoped/global pause and kill switch.
6. Paper broker and ledger: simulated fills, fees, balances and P&L.
7. API and portal: market overview, research pages, interactive charts, news/event feed, portfolio risk cockpit, LP intelligence and audit trail.
8. Research validation: historical replay, event studies, walk-forward tests and live dry-run comparison.
9. AI Model Intelligence & Orchestration: future internal research/engineering capability to benchmark multiple AI providers, prepare task-specific prompts, delegate bounded work where supported, cross-check results and preserve an audit trail. Separate from paused customer-facing AIH; no model authority over risk gates, live trading, repository merges or production deployment.

## Project-wide trading objective

- [Capital growth and multi-currency trading objective](docs/CAPITAL_GROWTH_AND_MULTI_CURRENCY_TRADING_OBJECTIVE.md) — binding distinction between the THORChain BTC-specific objective and the platform-wide multi-asset, multi-quote profit objective.

## Documentation
- [Free cloud high-availability infrastructure plan — OCI primary, independent GCP watchdog and Cloudflare R2 backups](docs/FREE_CLOUD_HA_INFRASTRUCTURE_PLAN.md)
- [Trading-first internal system plan — private trading lab, multi-chain Paper Trading and guarded live-pilot gates](docs/TRADING_FIRST_INTERNAL_SYSTEM_PLAN.md)
- [THORChain quote validation contract — expiry, fee reconciliation and read-only safety](docs/THORCHAIN_QUOTE_VALIDATION.md)

- [Accelerated portal MVP delivery plan — scope, workstreams, timeline and release gates](docs/ACCELERATED_PORTAL_MVP_DELIVERY_PLAN.md)

- [AI Model Intelligence & Orchestration — multi-model research, evaluation, safe delegation and audit](docs/AI_MODEL_INTELLIGENCE_AND_ORCHESTRATION.md)
- [AI server-only provider security research — privacy, retention, data boundary and integration gates](docs/AI_SERVER_ONLY_PROVIDER_SECURITY_RESEARCH_2026-12-23.md)
- [Android thin client and controlled server security architecture](docs/ANDROID_THIN_CLIENT_SERVER_SECURITY_ARCHITECTURE.md)
- [Trusted BTC admin OIDC provider adapter specification](docs/BTC_TRUSTED_OIDC_PROVIDER_ADAPTER_SPEC.md)
- [BTC admin OIDC authorization-code and callback implementation plan](docs/BTC_OIDC_AUTHORIZATION_CODE_CALLBACK_IMPLEMENTATION_PLAN.md)
- [BTC admin OIDC callback parser and authorization request primitives](src/bot/btc_security_oidc_authorization.py)
- [BTC admin OIDC token-endpoint HTTPS transport security design](docs/BTC_OIDC_TOKEN_ENDPOINT_TRANSPORT_SECURITY_DESIGN.md)
- [BTC admin OIDC token response parsing and validation](docs/BTC_OIDC_TOKEN_ENDPOINT_TRANSPORT_SECURITY_DESIGN.md#strict-token-response-parser)
- [BTC admin OIDC encryption-key operations and rotation runbook](docs/BTC_OIDC_ENCRYPTION_KEY_OPERATIONS.md)
- [BTC policy identity and authorization technical specification](docs/BTC_POLICY_IDENTITY_AUTH_TECHNICAL_SPEC.md)
- [DEX Scalping Lab — deferred DEX-only spot scalping module and safety blueprint](docs/DEX_SCALPING_LAB_BLUEPRINT.md)
- [Verified project status audit and next steps (updated 2026-12-19)](docs/PROJECT_STATUS_AUDIT_2026-12-19.md)
- [Read-only DEMO integration audit (2026-12-19)](docs/DEMO_RUNTIME_INTEGRATION_AUDIT_2026-12-19.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [DEX LP research and management](docs/LP_RESEARCH_AND_MANAGEMENT.md)
- [Intelligence, historical research and capital protection](docs/ANALYTICS_INTELLIGENCE_AND_CAPITAL_PROTECTION.md)
- [Technical Market Intelligence: indicators, Fibonacci, live charts and validation plan](docs/TECHNICAL_MARKET_INTELLIGENCE_PLAN.md)
- [Whale Intelligence research plan (future analytics research; not active)](docs/WHALE_INTELLIGENCE_RESEARCH_PLAN.md)
- [Deterministic capital protection engine](docs/CAPITAL_PROTECTION_ENGINE.md)
- [Multi-source crypto news intelligence](docs/NEWS_INTELLIGENCE_PIPELINE.md)
- [Mandatory change preservation and backup policy](docs/BACKUP_AND_CHANGE_POLICY.md)
- [Cloudflare R2 encrypted source backup and recovery](docs/CLOUDFLARE_R2_SOURCE_BACKUP.md)
- [Commercialisation and monetisation strategy](docs/COMMERCIALISATION_STRATEGY.md)
- [Portal product master plan: concept, modules, architecture, phases, monetisation and promotion](docs/PORTAL_PRODUCT_MASTER_PLAN.md)
- [THOR AI HUB: specialist assistants, freemium access, security, architecture and delivery gates](docs/AI_HUB_ARCHITECTURE.md)
- [THOR AI HUB implementation notes: orchestration, durable usage ledger, OpenAI Responses adapter foundation and validation](docs/AI_HUB_IMPLEMENTATION_NOTES.md)
- [THOR AI HUB identity, customer authentication and tenant isolation design](docs/AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md)
- [Market data ingestion and storage](docs/MARKET_DATA_AND_STORAGE.md)
- [BTC Paper Observer atomic position snapshots — implementation plan and safety gates](docs/BTC_PAPER_OBSERVER_POSITION_ATOMICITY_PLAN.md)
- [Independent market-data sources and market-integrity architecture (2026-12-20)](docs/INDEPENDENT_MARKET_DATA_AND_INTEGRITY.md)
- [Research data and evidence ledger (spot-only, append-only foundation)](docs/RESEARCH_DATA_AND_EVIDENCE_LEDGER.md)
- [Open-source market terminals and charting architecture audit (2026-12-19)](docs/OPEN_SOURCE_MARKET_TERMINALS_AUDIT_2026-12-19.md)
- [Deep source-code review: feed, candles, order flow and chart terminals (2026-12-19)](docs/DEEP_SOURCE_CODE_REVIEW_2026-12-19.md)
- [Sequence-synchronised order book, depth resilience and exit-cost analytics](docs/SEQUENCE_SYNCHRONISED_ORDER_BOOK.md)
- [Reliability engineering and operations gates](docs/RELIABILITY_ENGINEERING_AND_OPERATIONS.md)
- [Disaster recovery and encrypted database backups](docs/DISASTER_RECOVERY_RUNBOOK.md)
- [Watchdog and operational alerts](docs/OPERATIONS_WATCHDOG.md)
- [Portable chat transcript](docs/CHAT_TRANSCRIPT.md)
- [Chat archive and recovery guide](docs/CHAT_ARCHIVE_AND_RECOVERY.md)

## Isolated persistent DEMO runtime

A separate Compose file provisions only a dedicated PostgreSQL database, migrations and API. It uses its own named volume (`thorchain-demo-postgres`), binds the API to localhost only, and does not start the general market collectors. The Paper Observer remains disabled by default. This is infrastructure scaffolding; it does not create an ACTIVE virtual portfolio or prove that the external feed is running.

```bash
cp .env.demo.example .env.demo
# Edit .env.demo and replace both placeholder secrets.
docker compose --env-file .env.demo -p thorchain-demo -f docker-compose.demo.yml up -d
```
