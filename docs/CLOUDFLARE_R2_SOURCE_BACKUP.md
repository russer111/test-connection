# Cloudflare R2 off-site source backup

Status: implementation is versioned; the Worker is **not deployed** and no R2 upload has been verified yet. Deployment requires the owner's Cloudflare account access.

## Design

The daily backup is driven by a **Cloudflare Worker Cron Trigger**, not by GitHub Actions. Cloudflare runs the schedule independently of GitHub Actions. The Worker reads the public repository's latest commit and source archive, then writes a dated snapshot into a private R2 bucket. If GitHub is unavailable at the scheduled moment, that run fails visibly and earlier R2 snapshots remain intact; it cannot fetch newer source until GitHub recovers.

The Worker:
- Reads the latest commit on `foundation/modular-bot` from the public GitHub repository.
- Downloads the source snapshot at that exact commit SHA.
- Computes a SHA-256 checksum and writes the archive plus a JSON manifest to a unique, dated R2 prefix.
- Copies the optional `project/private-secrets.age` object into that same dated prefix **as encrypted ciphertext only**.
- Does not expose an HTTP endpoint, decrypt secrets, or hold any Cloudflare API key.
- Logs the commit SHA, object paths and whether the encrypted private archive was included; it never logs credentials.

The Worker source snapshot is a daily source recovery point; it does not contain Git history. The separate GitHub Actions workflow `.github/workflows/cloudflare-r2-backup.yml` creates a full-history Git bundle and uploads an age-encrypted package. That workflow is a supplementary path and requires its own Actions secrets.

## Cloudflare setup

1. In Cloudflare, create a **private R2 bucket** named `thorchain-project-backups`. Do not enable public access or custom public domains.
2. Create a Cloudflare Worker named `thorchain-source-backup` and deploy this repository's `wrangler.source-backup.toml` configuration. The config binds the private bucket and schedules the Worker daily at **02:35 UTC**.
3. The simplest deployment path from a trusted computer is:
   ```bash
   npx wrangler@4 login
   npx wrangler@4 deploy --config wrangler.source-backup.toml
   ```
   Select the correct Cloudflare account when prompted. The R2 bucket must exist before deployment.
4. Confirm the Worker has the `BACKUP_BUCKET` R2 binding and Cron Trigger `35 2 * * *`. Cron schedules use UTC.
5. Configure an R2 lifecycle rule for prefix `project/source/daily/` with the chosen retention period. Suggested starting point: 90 days. The un-dated source object `project/private-secrets.age` is not covered by this prefix rule.
6. Keep the bucket private. The Worker uses an internal R2 binding, so it does not need an S3 API key or account-wide Cloudflare token.

## Private credentials and configuration

Passwords, API keys, bot tokens, private configuration files and wallet-related secrets must **never** be committed in plaintext or pasted into chat.

Generate an age key pair on a trusted local computer:

```bash
age-keygen -o age-identity.txt
```

Keep `age-identity.txt` offline in at least two separately protected places. This private identity is the recovery key; losing it makes encrypted secret backups unrecoverable. Do not upload it to GitHub or Cloudflare.

Gather the intended private files into a local temporary directory, archive them and encrypt the archive with the public recipient printed by `age-keygen`:

```bash
tar -czf private-config.tar.gz -C /secure/path private-config
age --encrypt --recipient 'age1YOUR_PUBLIC_RECIPIENT' \
  --output private-secrets.age private-config.tar.gz
```

Upload **only** `private-secrets.age` to the private R2 object key `project/private-secrets.age`. The Worker copies that encrypted file into every daily snapshot. It validates the age file header but never decrypts it. Keep the original encrypted object in R2 and securely remove temporary plaintext files after verifying the upload.

The optional GitHub Actions full-history workflow can also include this object when configured with its R2 and age Actions secrets. Do not put actual passwords, the age private identity, or plaintext configuration into GitHub Actions secrets. Existing Railway variables and account credentials have not been accessed or copied; the account owner must export the intended values into the local encrypted archive.

## GitHub Actions full-history backup (supplementary)

The separate workflow on the repository default branch checks out `foundation/modular-bot` with full history, creates and verifies a Git bundle, encrypts the recovery package with age, uploads only ciphertext and a checksum to R2, then verifies the remote objects.

Configure these GitHub Actions secrets if this additional full-history path is wanted:

- `R2_ACCOUNT_ID`
- `R2_ACCESS_KEY_ID`
- `R2_SECRET_ACCESS_KEY`
- `R2_BUCKET` (use `thorchain-project-backups`)
- `AGE_RECIPIENT` (public recipient only)
- `PRIVATE_SECRETS_OBJECT` = `project/private-secrets.age` (optional)

Create an R2 API token scoped to this one bucket with Object Read & Write permissions. Do not use the global Cloudflare API key. Keep the token out of the repository and chat.

## Restore

For a daily source snapshot:
1. Download `source.tar.gz` and `manifest.json` from the same dated prefix in the private R2 bucket.
2. Compare the archive's SHA-256 against `sourceArchiveSha256` in the manifest.
3. Extract the archive into an isolated recovery directory. The manifest identifies the exact source commit SHA.
4. If `private-secrets.age` exists in that prefix, decrypt it separately using the offline age identity and handle the restored files as sensitive data.
5. Restore database state separately using [the PostgreSQL disaster recovery runbook](DISASTER_RECOVERY_RUNBOOK.md).

For a full-history Git bundle, use the encrypted recovery package created by the supplementary GitHub Actions workflow, verify its SHA-256, decrypt it with the offline age identity, and run `git bundle verify project.bundle` before cloning.

Perform an isolated restore drill before treating this system as disaster-recovery ready.

## Cost and retention

Cloudflare R2 Standard currently includes 10 GB-month storage, 1 million Class A operations and 10 million Class B operations per month; internet egress is free. Storage beyond the free tier is billed per GB-month. New pay-as-you-go subscriptions from 2027-01-01 are listed at $0.0185/GB-month for Standard storage. Keep lifecycle retention bounded and review actual bucket usage before extending it.
