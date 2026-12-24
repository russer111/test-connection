# THORCHAIN BTC ACCUMULATOR — Chat Archive & Recovery

Last updated: 2026-12-24
Repository: https://github.com/russer111/test-connection
Working branch: `foundation/modular-bot`

## Purpose

This file is the durable recovery log for the project's ChatGPT discussions, decisions, requirements, and current working context. It is maintained alongside the source code.

**Important limitation:** GitHub does not automatically receive ChatGPT messages. The assistant must explicitly update and verify this file during each project-related turn. If a browser/network/power failure happens before a commit completes, the last committed version is the recovery point. This archive is not a substitute for ChatGPT's official data export.

## How to resume after a failure

1. Open this file from the GitHub branch above, or download the repository/archive.
2. Upload this Markdown file into a new ChatGPT conversation.
3. Say: "Продолжаем THORCHAIN BTC ACCUMULATOR. Восстанови контекст по этому архиву и проверь актуальное состояние GitHub."
4. The assistant should read the linked repository files and current branch state before making changes.
5. Continue from the latest verified commit; do not assume uncommitted work survived.

## Archive maintenance protocol

For every project-related user message and assistant response, append a dated entry containing:
- user's request (verbatim where available);
- assistant's response / work performed;
- decisions, constraints, and open questions;
- files changed, tests actually run, and results;
- commit SHA and verified GitHub URL.

After updating this file:
1. commit it to `foundation/modular-bot`;
2. fetch it back from GitHub and verify the saved content;
3. report the commit SHA and link to the user.

Never claim an update was saved unless the GitHub write and read-back both succeeded. If GitHub is unavailable, state that the update remains unsaved and retry when connectivity returns.

## Recovery snapshot — project context as of 2026-12-17

### Project identity and goal

Project: **THORCHAIN BTC ACCUMULATOR** — an Android-oriented crypto analytics/assistant platform with a web portal and Telegram notifications. The intended scope has expanded to include THORChain/BTC analytics, DEX liquidity-pool research and position monitoring, market/news intelligence, capital-risk monitoring, and a future public commercial portal.

The user expects the assistant to carry out concrete implementation work, preserve every substantial change in GitHub, verify saved changes, and later duplicate backups outside GitHub. Respond in Russian and be transparent about what is actually implemented and tested.

### GitHub

- Account: `russer111`
- Repository: `russer111/test-connection`
- Working branch: `foundation/modular-bot`
- Branch URL: https://github.com/russer111/test-connection/tree/foundation/modular-bot
- GitHub integration was previously tested for repository discovery, create/read/update/read-back.
- `CONNECTOR_TEST.md` remains in `main` as an integration test artifact.
- GitLab account/repository has not yet been supplied. No independent GitLab mirror is configured.
- The repository is public. Do not put secrets, private keys, seed phrases, credentials, personal data, or full private ChatGPT exports in it.

### Existing project scaffold

The branch contains a Python 3.11+ scaffold with:
- `src/bot/models.py`
- `src/bot/risk.py`
- `src/bot/paper.py`
- `src/bot/__main__.py`
- `src/bot/providers/thorchain.py`
- `tests/test_risk.py`
- `pyproject.toml`, `.env.example`, `config.example.yaml`
- documentation under `docs/`

The THORChain provider is read-only: Midgard pool data and THORNode swap quotes. It does not sign or broadcast transactions. Configuration defaults to paper mode with live trading disabled.

**Testing status:** no verified full `pytest` run, no verified live API integration test, no APK build, and no production deployment. Do not describe the project as a finished or production-tested trading application.

### Existing documentation and known commits

- Backup/change policy: `docs/BACKUP_AND_CHANGE_POLICY.md`
  - commit `fe281eeb64b5e2da7d482258ce79102fface6fad`
  - README link update: `270aa884e700b9f3d19e8934607b7fa37c486336`
