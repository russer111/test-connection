# AI server-only provider security and integration research — 2026-12-23

**Decision:** all orchestration, provider credentials, policy enforcement, task preparation, result validation and audit records remain on owner-controlled server infrastructure. No external model receives direct access to project systems.

**Status:** research/design only. This document does not authorize provider account creation, API-key activation, paid usage, deployment, or production integration.

## 1. Non-negotiable data boundary

Calling a hosted model necessarily sends the request payload to that provider. Hosting the orchestrator on our server does not make the provider blind to the prompt. Therefore:

- Confidential source code, complete strategy logic, wallet/account information, exchange credentials, API keys, passwords, private keys, seed phrases, production database contents, private customer data and non-public trading records are never sent to hosted models.
- Hosted providers receive only explicitly approved, minimum-necessary, sanitised task descriptions, synthetic examples, public information or small non-sensitive excerpts.
- Redaction alone is not enough: use an allow-list of fields and data classes permitted for each task. Reject the task if safe minimisation cannot preserve its purpose.
- A task that genuinely requires confidential context must use a self-hosted model inside infrastructure under our control, or be completed internally without an external model.
- Provider terms, jurisdiction, sub-processors, region, retention, training use, abuse monitoring, deletion, incident notice and commercial-use rights must be reviewed before a provider is approved.
- Never describe a provider as having zero retention unless the exact account/workspace, model, endpoint, region and request features are confirmed eligible and configured for it.

## 2. Provider privacy findings from official documentation

The following are policy facts to verify again at onboarding. They are not blanket guarantees and can vary by endpoint, region, contract, model and account tier.

| Provider / route | Officially documented position | Project decision |
|---|---|---|
| OpenAI API | API data is not used for training by default unless the customer opts in. Abuse-monitoring logs may contain content and are retained up to 30 days by default. ZDR/Modified Abuse Monitoring requires approval; some endpoints/features retain application state and are not ZDR eligible. | Potential approved provider for sanitised tasks only; use stateless endpoints where appropriate; do not assume ZDR. |
| Anthropic Claude API | Separate data-retention arrangements exist, including legacy ZDR, HIPAA readiness and Enterprise Frontier Safeguards ZDR. Coverage depends on features and eligibility; standard commercial retention rules apply outside those arrangements. | Do not assume ZDR or free API access. Verify exact endpoint and contract before use. |
| Google Gemini API / Vertex AI | Google documents specific conditions for ZDR. Interactions API must explicitly set `store=false`; some abuse-monitoring logging may apply, and some features (for example Maps grounding) cannot meet ZDR. | Potential candidate for sanitised tasks; explicitly disable storage where supported and check endpoint-specific logging. |
| Alibaba Cloud Model Studio / Qwen | Standard inference prompts/responses may be retained up to 30 days. ZDR is an enterprise capability requiring eligibility/application, applies only to covered models and paths; some agent/application, RAG and batch features are excluded. Certain content-safety records may be retained under separate rules. | Promising candidate to evaluate, but no assumption that a free account has ZDR. Confirm region, model, workspace, feature and contract. |
| DeepSeek API | The Responses API and multi-turn chat are documented as stateless at the conversation-state level: the client supplies context each request. This does **not** by itself prove zero provider-side logging, zero retention or no human review. | Treat as non-ZDR until a separate current official retention statement and applicable terms establish otherwise. Use only sanitised/public tasks. |
| OpenRouter / other aggregators | Requests may be routed to downstream model providers; privacy and retention can depend on routing, provider and account settings. | Exclude from initial pilot to avoid adding an unnecessary data processor and ambiguous downstream handling. |

Official references:
- OpenAI data controls: https://developers.openai.com/api/docs/guides/your-data
- Anthropic API retention: https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
- Google Gemini ZDR: https://docs.cloud.google.com/gemini/platform/resources/zero-data-retention
- Alibaba Model Studio retention: https://www.alibabacloud.com/help/en/model-studio/data-retention-policy
- DeepSeek Responses API: https://api-docs.deepseek.com/api/create-response/
- DeepSeek multi-round API semantics: https://api-docs.deepseek.com/guides/multi_round_chat/

