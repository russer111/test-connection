# THOR AI HUB — implementation notes (AIH-2)

## Scope and current state

AIH-1 introduced the provider-neutral orchestration core in `src/bot/ai_hub.py`.
AIH-2 adds a durable SQLAlchemy usage ledger in `src/bot/ai_hub_ledger.py`
and PostgreSQL migration `0024_ai_hub_usage_ledger`.

The durable ledger implements the existing `UsageLedger` protocol and supports
PostgreSQL and SQLite. It is not yet wired into a customer-facing route or a
production application lifecycle. No external model API, paid provider, public
customer authentication, portal UI, billing integration, or Railway runtime
was configured or deployed.

## What exists

- A typed catalogue for Crypto Tutor, Market Analyst, Client Support,
  Portfolio & Risk Explainer, and Technical Assistant, each with explicit
  assistant-specific system instructions and user-facing notices.
- Provider-neutral delivery of assistant instructions to the provider adapter.
- Explicit plan entitlements supplied by the caller; commercial prices and
  quotas are not hard-coded.
- An AI provider protocol and deterministic `MockAIProvider` that makes no
  network calls.
- A usage-ledger protocol, an in-memory implementation for tests/local
  development, and a durable SQLAlchemy implementation.
- Daily per-principal quota buckets with atomic conditional reservation,
  unique request idempotency, persistent request status and token settlement.
- Repeated identical settlement is idempotent; a conflicting token settlement
  is rejected.
- Failed or uncertain provider requests retain their quota reservation and
  idempotency key. This is intentionally conservative: an uncertain provider
  outcome must not silently refund usage.
- Capability allow-lists deny trade execution, wallet signing, withdrawals,
  and secret access.
- Migration `0024_ai_hub_usage_ledger` is registered with Alembic metadata.

## Important limitations and next gates

1. `principal_id` is an opaque caller-supplied identifier, not authentication.
   Do not expose this service through a route until customer identity,
   authorization, tenant isolation, and account lifecycle are implemented
   and reviewed.
2. The durable ledger is a foundation for quota accounting, not a complete
   billing system. Reconciliation, retention/deletion policy, operational
   monitoring, provider-cost settlement, and hard spend limits still need
   design and tests.
3. The SQLAlchemy ledger is not yet selected by a production service factory
   or wired to a customer-facing route. No frontend or payment/subscription
   integration is present.
4. No OpenAI or other provider adapter, API key, vector store, or external
   model call is configured. Tests use the mock provider.
5. The capability catalogue is a deny-by-default boundary, not a complete
   tool authorization framework. Future read tools must be separately
   reviewed and tenant-scoped. No model receives database credentials or
   direct database access.
6. Assistant instructions are a safety layer, not a substitute for provider
   controls, output validation, source grounding, human escalation, or legal
   review.
7. Portfolio explanations remain general risk education. Personalized crypto
   investment advice or portfolio management requires separate legal and
   compliance review before any such feature is designed or enabled.
8. No AI assistant can authorize or initiate a trade. Trading and wallet
   capabilities remain unavailable.

## Validation

Tests cover plan gating, per-principal daily limits, idempotency, provider
failure handling, output-token bounds, forbidden execution/wallet capabilities,
durable persistence, isolation between principals/dates, duplicate settlement,
failed-request reservation retention, and concurrent quota reservations.

CI #1178 (run ID `50500808373`, commit `da655e660ef027eea9ed234253c04673964d47bb`) completed successfully, validating the durable ledger and migration. After aligning the in-memory ledger with the durable fail-closed semantics, CI #1194 (run ID `50504504211`, commit `0c629a81d9b83965bdfc0da89ed1fa01a4d58523`) also completed successfully. The latest workflow passed SQLite/PostgreSQL tests, lint, shell and portal JavaScript checks, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke test, and full Compose build/smoke test.

The in-memory ledger now retains a failed/uncertain reservation and its idempotency key rather than removing it. Failed reservations count against the request quota, cannot be settled later, and cannot be reused with the same request ID; successful identical settlement remains idempotent. This matches the durable ledger's conservative behavior.

This is automated repository validation only. It does not prove a live provider integration, production customer isolation, billing correctness, long-running runtime reliability, or commercial readiness.
