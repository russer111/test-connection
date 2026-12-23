# AI Model Intelligence & Orchestration

**Status:** deferred research and design direction. This document does not authorize implementation, paid API usage, provider account creation, or production integration.

## 1. Purpose

Establish a controlled, multi-model capability for research and engineering work across the platform. The objective is to improve decision quality, code quality, research coverage and error detection by using several independently evaluated models rather than trusting one model or one vendor.

This is a platform-level engineering and intelligence capability. It is distinct from THOR AI HUB (AIH), the customer-facing assistant module. AIH remains paused; this document does not resume it.

## 2. Scope

- Maintain a dated catalogue of current models and providers, including model/version identity, release date, access route, free-tier quotas, API availability, open-weight status, licence, commercial-use terms, data-retention/privacy terms, geographic restrictions and known limitations.
- Distinguish genuinely open-weight models from hosted services, free chat tiers, free API quotas and temporary promotional access.
- Compare models on representative project tasks: market-research synthesis, source criticism, Russian-language reasoning, Python design/review, test generation, security review, data-contract analysis and structured extraction.
- Design reusable task briefs and model-specific prompts with explicit context, allowed tools, output schema, acceptance criteria and prohibited actions.
- Delegate bounded tasks to independent models when an approved provider/API or user-accessible interface is available.
- Compare outputs, identify agreement and disagreement, request evidence, run adversarial review and record the final human/engineering decision.
- Track quality, latency, cost, quota consumption, failure rates, privacy constraints and model/version changes.

## 3. Orchestration workflow

1. **Task classification:** identify whether the task is research, coding, review, data analysis, documentation or another bounded task.
2. **Data minimisation:** prepare only the necessary context; remove secrets, credentials, personal data and unrelated proprietary information.
3. **Model selection:** choose providers based on measured task performance, current availability, cost, licence and privacy requirements—not popularity alone.
4. **Prompt contract:** specify objective, context, constraints, source requirements, output format, uncertainty reporting and acceptance tests.
5. **Independent execution:** where useful, send equivalent briefs to multiple models without exposing one model's answer to the others initially.
6. **Cross-examination:** compare claims, request primary sources, inspect disagreements and have a separate reviewer challenge the proposed result.
7. **Deterministic verification:** validate code with repository tests, linters, type checks, security tools and CI; validate factual research against primary and independent sources; validate quantitative work by reproducible calculations.
8. **Decision and audit:** the project workflow—not a model vote—decides whether to accept, revise or reject an output. Record model IDs, prompt-template versions, inputs/data references, outputs or hashes, reviewer findings, tests and decision rationale.

Model consensus is not proof. Correlated models, shared training data and common source dependencies can produce the same error. A model must identify uncertainty and distinguish sourced facts from inference.

## 4. Initial candidate providers and model families

The candidate catalogue may include DeepSeek, Alibaba Qwen, Google Gemini, Anthropic Claude, OpenAI models, Z.ai/GLM, Mistral, Hugging Face-hosted models and aggregators such as OpenRouter. This is a research shortlist, not a claim that every named model has a current free tier, open weights, an available API, or a particular latest version.

For every candidate, verify details from the provider's current official documentation before use. Record the exact model identifier and verification date. Free-tier limits, model availability, API terms and regional access can change without notice.

## 5. Prompt and task standards

Every delegated task should contain:
- a single clear objective and a bounded scope;
- the exact repository branch/commit or dataset version when relevant;
- relevant architecture and safety constraints;
- trusted source requirements and a requirement to cite source URLs or file paths;
- an explicit distinction between facts, assumptions, estimates and recommendations;
- required output schema and concise summary;
- acceptance criteria and tests that can falsify the result;
- a prohibition on inventing test results, citations, repository state or completed actions.

For code tasks, request a minimal patch proposal, threat/side-effect analysis, tests and rollback considerations. External model output is untrusted input and must be reviewed before it is applied.

## 6. Security and authority boundaries

