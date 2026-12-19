# THOR AI HUB — implementation notes (AIH-1)

## Scope of this increment

AIH-1 adds a provider-neutral orchestration core in `src/bot/ai_hub.py`. It is not
connected to FastAPI routes, the portal UI, a customer identity provider, persistent
storage, billing, or any external model API. No Railway service or runtime configuration
is changed.

## What exists

- A typed catalogue for Crypto Tutor, Market Analyst, Client Support,
  Portfolio & Risk Explainer, and Technical Assistant, each with explicit
  assistant-specific system instructions and user-facing notices.
- Provider-neutral delivery of those instructions to the provider adapter; a
  regression test verifies that the selected assistant's policy reaches the provider.
- Explicit plan entitlements supplied by the caller. No subscription prices or
  commercial quotas are hard-coded; these remain subject to cost and margin testing.
- An AI provider protocol and deterministic `MockAIProvider` that makes no network calls.
- A usage-ledger protocol and atomic in-memory implementation for tests/local development.
- Per-principal daily request reservations, duplicate request-ID rejection, token
  accounting, and reservation release when the provider fails.
- Assistant capability allow-lists. Trade execution, wallet signing, withdrawals,
  and secret access are not granted to any assistant.
- Response notices describing educational, market-data, and support boundaries.

## Important limitations and next gates

1. `principal_id` is an opaque caller-supplied identifier, not authentication.
   Do not expose this service through a route until a real customer identity and
   tenant-isolation layer is implemented and reviewed.
2. The in-memory ledger is not durable, distributed, or suitable for billing.
   A later increment must add persistent idempotent reservations, tenant-scoped
   usage records, retention rules, reconciliation, and hard provider spend limits.
3. No customer-facing assistant route or frontend integration is added here.
4. No OpenAI or other provider adapter, API key, vector store, or external call is
   configured. The mock provider is the only provider used by tests.
5. The capability catalogue is a deny-by-default boundary, not a complete tool
   authorization framework. Future read tools must be separately reviewed and
   tenant-scoped. No model receives database credentials or direct database access.
6. Assistant instructions are a safety layer, not a substitute for provider-side
   controls, output validation, source grounding, human escalation, or legal review.
7. Portfolio explanations remain general risk education. Personalized crypto
   investment advice or portfolio management requires separate legal and compliance
   review before any such feature is designed or enabled.

## Validation

The new tests cover plan gating, daily request limits, idempotency, provider failure
release, output-token bounds, and forbidden execution/wallet capabilities. Full CI
must pass before this increment is considered complete.
