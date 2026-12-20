# Project Change Preservation and Backup Policy

Status: Cloudflare Worker source snapshots and the full-history backup workflow are versioned. They are **not active until the owner's Cloudflare bucket, Worker deployment and GitHub Actions secrets are configured and a real upload/restore is verified**.

## 1. Primary source of truth

- Repository: `russer111/test-connection`
- Working branch: `foundation/modular-bot`
- Every project change must be committed to this repository.
- This includes source code, tests, architecture, research, deployment manifests, operational runbooks, and configuration templates.
- After each write, verify the resulting commit and read back the changed file when practical.
- Do not overwrite or delete existing project work without inspecting the current version first.
- Keep meaningful, incremental commits; do not accumulate large uncommitted batches.

## 2. Independent second copy

A private Cloudflare R2 bucket is the planned off-site recovery target.

- A Cloudflare Worker Cron Trigger downloads a dated source snapshot from the public GitHub working branch and writes it to R2.
- The Worker runs independently of GitHub Actions and records the exact source commit SHA, archive SHA-256 and a manifest.
- If an age-encrypted private configuration object exists in R2, the Worker copies that ciphertext into the dated snapshot.
- A separate GitHub Actions workflow creates an encrypted full-history Git bundle and uploads it to the same R2 bucket as an additional recovery path.

**Current status:** code and configuration are versioned, but the Worker is not deployed, the R2 bucket is not connected, and no upload or restore drill has been verified. Do not claim an off-site backup exists until the first real R2 upload and isolated restore succeed.

## 3. Backup cadence and verification

- Daily source snapshot from Cloudflare Cron Trigger at 03:05 UTC.
- Full-history Git bundle is available as a supplementary manual workflow; enable a recurring schedule only after R2 credentials and the first manual run are verified.
- Keep dated daily snapshots for a bounded retention period (initial proposal: 90 days) using R2 lifecycle rules.
- Verify archive SHA-256 and commit SHA from the manifest.
- Perform an isolated restore test before launch, then at least monthly and after changing the backup process.
- Alert if the last verified snapshot exceeds the agreed interval or a scheduled run fails.

## 4. Security requirements

- Never commit seed phrases, private keys, wallet keystores, signing keys, API secrets, Telegram bot tokens, passwords, production `.env` files, or personal data in plaintext.
- Application passwords, API tokens, database connection strings and other recoverable configuration may be placed in a separate **age-encrypted** private archive.
- Store only the encrypted private archive in GitHub Actions Secrets and Cloudflare R2; never store the age private identity in either service.
- Keep the age private identity offline in at least two separately protected locations. It is required to decrypt the archive.
- Do not include wallet seed phrases, private signing keys or wallet keystores in the cloud archive; keep those offline or in a hardware wallet.
- Restrict R2 to private access. Any S3 API token must be scoped to the one backup bucket with Object Read & Write only.
- The Worker uses an R2 binding and does not need a Cloudflare account API token.
- Do not grant backup automation permission to trade, sign transactions, or withdraw funds.

## 5. Automation design

1. Cloudflare Cron Worker fetches the latest commit and public source archive from GitHub once daily.
2. Worker stores the archive, checksum metadata and manifest under a unique dated R2 key.
3. Worker copies the optional encrypted private configuration archive into the same dated prefix without decrypting it.
4. Supplementary GitHub Actions workflow can create a full-history Git bundle, encrypt it with age, upload only ciphertext, and verify the remote objects.
5. The deployment pipeline must never run from an unverified or incomplete backup.

## 6. Required release checklist

- [ ] Changes committed to the primary GitHub working branch.
- [ ] Commit and changed files verified.
- [ ] Tests executed; results recorded accurately.
- [ ] Daily Cloudflare source snapshot exists and its manifest matches the source commit.
- [ ] Encrypted private configuration archive is present in GitHub Actions Secrets and R2 (if configured).
- [ ] Age private identity is stored offline, not in GitHub or Cloudflare.
- [ ] Isolated restore drill completed; no secrets or wallet signing material exposed.
- [ ] Deployment status and rollback point recorded.

## 7. Scope

This policy covers the software project and its private application configuration. Runtime market data, user settings, operational logs, and databases require their own retention, privacy, and restore policies. A source snapshot or Git bundle is not a database backup.