- Never send API keys, exchange credentials, wallet secrets, seed phrases, private keys, passwords, signing material or production tokens to an external model.
- Do not provide models direct database credentials, production shell access, wallet access, transaction signing, order placement or withdrawal permissions.
- Do not allow a model to bypass the deterministic risk engine, data-quality gates, approval requirements or Paper Trading restrictions.
- Treat model-generated code, shell commands, links, citations and tool instructions as untrusted until independently checked.
- Keep provider calls server-side if later integrated; protect credentials in a secret manager/environment, enforce least privilege, rate limits, audit logging and data-retention controls.
- Review provider terms, privacy, training/retention policy, jurisdiction, commercial-use rights and open-source licence before sending project data or using outputs commercially.
- No autonomous production changes. A human-approved change must still pass repository review and CI.

## 7. Evaluation and acceptance

Use a versioned benchmark set with known-answer and adversarial cases. Score:
- factual correctness and source quality;
- ability to detect missing/conflicting evidence;
- reasoning consistency and calibrated uncertainty;
- code correctness, test quality and security findings;
- reproducibility and format compliance;
- latency, availability and cost/quota consumption;
- privacy, licensing and operational suitability.

Preserve failed tests and rejected outputs to avoid cherry-picking. Re-run the benchmark when model versions, prompts, providers or task types change. Do not rank models on one demonstration or a single aggregate score.

## 8. Staged delivery

**Stage A — research only:** build a dated provider/model catalogue; verify official free tiers, APIs, licences, privacy and regional access. No integration.

**Stage B — manual evaluation:** create a small benchmark of real but sanitised project tasks; test selected models manually; compare outputs and record evidence.

**Stage C — controlled delegation prototype:** only after the core engine and current storage/reliability gates are accepted, consider a read-only orchestration adapter with explicit provider allowlist, quotas, audit trail and no repository write or production access.

**Stage D — reviewed engineering assistance:** optionally allow model-generated patch proposals in isolated branches/workspaces. Require human review, automated tests and CI before any merge. No model may merge or deploy independently.

**Stage E — measured expansion:** add further providers or specialist workflows only when measured benefit exceeds cost, complexity and privacy risk.

## 9. Relationship to existing project priorities

The current BTC Paper Observer integrity hardening and market-data reliability/storage work remain the implementation priority. TMI, Whale Intelligence, DEX Scalping Lab and other deferred modules retain their existing gates. This AI orchestration direction is documentation/research only until the user explicitly reprioritises implementation after the core gates.

AIH remains paused and separate. The future orchestration capability is an internal research/engineering tool; it does not imply customer-facing AIH development.

## 10. Current capability boundary

ChatGPT can help formulate task briefs, prompts, evaluation rubrics, compare outputs that are made available in the conversation, inspect evidence and coordinate supported connected tools. Actual calls to external models require an available connector, provider API integration, or user-provided access/interface. Access to a public website does not guarantee an authenticated model session or an API. Free web-chat access does not automatically provide API access. No unattended background delegation is assumed.

The system must report which model was actually called, what input was sent, what result was received and what verification was performed. If a provider cannot be called from the available tools, the task must be described as a prepared prompt/manual test—not as delegated execution.

## 11. Server-only provider security decision

The user selected a server-only orchestration architecture. Provider credentials, task routing, data policy enforcement, logging and validation must remain on owner-controlled server infrastructure. The Android client must never contain provider API keys or call model providers directly.

Important boundary: a server-side gateway does not prevent a cloud provider from receiving the prompt. Hosted-model requests must contain only explicitly allow-listed, sanitised, minimum-necessary data. Confidential source code, strategies, secrets, wallet/account data, production records and private customer information must remain internal. If a task genuinely requires confidential context, use a self-hosted model on controlled infrastructure or do not delegate it externally.

The preferred initial design is a small first-party Python router with narrow provider adapters, direct provider endpoints, strict egress allow-lists, TLS verification, timeouts, rate/spend limits, secret-manager-backed credentials, response-schema validation and audit metadata. No model tools, shell, database, GitHub, Railway or production permissions are enabled in the first version. Model output remains untrusted and cannot execute commands or change the repository.

LiteLLM Proxy may be evaluated later for virtual keys, spend controls and guardrails, but it is third-party code and must pass the project's source, dependency, licence, security and performance audit before adoption. An aggregator such as OpenRouter is excluded from the initial pilot to avoid another data processor.

Provider-specific retention findings, eligibility caveats, the sanitisation boundary, staged integration gates and official documentation links are recorded in [AI server-only provider security research](AI_SERVER_ONLY_PROVIDER_SECURITY_RESEARCH_2026-12-23.md).