- DEX liquidity research/management: `docs/LP_RESEARCH_AND_MANAGEMENT.md`
  - commit `adb57d7abafa83cfbc4995335be878be94481b40`
  - README link update: `7f0514dd8a9cbc180e54d70a87601824ef6603ec`
- Commercialisation strategy: `docs/COMMERCIALISATION_STRATEGY.md`
  - commit `c688d62dbf42436ebb541c33107277ad3168cb70`
  - README link update: `5c2bb144b773dd3d0ca407a2393d04181a008bce`
- Analytics / intelligence / capital protection document is reported as present: `docs/ANALYTICS_INTELLIGENCE_AND_CAPITAL_PROTECTION.md`. Verify its current existence/content on GitHub before relying on it.

### Product requirements captured so far

1. **Analytics and intelligence**
   - Build a knowledge base for THORChain, BTC, DeFi/DEX, LP mechanics, market structure and relevant macro context.
   - Preserve historical data, charting, historical pattern/event analysis, backtesting and walk-forward validation.
   - Continuously monitor multiple crypto news sources.
   - News feed in the portal and Telegram, with timestamps, source attribution, deduplication, credibility/confidence and impact scoring.
   - Risk engine should detect abnormal volatility, liquidity deterioration, spreads/slippage, depegs, exploits, chain halts, oracle failures, stale or conflicting data.
   - Provide alerts, pause recommendations and kill-switch mechanisms. No system can guarantee capital protection.

2. **DEX liquidity module**
   - Discover and compare pools using TVL, volume, fee generation, volume/TVL, organic fees vs incentives, liquidity depth, exit slippage, volatility and protocol/contract risks.
   - Estimate net LP economics against a hold benchmark, including impermanent/divergence loss, gas, rebalancing and exit costs.
   - Track positions and fees; start read-only and simulation-only.
   - Automation progression: OBSERVE → SIMULATE → APPROVAL_REQUIRED → EXECUTE → VERIFY / PAUSE. Initial release should implement only OBSERVE and SIMULATE.
   - No seed phrases or raw private keys in the app, database, Telegram or GitHub. No unlimited approvals by default.

3. **Capital safety**
   - Central deterministic risk gate, exposure limits, stale-data stops, protocol/token limits, slippage/gas caps, depeg and volatility breakers, pause and kill switch.
   - Live execution must remain disabled until separately authorised, bounded, audited and explicitly approved by the user.
   - The assistant must not imply guaranteed protection or make unverified performance claims.

4. **Hosting**
   - Portable Docker deployment; possible prototype path: Cloudflare Pages/Workers plus a suitable compute service.
   - Evaluate current provider quotas and terms before committing to a provider. Free tiers are not a dependable production foundation for capital-protection services.
   - Future production option discussed: a paid VPS such as Hetzner, with PostgreSQL, monitoring, HTTPS, secrets management and tested off-site backups.
   - No hosting environment has been deployed yet.

5. **Commercialisation**
   - Only after the product is built and all sections are tested: closed beta, public free tier, then paid Pro/Premium/VIP analytics and specialist assistants.
   - Potential advertising/sponsorship must be clearly labelled and must not affect risk scores, analytics rankings or editorial conclusions.
   - Potential B2B/API and report licensing later.
   - Pricing discussed only as unvalidated hypotheses: Pro €9–19/month, Premium €29–59/month, VIP €79–149/month.
   - Initial public product should be informational and non-custodial. Get qualified EU/Netherlands legal advice before offering personalised crypto recommendations or regulated services; disclaimers alone do not remove regulatory obligations.

6. **Backups**
   - User explicitly requires every substantial project change to be saved to GitHub and an additional independent copy to exist elsewhere.
   - GitHub branch copies alone are not an independent off-site backup.
   - Plan: private GitLab mirror plus encrypted archives in a separate cloud/storage account, retention generations, daily mirror verification, periodic restore tests.
   - GitLab setup is pending the user's account/repository link.

