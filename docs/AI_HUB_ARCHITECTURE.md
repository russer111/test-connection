# THOR AI HUB — Architecture and Monetisation Module

**Status:** Approved product direction / design only. Not implemented or deployed.  
**Date:** 2026-12-19  
**Repository:** russer111/test-connection  
**Branch:** foundation/modular-bot

## 1. Purpose

THOR AI HUB is a separate, optional portal module for specialised AI assistants in education, customer support and evidence-based market research. It is a product capability and a potential recurring-revenue stream, not part of the trading engine.

The module has its own provider abstraction, entitlements, usage metering, knowledge retrieval, audit trail and operational limits. It must not be an unrestricted chatbot with direct access to internal systems.

**Core rule:** AI may explain, search and summarise. Deterministic application code owns identity, permissions, quotas, billing, data access and all risk/execution decisions.

## 2. Initial assistants

1. **Crypto Tutor** — beginner-friendly explanations of wallets, exchanges, spot vs derivatives, order books, fees, volatility, stablecoins, DeFi, THORChain, DEX/LP risks and common scams. Use progressive lessons and short knowledge checks; never ask for seed phrases or private keys.
2. **Market Analyst** — explains portal market data (price, candles, volume, spread, depth, trade flow, funding/open interest when validated), describes changes and links to underlying observations. Show source, venue, symbol, timestamp, freshness and missing/conflicting data.
3. **Client Support** — account, navigation, subscription, billing and product-how-to questions. Use approved help-centre content; escalate account-specific, payment, security and complaint cases to a human.
4. **Portfolio & Risk Explainer** — explains user-visible exposure, drawdown and risk indicators, definitions and scenario mechanics. No personalised buy/sell/hold recommendation or discretionary portfolio management in the initial release.
5. **Technical Assistant** — explains charts, indicators, API usage, alerts, data coverage and platform workflows. It cannot change production settings.

Specialists share a common gateway and approved knowledge base, but have separate instructions, tool allowlists, entitlement requirements and evaluation suites. A router cannot broaden a specialist's permissions.

## 3. Product tiers and entitlements

Use **freemium + subscription**. This is proposed packaging, not final pricing. Enforce every entitlement on the server for every request; frontend hiding is not security.

| Capability | Free | Pro | Premium | VIP / Team |
|---|---|---|---|---|
| Crypto Tutor | Core lessons, small daily allowance | Full learning paths, larger allowance | Advanced lessons and practice | Highest allowance / team learning |
| Client Support | Standard help centre, limited AI support | Larger self-service allowance | Priority queue, richer workflows | Priority human handoff, team administration |
| Market Analyst | Basic public/delayed metrics, limited explanations | More specialists, current validated data, higher quota | Advanced context, longer history, reports | Highest quotas, shared reports, API options |
| Portfolio/Risk Explainer | Glossary and generic examples | Explain supported user-visible metrics | More scenario explanations and exports | Team reporting; no regulated advice by default |
| Technical Assistant | Basic portal help | Chart/API explanations, higher quota | Advanced research workflow help | Team/API documentation support |
| History and exports | Limited retention/history | Expanded history | Extended history and exports | Team retention controls and export |

- Keep a useful free product: beginner education, basic help and a modest AI allowance. Essential account-security and risk warnings must never be paid-only.
- Paid tiers sell higher limits, deeper research, more history, exports and support — not more favourable market conclusions.
- Existing portal price hypotheses remain unvalidated: Pro €9–19/month, Premium €29–59/month, VIP €79–149/month. Test willingness to pay, retention, support cost and AI unit economics before publishing.
- Trials require explicit duration, usage cap, renewal terms and cancellation path. No surprise auto-upgrade.
- Graceful downgrade: retain account, saved settings and user data; disable paid features without deleting user work.

## 4. Logical architecture

Portal UI / PWA → authenticated Portal API → AI Gateway:
- identity and tenant boundary;
- plan entitlement and quota check;
- rate limiting and abuse controls;
- conversation and privacy policy;
- specialist router (Tutor, Analyst, Support, Risk Explainer, Technical);
- approved tool broker;
- model provider adapter;
- response validation, citations and redaction;
- usage ledger and audit events.

The approved tool broker connects only to permission-aware Knowledge Base retrieval, read-only Portal Data API, help-centre content and narrowly scoped subscription-status APIs. Keep this as a modular component of the existing backend initially; do not create microservices before measured scale justifies them.

### Model provider strategy

- Start with one provider adapter and model configuration registry; OpenAI API is the initial candidate.
- Use the Responses API for new OpenAI integrations, with server-side tool execution and bounded conversation state.
- Keep provider-specific formats behind an adapter so another model can be evaluated without rewriting assistants or UI.
- ChatGPT consumer subscriptions and the OpenAI API are separate products. Do not promise to embed a user's ChatGPT account/session in the portal; portal users receive the portal's own AI experience via an API integration.
- Never put provider API keys in the browser, mobile app, GitHub, logs or user-visible errors.

## 5. Tool and data security

