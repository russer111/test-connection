# Commercialisation and Monetisation Strategy

Status: product strategy proposal; not a launched business, legal opinion, or validated pricing.

## 1. Product positioning

Build the portal first as a reliable crypto-market intelligence and risk-monitoring platform for its own operators. After the full system has been tested, security-reviewed, and operated reliably, consider opening it to external users.

Core value proposition:
- Consolidated crypto news and event monitoring with source links, timestamps, deduplication, and impact context.
- Market, protocol, on-chain, DEX liquidity, THORChain, and BTC analytics.
- Historical data, charting, backtesting, and clearly labelled scenario analysis.
- User-configurable alerts and risk dashboards.
- Specialist AI assistants that explain evidence, uncertainty, and risk rather than promise returns.

Never market the product as guaranteeing profits or preventing all losses.

## 2. Revenue model

Use a diversified model, introduced gradually:

1. Free tier: public news feed, delayed/basic market dashboards, limited historical views, introductory educational content. Purpose: audience acquisition and product discovery.
2. Pro subscription: expanded dashboards, longer history, custom alerts, selected specialist assistants, higher usage limits.
3. Premium subscription: full analytics modules, DEX/LP position analytics, advanced scenario tools, more assistant usage, export/report features.
4. VIP / professional tier: higher limits, custom dashboards, priority support, team features and advanced reporting. Do not imply bespoke regulated investment advice unless appropriately authorised.
5. Clearly labelled sponsorships and display advertising: only after traffic and retention justify it. Ads must not influence rankings, risk scores, or editorial analysis.
6. Disclosed affiliate partnerships: exchange, data, wallet, and infrastructure referrals only after compliance review; label commercial relationships and potential conflicts.
7. Later B2B/API licensing: data feeds, alert APIs, white-label dashboards, research reports, subject to data-provider licences.

Initial illustrative pricing hypotheses for market testing (not validated): Pro EUR 9-19/month; Premium EUR 29-59/month; VIP EUR 79-149/month. Test willingness to pay and churn before committing to published prices. Consider annual plans only after retention is demonstrated.

## 3. Product packaging

Feature gates should be server-side and subscription-aware:
- Entitlements per account and plan, not merely hidden UI controls.
- Usage quotas for AI calls, alert count, API calls, history depth, exports, and concurrent sessions.
- Trial period and transparent renewal/cancellation flow.
- Billing provider integration only after legal entity, tax, consumer-rights, privacy, and payment requirements are assessed.
- Graceful downgrade: preserve user data and settings when a subscription expires.

## 4. Trust and editorial independence

- News items retain publisher, original URL, publication time, ingestion time, and corrections where available.
- Clearly distinguish verified facts, publisher claims, model interpretation, and speculative scenarios.
- Show confidence, data freshness, missing data, and conflicting sources.
- Publish methodology for rankings, risk indicators, and backtests.
- Display sponsored content distinctly; never sell favourable ratings or suppress negative risk findings.
- Maintain audit logs for material changes to signals and methodology.
- Do not use fake performance histories, cherry-picked backtests, or guaranteed-return claims.

## 5. Regulatory and legal workstream

Before public launch, obtain qualified advice for the jurisdictions served (initially assess the EU/Netherlands). Product boundaries matter:
- General market information, education, charting, and non-personalised analytics may be treated differently from personalised recommendations.
- MiCA defines crypto-asset advice as personalised recommendations concerning transactions or use of crypto-asset services; crypto-asset advice and portfolio management can trigger authorisation and suitability obligations. Assess the actual functionality and user journey, not just disclaimers.
- If any service becomes a regulated crypto-asset service, do not launch that functionality until the required authorisation/partner structure is in place.
- Review financial promotions, advertising, affiliate disclosures, consumer protection, GDPR, cookies/consent, data retention, VAT, subscription cancellation, and third-party data licensing.
- Disclaimers do not cure a service that is regulated in substance.
- Keep the first public version informational and non-custodial; no custody, order routing, execution, or discretionary portfolio management.