### User's latest request and assistant's response — 2026-12-17

**User:** "наверное сохраняй всею нашу переписку в отдельный файл на github,дополняй/обновляй его с каждым новым сообщением,если связь вдруг прекратится временно,то я скачав с github смогу развернуть диалог заново здесь,так?"

**Assistant's answer (summary):** Agreed to maintain a live GitHub conversation/recovery archive. Clarified that GitHub cannot automatically access ChatGPT history; the assistant must explicitly update the file during each project-related turn, and a sudden disconnect before commit means the latest committed version is the recovery point. Recommended downloading the Markdown file/repository and uploading it into a new ChatGPT conversation with a request to restore context.

### Current open tasks

- [ ] Create and maintain this archive file in GitHub.
- [ ] Verify the analytics/intelligence document exists and is current.
- [ ] Add a deployment/hosting strategy document if useful.
- [ ] Run the Python test suite and record actual results.
- [ ] Implement the actual Android app, portal, Telegram integration and data services; none should be represented as finished yet.
- [ ] User to provide GitLab repository/account link for independent mirror setup.
- [ ] Establish encrypted off-site archive storage and verify restoration.
- [ ] User should periodically export ChatGPT data using Settings → Data Controls → Export Data; this official export is the best source for a complete verbatim conversation history.

## Conversation log

### 2026-12-17 — Conversation archive proposal

**User:** "посоветуй,как нам с тобой надежно сохранить нашу переписку по нашей теме,чтоб всегда можно было тебе просмотрев весь предшествующий разговор вернуться к теме в случаях сбоев,глюков браузера,падения электропитания итд"

**Assistant:** Recommended three layers: official ChatGPT data export for full chat history; a project knowledge/recovery pack in GitHub; and independent backups (GitLab plus separate cloud/offline archive). Explained that ChatGPT memory is not a complete transcript.

**User:** "наверное сохраняй всею нашу переписку в отдельный файл на github,дополняй/обновляй его с каждым новым сообщением,если связь вдруг прекратится временно,то я скачав с github смогу развернуть диалог заново здесь,так?"

**Assistant:** Confirmed the live archive approach with the limitation that each update must be explicitly committed and verified; no automatic ChatGPT-to-GitHub sync is available.

**Assistant action:** Creating this recovery archive as the initial committed snapshot. Historical conversation details above are a structured summary from available project context, not a verbatim export of every prior chat message. Append verbatim messages when available going forward.

## Daily chronology review rule (added 2026-12-22)

At the beginning of each new project-work day, review the available ChatGPT conversation chronology for the previous 2–3 days before continuing implementation. Reconcile user decisions, architecture constraints, paused work, repository changes, CI evidence, open questions and the last verified stopping point. This review is performed when the user returns and work resumes; it is not a background task and must not be described as autonomous monitoring. Record material project decisions and verified changes in `docs/CHAT_TRANSCRIPT.md`, then read the updated file back from GitHub before reporting success.


## Latest verified recovery pointer — 2026-12-24

Daily status and chronology audit: `docs/PROJECT_STATUS_AUDIT_2026-12-24.md`.

Current canonical working branch: `foundation/modular-bot`; today's market-data work remains isolated in three unmerged branches: `feature/multi-venue-market-data-failover`, `feature/public-feed-soak-runner`, and `design/compact-l2-evidence-storage` (PR #36 is Draft). A 15-minute isolated Coinbase/Kraken BTC:USD public-feed soak passed, but no long-run soak, main-collector failover, or Paper Trading validation is complete. Live execution remains disabled; CEX are data-only, DEX execution is separate. AIH and AI Model Intelligence/Orchestration remain paused.

The 2026-12-24 GitLab backup verified only `foundation/modular-bot` and `feature/btc-paper-valuation-history`; today's three experimental branches were not included. Cloudflare R2 remains inactive and unverified. Consult the daily status audit before resuming work, then recheck live GitHub branch/CI state.
