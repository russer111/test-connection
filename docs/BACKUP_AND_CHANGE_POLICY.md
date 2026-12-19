# Project Change Preservation and Backup Policy

Status: Cloudflare R2 backup workflow is versioned on the default branch; it is pending bucket credentials, encryption recipient, initial encrypted secrets archive and a successful manual upload/restore verification.

## 1. Primary source of truth

- Repository: `russer111/test-connection`
- Working branch: `foundation/modular-bot`
- Every project change must be committed to this repository.
- This includes source code, tests, architecture, research, deployment manifests, operational runbooks, and configuration templates.
- After each write, verify the resulting commit and read back the changed file when practical.
- Do not overwrite or delete existing project work without inspecting the current version first.
- Keep meaningful, incremental commits; do not accumulate large uncommitted batches.

## 2. Independent second copy

A second copy must be maintained outside the primary GitHub repository and preferably outside the GitHub provider/account.

Preferred target: a private GitLab repository used as a mirror of the project Git repository. The mirror should preserve branches, tags, and commit history.

Additional recovery copy: a scheduled GitHub Actions workflow on the default branch creates a full-history Git bundle from `foundation/modular-bot`, encrypts the recovery package with age, and uploads only ciphertext plus SHA-256 checksum to a private Cloudflare R2 bucket. An optional age-encrypted private configuration archive can be pulled from a separate R2 object and included in each daily recovery package. Database backups remain a separate backup stream.

**Current status:** workflow code is present, but Cloudflare credentials and the encryption recipient have not been configured; no successful R2 upload or restore has been verified yet. Do not claim that a second copy exists until a successful manual run and isolated restore test have completed.

## 3. Backup cadence and verification

- Mirror after each meaningful milestone or at least daily while active development is ongoing.
- Create a dated encrypted full repository archive at least weekly after the backup destination is configured.
- Keep multiple generations (suggested: 7 daily, 4 weekly, 6 monthly) where the storage provider permits.
- Verify backup completion by checking commit parity or archive checksum.
- Perform a restore test at least monthly and after changing the backup process.
- Alert if the mirror is behind the primary branch, a scheduled backup fails, or a restore check fails.

## 4. Security requirements

- Never commit seed phrases, private keys, wallet keystores, API secrets, Telegram bot tokens, passwords, production `.env` files, or personal data.
- Keep secrets in provider secret stores or a dedicated secret manager.
- Encrypt archives before uploading them to external storage.
- Restrict the mirror and backup bucket to private access; use least-privilege credentials.
- Do not grant backup automation permission to trade, sign transactions, or withdraw funds.
- Document key rotation and recovery access separately; do not place backup encryption passwords in the repository.

## 5. Automation design

After the external destination is authorized and connected:

1. A GitHub Actions workflow mirrors all branches and tags to the private external Git repository.
2. A daily scheduled job creates an encrypted full-history Git archive and uploads it to private Cloudflare R2; the workflow checks the uploaded objects against the local encrypted files.
3. The workflow reports success/failure; the dated R2 object path includes the source commit SHA and UTC timestamp.
4. A restore drill decrypts a downloaded archive with the offline age identity and verifies that the Git bundle can be cloned.
5. The deployment pipeline must never run from an unverified or incomplete backup.

## 6. Required release checklist

- [ ] Changes committed to the primary GitHub working branch.
- [ ] Commit and changed files verified.
- [ ] Tests executed; results recorded accurately.
- [ ] External mirror updated and commit parity checked.
- [ ] Encrypted archive created and checksum verified (when scheduled).
- [ ] No secrets or wallet credentials included.
- [ ] Deployment status and rollback point recorded.

## 7. Scope

This policy covers the complete software project and its documentation. Runtime market data, user settings, operational logs, and databases require their own retention, privacy, and restore policies. A Git mirror alone is not a backup of production database state.
