# Project Change Preservation and Backup Policy

Status (2026-12-24): GitLab is the configured independent private source mirror. The scheduled GitHub Actions backup completed successfully today and verified the remote SHAs for the two configured branches listed below. The workflow does not mirror every GitHub branch. Cloudflare R2 remains inactive: the full-history workflow is manual-only, and no R2 upload or restore has been verified.

## 1. Primary source of truth

- Repository: `russer111/test-connection`
- Working branch: `foundation/modular-bot`
- Every project change must be committed to this repository.
- This includes source code, tests, architecture, research, deployment manifests, operational runbooks, and configuration templates.
- After each write, verify the resulting commit and read back the changed file when practical.
- Do not overwrite or delete existing project work without inspecting the current version first.
- Keep meaningful, incremental commits; do not accumulate large uncommitted batches.

## 2. Independent second copy — GitLab

- Private GitLab project: `https://gitlab.com/russer111/thorchain-source-backup`
- Backup branch: `foundation/modular-bot`
- GitHub Actions workflow: `.github/workflows/gitlab-source-backup.yml` on GitHub `main`.
- Schedule: daily at 16:07 UTC (19:07 Moscow time); manual `workflow_dispatch` is also available.
- The workflow checks out the source branch with full Git history, pushes that branch and all tags to GitLab, then verifies that the remote branch SHA equals the checked-out source HEAD.
- Authentication uses GitHub Actions secrets `GITLAB_BACKUP_USERNAME` and `GITLAB_BACKUP_TOKEN`; credentials are not stored in the repository.
- The GitLab project is private. The backup workflow currently mirrors the working branch and tags, not every branch in the GitHub repository.

**Verified status (2026-12-20):**
- Manual GitLab backup workflow run #1 completed successfully.
- Scheduled GitLab backup workflow run #2 completed successfully.
- Run #2 log explicitly verified GitLab branch SHA `961aa9a26bd1506da981bd2171475732ff203ca9`.
- Android MGit cloned the repository, switched from `main` to the remote backup branch, created a local `foundation/modular-bot` branch, displayed the project folders, and showed the expected commit in Git history.
- The user confirmed the project folders and commit history are visible locally. This is a source-and-history restore check, not a database, secrets, or deployed-runtime restore test.

## 3. Backup cadence and verification

- Daily GitLab source/history mirror at 16:07 UTC (19:07 Moscow time).
- Check the GitHub Actions run conclusion and the exact `GitLab backup verified for <branch>: <SHA>` log line for every configured branch.
- Confirm the GitLab project remains private and that each configured backup branch advances after source changes.
- Repeat an isolated clone/restore check periodically and after changing the backup process.
- The current workflow mirrors only `foundation/modular-bot` and `feature/btc-paper-valuation-history`, plus tags. It does not mirror all feature/experiment branches. On 2026-12-24, `feature/multi-venue-market-data-failover`, `feature/public-feed-soak-runner` and `design/compact-l2-evidence-storage` were not included in the successful daily run; add recovery-critical branches to `SOURCE_REFS` and verify their remote SHAs before treating them as independently backed up.
- A source mirror is not a database backup. Runtime market data, user settings, operational logs, test artifacts and databases require separate retention and restore procedures.

## 4. Security requirements

- Never commit seed phrases, private keys, wallet keystores, signing keys, API secrets, Telegram bot tokens, passwords, production `.env` files, or personal data in plaintext.
- Keep GitLab backup credentials only in GitHub Actions Secrets and revoke/rotate them if exposed.
- Do not place wallet seed phrases, private signing keys, or wallet keystores in the source mirror or cloud archives; keep those offline or in a hardware wallet.
- Keep the GitLab project private and grant only the minimum permissions required for backup and read-only restore.
- Do not grant backup automation permission to trade, sign transactions, or withdraw funds.
- The backup workflow must never contain literal access tokens or passwords.

## 5. Inactive alternative — Cloudflare R2

Cloudflare Worker and workflow source files remain in the repository as an optional future alternative. They have not been deployed or configured: no R2 bucket, Worker deployment, upload, or restore has been verified. Do not describe Cloudflare as an active backup destination and do not run its workflow unless the owner explicitly requests setup and approves any required account/billing steps.

## 6. Required release checklist

- [ ] Changes committed to the primary GitHub working branch.
- [ ] Commit and changed files verified.
- [ ] Tests executed; results recorded accurately.
- [ ] Scheduled GitLab backup completed successfully and remote SHA matches the source branch.
- [ ] GitLab project remains private; backup credentials remain in GitHub Actions Secrets only.
- [ ] Periodic isolated source restore check completed; no secrets or wallet signing material exposed.
- [ ] Deployment status and rollback point recorded separately.

## 7. Scope

This policy covers the software source repository and its Git history. It does not cover runtime market data, user settings, operational logs, databases, production credentials, or wallet signing material. Those require separate retention, privacy, and restore policies.


## 8. Latest verified GitLab run — 2026-12-24

GitHub Actions Daily GitLab source backup run #7 (ID `51627493081`) completed SUCCESS at 16:44 UTC; GitLab backup monitor run #5 also completed SUCCESS. The run verified:
- `foundation/modular-bot`: `759abf4992de35aa10ef935aba92b1c3cbc547ef`
- `feature/btc-paper-valuation-history`: `9b0ff3b3e84f2a6127c783ce0b7a7e46ab468ac7`

This confirms those two branches and tags only. It does not confirm backup of the three experimental market-data branches listed above. Cloudflare R2 remains unverified and inactive.
