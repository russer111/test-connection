# AI Hub identity-provider review (AUTH-1)

Date: 2026-12-19  
Status: comparative research only; no provider selected.

## Decision summary

**Do not select or integrate an identity provider yet.** WorkOS AuthKit is the strongest candidate for a controlled technical evaluation because its published feature set includes organizations, MFA and RBAC, and its free tier advertises up to one million monthly active users. However, the published pricing page is not enough to establish GDPR suitability or the actual total cost. Before selection, obtain and review the current DPA, subprocessor list, processing locations, international-transfer terms, retention/deletion commitments, breach-notification terms and support-access controls.

Supabase Auth is a credible alternative if the product deliberately adopts Supabase as a broader platform and accepts its paid plan and architecture implications. Auth0 is feature-rich but its published Essentials pricing is above the project's current infrastructure-cost ceiling. Clerk is deprioritized because its published security documentation says regional data residency/region selection is not offered.

This review does not authorize creating vendor accounts, sending customer data, purchasing a plan, adding infrastructure, changing the portal, or deploying anything.

## Comparison

| Provider | Relevant published capabilities / pricing | EU and architecture considerations | Preliminary view |
|---|---|---|---|
| WorkOS AuthKit | Passwords, passkeys, MFA, organizations, RBAC, SSO and audit-related features. Published pricing advertises the first 1 million monthly active users free; some enterprise capabilities and add-ons are separately priced. Python integration documentation is available. | EU data residency and the exact processing footprint were not verified in this review. A selectable EU region must not be assumed. Review DPA, subprocessors, transfer mechanism, support access, logs/telemetry, deletion and retention before any production decision. | Best candidate for a no-cost technical evaluation, subject to privacy/legal verification. |
| Supabase Auth | Auth is integrated with Supabase platform services. Published pricing lists 50,000 MAUs on Free; Pro starts at $25/month. | Supabase documents selectable EU project regions and states core project services are deployed in the selected region, but does not guarantee every category of data processing stays there. Account/billing, support, telemetry, some logs and CDN processing require separate review. Pro exceeds the current approximately €13/month infrastructure ceiling. A Supabase project/database would also introduce a second managed platform unless architecture is intentionally consolidated. | Stronger documented EU-region option for core project data, but cost and platform duplication make it a less suitable default today. |
| Auth0 | Free tier advertises up to 25,000 MAUs. Published Essentials pricing starts at $35/month and includes additional capabilities such as Pro MFA and organization RBAC compared with the free tier. | Verify the exact plan-level feature matrix, regional processing, DPA, subprocessors, retention and transfer terms. The published Essentials price alone exceeds the current infrastructure ceiling. | Technically credible, but likely too costly for the present stage. |
| Clerk | Free Hobby tier advertises up to 50,000 retained users; published Pro pricing starts at $20/month when billed annually. | Clerk's security documentation says regional data residency/region selection is not currently offered and describes US-hosted production infrastructure with global edge delivery and transfer safeguards. | Deprioritize while explicit EU processing-location control is an important requirement. |

## Source register (official vendor documentation)

- WorkOS AuthKit pricing: https://workos.com/pricing
- WorkOS AuthKit documentation: https://workos.com/docs/user-management
- WorkOS Python quickstart: https://workos.com/docs/user-management/quick-start
- WorkOS security / compliance information: https://workos.com/security
- Supabase pricing: https://supabase.com/pricing
- Supabase regional infrastructure: https://supabase.com/docs/guides/platform/going-into-prod#choosing-a-region
- Supabase data residency limitations: https://supabase.com/docs/guides/platform/data-residency
- Auth0 pricing: https://auth0.com/pricing
- Clerk pricing: https://clerk.com/pricing
- Clerk security and infrastructure: https://clerk.com/security

Pricing and vendor terms change. Re-check the current plan matrix and obtain written answers from each finalist before making a decision. Marketing pages are not a substitute for a signed DPA or legal review.

## Required due diligence before selection

1. Obtain the current DPA and complete subprocessor list; record each entity's role and processing location.
2. Confirm primary, backup, log, telemetry, support and disaster-recovery processing locations. Do not equate an EU project region with an EU-only processing guarantee.
3. Review GDPR Article 28 processor obligations, international-transfer safeguards, deletion/return, retention, audit rights and breach-notification commitments with qualified counsel.
4. Confirm MFA/passkey availability and enforcement, account recovery protections, session revocation, brute-force/bot controls and admin MFA.
5. Verify organization/tenant membership and RBAC semantics, including invitation, suspension, removal and ownership transfer.
6. Verify export/deletion APIs and the handling of identity records, logs, backups and provider-side retention.
7. Model total cost at 100, 1,000 and 10,000 active users, including add-ons, enterprise SSO, support and any required paid tier.
8. Test OIDC issuer/audience/signature validation, key rotation, outage behavior, account linking and stable external subject mapping in a disposable environment without customer data.
9. Preserve an abstraction around OIDC so the application maps external identities to internal UUIDs and can migrate providers without changing tenant ownership.

## Recommended next step

If the user approves a technical evaluation, run a local/disposable WorkOS AuthKit proof of concept with synthetic accounts only. Before that trial, obtain answers on EU processing and DPA terms. Do not create a vendor account or send data until explicitly approved.

## Project constraints retained

- The existing admin Bearer token remains separate from customer identity.
- Customer identity must resolve to an internal immutable user UUID; request-supplied user/tenant/role/plan values are never trusted.
- Tenant membership and authorization remain server-side.
- No customer-facing AI endpoint until tenant-scoped storage, privacy/retention controls and cross-tenant tests are implemented.
- No live trading, wallet signing, withdrawals or execution capabilities are exposed to AI.
- No vendor has been selected, purchased or integrated by this research.


## AUTH-2 implementation status (2026-12-19)

The first vendor-neutral schema foundation is now in the repository: internal users, external OIDC identities, tenants, memberships and a fail-closed membership resolver, with migration `0025_portal_identity_tenants`. CI #1227 passed all stages. This does not select WorkOS or another provider and does not add token verification, customer login or public routes. Provider selection remains gated on written privacy/security diligence and explicit approval.