## 6. Launch sequence and gates

### Gate 0 — Internal product
Complete core modules, test data pipelines, validate alert delivery, document limitations, and operate in read-only/paper mode.

### Gate 1 — Closed beta
Invite a small group. Measure uptime, data freshness, false positives, alert latency, usability, support burden, and willingness to pay. No real-money execution by the platform.

### Gate 2 — Public free launch
Publish transparent methodology, privacy/terms, risk disclosures, source attribution, and incident reporting. Add basic analytics and opt-in accounts.

### Gate 3 — Paid subscriptions
Only after stable operation and support readiness. Introduce feature entitlements, billing, invoices, cancellation, and subscription analytics.

### Gate 4 — Advertising and partnerships
Only once there is meaningful, retained traffic. Start with limited, clearly labelled placements. Separate advertising systems from analytical scoring and editorial decisions.

### Gate 5 — Professional/API offering
Only after reliability, data rights, security, service-level expectations, and legal review.

## 7. Metrics

Track:
- Monthly active users, returning users, and cohort retention.
- Free-to-paid conversion and trial conversion.
- Monthly recurring revenue, average revenue per paying user, churn, refunds, and payment failures.
- Infrastructure and data-provider cost per active user.
- AI inference cost per subscriber and per feature.
- Alert precision/false-positive rate, latency, data freshness, and uptime.
- Support response time and incident rate.
- Advertising viewability and revenue, without compromising user experience.

Do not scale paid acquisition until retention and unit economics are understood.

## 8. Architecture requirements to implement early

- User accounts, roles, plan entitlements, and feature flags.
- Billing abstraction so providers can be changed without rewriting the product.
- Usage metering and rate limits for API, alerts, and AI assistants.
- Admin console for plans, incidents, moderation, and support.
- Consent and privacy preference management.
- Ad/sponsorship slots isolated from analytical content.
- Audit trail for sponsored content, affiliate links, methodology changes, and user-facing signals.
- Tenant isolation and secure handling of personal data.
- Export/delete workflows and retention controls.
- Feature-level kill switches if a data source, model, or module becomes unreliable.

## 9. Non-negotiable principles

1. Reliability and user trust before monetisation.
2. No profit guarantees or misleading performance claims.
3. No paid influence over analytical conclusions.
4. No personalised crypto transaction recommendations or portfolio management until legal review confirms the operating model and any required authorisation.
5. No custody or execution in the initial public product.
6. User privacy and security are product features, not add-ons.
7. Pricing and feature limits must be transparent.

## 10. Decision

Adopt a freemium + subscription model as the primary future business hypothesis. Treat advertising, sponsorships, affiliates, and B2B/API licensing as secondary channels. Validate demand in a closed beta before spending on promotion or committing to a large hosting/data budget.

## 11. THOR AI HUB as a subscription feature

Introduce a distinct AI Hub area rather than hiding a generic chatbot inside every page. The assistant catalogue and feature gates are defined in [AI HUB architecture](AI_HUB_ARCHITECTURE.md).

- Free: core crypto education, basic product help and a small daily AI allowance.
- Pro: selected specialists, larger quota and explanations against validated current portal data.
- Premium: deeper research context, longer history, advanced reports and higher usage.
- VIP/Team: highest quotas, shared reports and priority support, subject to measured support costs.

Keep safety warnings, account security and essential support accessible to Free users. Sell additional capacity and workflow depth, never more favourable ratings or conclusions. Enforce entitlements and hard spend ceilings server-side. Do not publish AI limits/prices until real token costs, tool/search costs, abuse rates, retention and high-usage gross margins are measured.

The first release is not a regulated advisory product. Personalised crypto recommendations, portfolio management, custody, wallet signing and transaction execution remain outside scope pending specialist legal/security approval. This document does not implement account management, payments or AI runtime calls.