## 3. Recommended server-side architecture

Use a small internal Python service/module as the policy enforcement point. Keep it separate from the trading execution and risk-control paths.

1. **Task intake:** accept a bounded task type, task ID, approved data references and desired output schema. No arbitrary shell or tool instructions.
2. **Data-classification and allow-list:** classify every field (public, internal, confidential, secret). Hosted-provider requests accept only public and explicitly approved sanitised fields. Secret/confidential classes are rejected by default.
3. **Sanitisation:** deterministic field selection, token/identifier replacement, secret scanning and output-size limits. Preserve a mapping only in the private server store if a task genuinely needs later de-anonymisation.
4. **Provider policy registry:** exact provider, endpoint, model ID/version, region, approved data classes, retention terms, enabled capabilities, spend limit, rate limit and last policy-review date.
5. **Provider adapters:** one narrow adapter per approved provider. Keep credentials server-side in the deployment secret manager/environment. Do not send provider keys to models or clients.
6. **Outbound network policy:** TLS verification, explicit provider-host allow-list, timeouts, retry limits, request-size limits and egress monitoring. No arbitrary URLs supplied by a model.
7. **No model tools by default:** no function calling, browser, shell, database, GitHub, Railway or file-system tools in the first version. If later introduced, use separate narrowly scoped deterministic tools and explicit human approval.
8. **Response quarantine:** treat model output as untrusted data. Validate schema, length, encoding and references; escape rendered content; never execute returned code or commands automatically.
9. **Independent verification:** verify facts against primary sources; run code only in disposable isolated test environments with no secrets/network privileges; require tests, review and CI.
10. **Audit and cost ledger:** record task ID, provider/model/version, prompt-template version, approved data classes, hashes of sanitised request/response, timestamps, latency, token usage, estimated cost, errors, reviewer result and final decision. Avoid retaining raw sensitive prompts or secrets in logs.
11. **Fail-closed controls:** provider outage, policy expiry, unknown model ID, missing retention evidence, budget exhaustion, suspicious output or sanitisation failure means no request or no acceptance.
12. **Human authority:** no model may merge code, deploy, alter production configuration, change risk limits, enable live trading, sign transactions or place orders.

## 4. Gateway choice

**Initial recommendation: a minimal first-party Python router with direct provider adapters**, rather than putting an aggregator or a large proxy in the critical path immediately. This keeps the data path and policy checks understandable and reduces third-party processors.

LiteLLM Proxy is a possible later candidate because its documentation describes virtual keys, spend/model access controls and guardrail integrations for prompt-injection detection and PII masking. However, it is third-party code and must undergo the project's mandatory source/dependency/license/security/performance audit before adoption. Its guardrails are defence-in-depth, not proof that sensitive information cannot escape.

References:
- LiteLLM virtual keys: https://docs.litellm.ai/docs/proxy/virtual_keys
- LiteLLM guardrails: https://docs.litellm.ai/docs/proxy/guardrails/quick_start
- OWASP LLM Top 10: https://owasp.org/projects/top-10-for-large-language-model-applications

## 5. Initial pilot — no confidential data

The first evaluation should use synthetic or public tasks only:
- Compare DeepSeek, Qwen/Alibaba Model Studio and Gemini on the same research, Russian-language reasoning, code-review and test-design prompts.
- Add Claude or another provider only after API availability, terms, privacy, region and budget have been verified.
- Do not assume that a free website account provides free API calls. Chat subscriptions, API billing and free API quotas are separate products and must be checked independently.
- Start with manual, capped tests. No recurring calls, background agents, auto-refills or paid spend until the user explicitly approves the exact provider, budget and cap.
- Record exact model identifiers; do not use mutable aliases without recording the resolved model/version where the provider exposes it.

## 6. Implementation gates

