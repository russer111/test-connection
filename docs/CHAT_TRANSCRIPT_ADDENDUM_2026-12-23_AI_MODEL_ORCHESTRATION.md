# Chat transcript addendum — 2026-12-23

This is a supplementary continuation record for the main portable transcript. It does not replace or rewrite `docs/CHAT_TRANSCRIPT.md`.

## User request

The user asked to research freely accessible AI models, including alternatives to DeepSeek and their latest versions. After receiving an initial comparison, the user asked to add this as a separate module/section/direction in the project and asked whether ChatGPT could itself use those models: write proper task prompts, delegate tasks, and supervise correct execution for the project's benefit.

## Agreed direction

Create a separate internal project direction named **AI Model Intelligence & Orchestration**. Its purpose is to research and benchmark current hosted and open-weight models; compare free access, API quotas, licences, privacy and commercial terms; prepare bounded model-specific prompts; delegate tasks only where a supported provider/API/interface is genuinely available; compare independent outputs; cross-check sources and code; and preserve a verifiable audit trail.

This is separate from the customer-facing THOR AI HUB (AIH), which remains paused. The direction is initially research/design only and does not change the current priority of BTC Paper Observer integrity hardening and market-data reliability/storage.

## Assistant capability and limits explained

ChatGPT can formulate task briefs, prompts and acceptance criteria; select candidate models; compare outputs supplied in the conversation; inspect supporting evidence; and coordinate supported connected tools. Actual delegation to an external model requires an available connector, provider API integration or a user-accessible interface. A public website is not automatically an authenticated session or API. A free chat tier does not automatically include free API access. The assistant must not claim a model was called unless an actual call and result are available.

For any future orchestration, require model/version identity, prompt version, inputs/data references, outputs, verification and cost/quota records. No model receives secrets, exchange credentials, wallet material, production database access, transaction signing, order placement, repository merge or deployment authority. Model consensus is not proof; independent source checks and deterministic tests/CI remain mandatory.

## Repository changes

On branch `feature/btc-paper-valuation-history`:
- Added `docs/AI_MODEL_INTELLIGENCE_AND_ORCHESTRATION.md`.
- Added deferred Phase 4.6 to `docs/ROADMAP.md`.
- Added the module to the planned modules and documentation index in `README.md`.
- This addendum records the discussion because the existing main transcript is very large and was not safely rewritten in this operation.

Commits:
- `a511cb137bb3827619680bf300e9316776485267` — new orchestration design document.
- `3e9573b458dbd8f1819dbb763d15dfa6e76f62f9` — roadmap entry.
- `e255b6f7d09e692a6452216d58817a325f78b12e` — README links and module summary.
- Addendum commit is returned by GitHub after creation and should be recorded in the next status update.

No external model was invoked, no provider account or paid API was activated, no AIH work was resumed, and no live trading or production integration was enabled.