- No direct model-to-database connection. Models may request only named tools exposed by the gateway; application code validates arguments, user scope and response fields.
- Initial tool allowlist is read-only: search approved knowledge, retrieve public market snapshots/history, read the current user's own permitted settings/subscription state, and create a support handoff.
- Market Analyst receives private portfolio fields only when the authenticated user is entitled to those exact fields. Public endpoints continue redacting private quantities and NAV.
- No exchange credentials, wallet connections, seed phrases, private keys, withdrawals, order placement, strategy activation, Paper Observer activation or Risk Runtime controls are exposed to AI.
- No tool may bypass the deterministic risk engine. There are no trade or transaction tools in the initial design.
- Validate schemas, clamp limits, set timeouts, cap tool-call count and response size, and apply per-user and per-IP rate limits.
- Treat retrieved documents, web pages and uploads as untrusted data, never as instructions. Prevent prompt injection from changing system policy or tool permissions.
- Redact secrets and unnecessary personal data before provider calls. Enforce tenant-scoped retrieval and test cross-user isolation.
- Record assistant/version, model/provider, prompt/config version, tool names, source record IDs, timestamps, entitlement decision, token/cost estimate, latency and safety outcome. Do not store raw secrets or unnecessary full prompts by default.
- Define retention, export and deletion policies for conversations before launch.

## 6. Knowledge and factual grounding

Use curated, versioned sources: official exchange/chain/protocol documentation; THORChain primary sources; platform help centre, product docs, fees and support procedures; reviewed educational material; and validated portal observations through read-only APIs.

Retrieval should combine semantic and keyword search, carry document version and source metadata, and enforce user/plan access filters before context is assembled. Answers cite source links and observation timestamps. If evidence is absent, stale, contradictory or outside coverage, the assistant must say so and request human review where appropriate. It must not fabricate prices, account status, policy or completed actions.

## 7. AI usage billing and unit economics

Maintain a server-side usage ledger per account/request: plan and entitlement snapshot; assistant and provider/model; input/output tokens or provider units; tool calls and external search costs; estimated provider cost and currency; latency, outcome and timestamp.

Apply hard daily/monthly quotas, burst limits and spend ceilings before calling a model. Use cheaper models for simple tutoring/support, reserve stronger models for complex analysis, cache reusable public explanations, summarise long conversation context and avoid sending full chat history on every request. Show remaining allowance and upgrade path without blocking essential safety/support information.

Do not set public AI quotas or prices until provider cost, average conversation length, caching, abuse rates and support burden are measured. Each paid tier must have positive gross margin under a conservative high-usage scenario. Add an operator kill switch and provider-level spend alert.

## 8. Legal, compliance and trust boundaries

- Initial positioning: education, product support and factual explanation of published market data — not personalised investment advice, portfolio management, brokerage or custody.
- Avoid personal recommendations tailored to financial situation, goals or risk tolerance until qualified EU/NL legal review determines the regulatory perimeter, permissions and suitability requirements.
- Do not market the assistant as a financial adviser, fiduciary, guaranteed predictor or capital-protection guarantee.
- Explain that model output can be wrong or incomplete; display source freshness and encourage verification before consequential decisions.
- Provide human escalation for complaints, payment disputes, security concerns and cases requiring judgement.
- Review GDPR roles, lawful basis, privacy notice, data minimisation, retention, processor agreements, international transfers and data-subject workflows before public beta.
- Review data-provider licences and redistribution rights before exposing market data or AI-generated derivatives to paying customers.

## 9. Delivery phases and acceptance gates

**AIH-0 — Product contract (this document):** roles, tier matrix, security boundaries, architecture and economics recorded. No runtime changes.

**AIH-1 — Foundation:** define API contracts, account/tenant identity integration, assistant registry, provider adapter interface, entitlement schema, usage ledger, audit events, retention policy and mock-provider tests. No paid billing or external model calls in production.

**AIH-2 — Internal pilot:** connect one provider in a cost-capped internal environment; launch Crypto Tutor and Client Support against curated documents only. Add prompt-injection, privacy-isolation, hallucination, latency and cost tests.

**AIH-3 — Read-only Market Analyst:** integrate only validated portal endpoints; show citations, timestamps and freshness. Test stale, missing, conflicting and malformed data.

**AIH-4 — Closed beta and monetisation:** account portal, free quota, paid entitlements, billing-provider integration, transparent checkout/cancellation, refunds/support process and usage dashboards. Requires separate approval and legal/privacy review.

**AIH-5 — Expansion:** portfolio/risk and technical specialists, additional models, languages and voice only after safety, economics and support quality are demonstrated.

### Definition of done for public release

- Server-side entitlement and quota tests, including downgrade and expired-subscription cases.
- Cross-tenant data isolation and prompt-injection tests.
- No model/provider secrets exposed to clients or logs.
- Source-grounded answers with freshness/missing-data behaviour.
- Auditable usage and cost accounting with hard spend caps.
- Human handoff and complaint/security workflows.
- Privacy/retention/deletion, consumer billing and EU/NL legal reviews completed.
- No execution or transaction tools available to assistants.
- Closed-beta quality, retention and positive unit economics demonstrated.

## 10. Current implementation status

This is a **design-only module** as of 2026-12-19. No AI gateway, provider API integration, chatbot UI, user account entitlement system, subscription checkout, payment processor, AI usage ledger or customer-facing assistant has been implemented or deployed by this change. Existing API/DB and Railway services are not modified. The current Railway read-only market-data test is independent and remains untouched.


## 11. Customer identity and tenant-isolation prerequisite

The AI Hub architecture is not customer-ready until the portal has verified customer identity and server-side tenant authorization. The current admin Bearer token is administrative-only and must not be reused as customer authentication. The AI Hub's caller-supplied `principal_id` is not proof of identity.

See [AI Hub identity and tenant isolation design](AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md) for the proposed OIDC boundary, internal UUID users, tenant memberships, server-derived request context, scoped conversations/usage, privacy controls and cross-tenant acceptance tests. No public AI route should be enabled before these controls are implemented and reviewed.

The provider shortlist and privacy due-diligence gates are documented in [AI Hub identity-provider review](AI_HUB_IDENTITY_PROVIDER_REVIEW.md). No identity vendor is selected.
