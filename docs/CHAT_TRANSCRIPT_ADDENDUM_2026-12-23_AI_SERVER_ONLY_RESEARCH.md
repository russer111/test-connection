# Chat transcript addendum — 2026-12-23 — server-only AI orchestration research

## User decision

The user selected a **server-only architecture** for managing external AI models. All provider credentials, task routing, data policy enforcement, logging and validation must stay on owner-controlled server infrastructure.

## Critical confidentiality clarification

A server-side orchestrator does not prevent an external hosted-model provider from receiving the prompt. Any information included in a cloud API request is disclosed to that provider for processing and may be subject to its retention, abuse-monitoring, regional and contractual rules. Therefore the project must not send confidential source code, strategy logic, credentials, wallet/account data, production records or private customer information to hosted models. Only allow-listed, sanitised, minimum-necessary public/synthetic material may be sent. Tasks requiring confidential context must use a self-hosted model on controlled infrastructure or remain internal.

## Research and architecture decisions

- Researched official provider documentation for OpenAI API data controls, Anthropic API retention, Google Gemini ZDR, Alibaba Model Studio retention/ZDR and DeepSeek API stateless conversation semantics.
- Confirmed that "stateless conversation API" is not equivalent to zero retention. Free web-chat accounts do not automatically provide free API usage or ZDR.
- Alibaba Model Studio standard inference retention is documented as up to 30 days; ZDR is an enterprise capability with eligibility, model/region and feature exclusions.
- Google Gemini ZDR requires endpoint-specific configuration; Interactions API requires `store=false`, and some abuse-monitoring or feature-specific storage can still apply.
- OpenAI API inputs are not used for training by default, but abuse-monitoring logs may retain content up to 30 days; ZDR requires approval and endpoint eligibility.
- Anthropic documents separate retention arrangements; exact account/endpoint eligibility must be verified before use.
- DeepSeek documents stateless API conversation semantics, but this alone does not establish zero provider-side retention.
- Initial architecture recommendation: minimal first-party Python router with narrow direct provider adapters; no aggregator in initial pilot; no model tools, shell, DB, GitHub, Railway or production permissions.
- LiteLLM Proxy remains a possible later candidate only after mandatory source/dependency/licence/security/performance audit.
- Initial model evaluation must use public or synthetic tasks only, with manual capped tests. No API key activation, paid spend, deployment or production integration was authorised.
- The internal AI orchestration direction remains separate from customer-facing AIH, which remains paused. Core BTC Paper Observer integrity and market-data/storage reliability retain implementation priority.

## Repository changes

On branch `feature/btc-paper-valuation-history`:
- Added `docs/AI_SERVER_ONLY_PROVIDER_SECURITY_RESEARCH_2026-12-23.md`.
- Updated `docs/AI_MODEL_INTELLIGENCE_AND_ORCHESTRATION.md` with the server-only decision and security boundary.
- Linked the research document from `README.md`.

Commits:
- `768cc96f4c028388f9149906b044f83d313112ff` — provider security research.
- `bc9cfb1b24ded904121b2e501fb2063824d58ded` — server-only orchestration security boundary.
- `ca4592fb67cba84a0bea65e866349b0dd66b011a` — README link.

No provider accounts were created, no API keys were generated or stored, no external model was invoked, no production service was changed, and no paid API usage was started.
