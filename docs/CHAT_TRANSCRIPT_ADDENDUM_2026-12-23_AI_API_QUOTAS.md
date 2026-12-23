# Chat transcript addendum — 2026-12-23 — AI API quotas and billing

## Additional official-documentation findings

- Google advertises a Gemini API free tier for selected models through AI Studio, but eligibility is not universal; some new projects/accounts may be marked ineligible. Do not enable billing merely to obtain access for this pilot.
- Alibaba Model Studio documents new-user free quotas for selected models in Singapore, usually per-model and valid for 90 days. The account may switch to pay-as-you-go after quota exhaustion unless "Free Quota Only" is enabled. Some models no longer grant free quota to new users.
- DeepSeek's current API pricing lists token-based paid rates for DeepSeek-V4.1-Flash-1214 and DeepSeek-V4-Pro-0813. A free consumer chat account is not API credit.
- Anthropic's official API pricing FAQ says Claude API has no self-serve free tier or new-account API credits; prepaid credits are required. The consumer Claude web free tier is separate.
- OpenAI API billing is separate from ChatGPT Free; no API credits are assumed.
- Practical first candidates for an eventual no-cost, sanitised pilot are Google AI Studio and Alibaba Model Studio Singapore, but only if the actual account console shows eligible free quotas and all relevant privacy/retention settings are verified.
- No API keys, billing methods, paid credits or accounts were created/activated. No external model was invoked.

## Repository update

Extended `docs/AI_SERVER_ONLY_PROVIDER_SECURITY_RESEARCH_2026-12-23.md` with a provider API/free-quota matrix, official links and hard spending guardrails.

Commit:
- `eefeb3747b47e73059a5ffbf079fabe69344919b` — API free quota and billing guardrails.

This remains documentation/research only. Core Observer and storage reliability work remain the implementation priority.