- **Gate 0 — current research:** complete the provider/region/retention/licence/billing matrix. No API keys required.
- **Gate 1 — account and policy verification:** user creates accounts if desired; review official terms and console settings. Do not send project data.
- **Gate 2 — sanitised manual benchmark:** user-approved public/synthetic prompts; record output, model version, latency, quotas and quality.
- **Gate 3 — isolated server prototype:** only after the core BTC Paper Observer integrity and relevant storage/reliability gates are accepted; direct read-only API calls, one provider at a time, no secrets, no project-system tools, strict spend cap and tests.
- **Gate 4 — controlled expansion:** add providers only when measured quality benefit justifies cost, privacy exposure and operational complexity.

This direction remains separate from customer-facing AIH, which remains paused. It does not change the core trading-engine priority or authorise live trading.


## 7. API free-tier and billing findings

Free chat access, developer API access and API credits are separate products. The following are the currently documented starting conditions; account eligibility and quotas must be checked in the actual console before any key is activated.

| Provider | API access / free allowance | Safe next step |
|---|---|---|
| Google Gemini API via AI Studio | Google advertises a free API tier for selected models with lower rate limits. Availability is not universal: Google forum guidance says some new projects/accounts are marked ineligible and must enable billing for paid use. | Candidate for first low-volume benchmark if the account actually shows a free tier. Keep billing disabled; if it is unavailable, do not enable paid billing just to test. |
| Alibaba Cloud Model Studio / Qwen | New-user free quotas are currently documented for the Singapore region, generally per-model and time-limited (90 days). The free allowance can expire; after exhaustion, usage can switch to pay-as-you-go unless "Free Quota Only" is enabled. Some models had their new-user free quotas removed. | Strong first candidate if the desired model is eligible. Before generating any key, enable Free Quota Only and verify the exact model's remaining quota and expiry. |
| DeepSeek API | The official pricing page lists token-based paid API rates for DeepSeek-V4.1-Flash-1214 (deepseek-flash) and DeepSeek-V4-Pro-0813. A free chat account should not be treated as free API credit. | Keep as a low-cost paid candidate for a later explicitly capped test; no key or top-up yet. |
| Anthropic Claude API | Official pricing FAQ says no self-serve free API tier and no new-account API credits; prepaid credits are required (minimum purchase currently documented as USD 5). | Do not create/credit an API account for the initial free pilot. The consumer Claude web free tier is separate. |
| OpenAI API | API billing is separate from ChatGPT Free. Do not assume ChatGPT access includes API credits. | Keep on the candidate list; only evaluate after checking current platform billing and account controls. |

Official pricing / quota references:
- Google free AI tools and Gemini API free tier: https://cloud.google.com/use-cases/free-ai-tools
- Google account/project free-tier eligibility discussion: https://discuss.ai.google.dev/t/free-tier-unavailable-restricted-on-new-gemini-api-project-request-for-eligibility-review/215746
- Alibaba new-user free quota (updated 2026-12-21): https://www.alibabacloud.com/help/en/model-studio/new-free-quota
- Alibaba removed free quotas list (updated 2026-12-21): https://www.alibabacloud.com/help/en/model-studio/removed-free-quotas
- DeepSeek current API models and token pricing: https://api-docs.deepseek.com/quick_start/pricing/
- Anthropic API pricing FAQ: https://platform.claude.com/docs/en/about-claude/pricing
- OpenAI API data controls and separate retention settings: https://developers.openai.com/api/docs/guides/your-data

**Operational cost guardrails:** set a provider-level hard budget/credit cap where supported, a project-level daily and monthly budget, per-task token ceilings, request-rate limits, concurrency limits and an emergency disable switch. Do not rely on email budget alerts alone as a hard spending cap. Never enable automatic top-ups or leave a paid billing method unrestricted for the initial pilot.

**Current practical shortlist:** first inspect Google AI Studio and Alibaba Model Studio (Singapore) for actual free-tier eligibility and their data-use/retention terms. DeepSeek is a low-cost paid fallback, not a presumed free API. Claude API is excluded from the free pilot. No account or API key is required for the research stage.
