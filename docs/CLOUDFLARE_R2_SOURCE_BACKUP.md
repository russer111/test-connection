# Cloudflare R2 off-site source backup

Status: workflow added to the repository's default branch; it is **not operational until the Cloudflare bucket and GitHub Actions secrets are configured and a manual run succeeds**.

## What is backed up

- Full Git bundle of all refs fetched by checkout, including the complete commit history of `foundation/modular-bot`.
- A manifest with the source ref, commit SHA and UTC backup time.
- Optional encrypted private configuration archive, fetched from the private R2 object `project/private-secrets.age`.
- The complete package is encrypted with age before upload. R2 receives only the encrypted recovery archive and its SHA-256 checksum; the plaintext Git bundle and manifest are never uploaded.

This is a source/configuration backup. It is not a live database backup and does not replace the PostgreSQL backup/restore runbook.

## Cloudflare setup

1. In Cloudflare, create a **private R2 bucket**, for example `thorchain-project-backups`. Do not enable public access or custom public domains.
2. Create an R2 API token scoped only to this bucket, with object read/write permissions. Do not use the global Cloudflare API key.
3. Keep the token secret. It is used by GitHub Actions only to upload and verify the backup objects.
4. Configure an R2 lifecycle rule for the backup prefix after choosing a retention period. A reasonable initial policy is 90 days; confirm the expected storage cost and retention needs before changing it.
5. Enable bucket object versioning if it is available for the selected R2 configuration. The dated backup paths are immutable and are never intentionally overwritten by the workflow.

## GitHub Actions secrets

In the repository settings, add these Actions secrets:

| Secret | Value |
|---|---|
| `R2_ACCOUNT_ID` | Cloudflare account ID |
| `R2_ACCESS_KEY_ID` | Access key from the bucket-scoped R2 token |
| `R2_SECRET_ACCESS_KEY` | Secret key from the same token |
| `R2_BUCKET` | Exact private bucket name |
| `AGE_RECIPIENT` | Public age recipient, beginning with `age1` |
| `PRIVATE_SECRETS_OBJECT` | Optional object key `project/private-secrets.age`; set only after uploading the encrypted private configuration archive |

Never put secret values in Git, issues, chat messages, workflow files or logs. The R2 token should have no account-wide permissions and no ability to change Cloudflare account settings.

## Encryption key and private configuration archive

Generate an age key pair on a trusted local computer:

```bash
age-keygen -o age-identity.txt
```

The command prints the public recipient. Put **only the public recipient** into GitHub Actions secret `AGE_RECIPIENT`. Keep `age-identity.txt` offline in at least two separately protected places. It is the recovery key; losing it makes encrypted backups unrecoverable. Do not upload the private identity to R2 or GitHub.

To back up passwords, API keys, bot tokens, private configuration files or wallet-related secrets, gather only the required files into a local temporary directory, archive and encrypt it:

```bash
tar -czf private-config.tar.gz -C /secure/path private-config
age --encrypt --recipient 'age1YOUR_PUBLIC_RECIPIENT' \
  --output private-secrets.age private-config.tar.gz
```

Upload **only** `private-secrets.age` to the private R2 object key `project/private-secrets.age`, then add GitHub Actions secret `PRIVATE_SECRETS_OBJECT=project/private-secrets.age`. The daily workflow will fetch this encrypted object, include it in the encrypted recovery package, and verify the uploaded archive. Never upload the plaintext archive. Securely remove temporary plaintext files after verifying the encrypted object. Keep the age private identity offline, separate from both GitHub and Cloudflare.

Do not send credentials or the private age identity to ChatGPT. Existing Railway variables and account credentials have not been accessed or copied by this workflow; they must be exported by the account owner into the encrypted local archive if they are intended to be recoverable.

## Schedule and verification

- The workflow lives on GitHub's default branch `main`, because GitHub scheduled workflows run from the default branch.
- It checks out `foundation/modular-bot` with full history.
- It runs daily at 02:35 UTC and can also be started manually from Actions.
- It creates a unique dated path containing the timestamp and source commit SHA.
- It verifies the local encrypted archive checksum, uploads only ciphertext, and runs `rclone check` against R2.
- A successful workflow run is the evidence of a verified upload. Until the first successful manual run, no Cloudflare backup should be considered present.

## Recovery

1. Download the dated encrypted `project-recovery.tar.gz.age` and its checksum from the private R2 bucket.
2. Verify it with `sha256sum -c project-recovery.tar.gz.age.sha256`.
3. Decrypt it using the offline age identity: `age --decrypt --identity age-identity.txt --output project-recovery.tar.gz project-recovery.tar.gz.age`.
4. Extract it into an isolated recovery directory and verify the Git bundle: `git bundle verify project.bundle`.
5. Clone from the bundle: `git clone project.bundle recovered-project`. Check out the recorded source commit and inspect the manifest.
6. If the private secrets archive was included, decrypt it separately with the same offline identity and handle the restored files as sensitive data.
7. Restore any database separately using [the PostgreSQL disaster recovery runbook](DISASTER_RECOVERY_RUNBOOK.md). Do not point a restore at production during a drill.

Perform a real restore drill before treating this system as disaster-recovery ready.
