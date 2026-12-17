# PostgreSQL Backup & Disaster Recovery Runbook

**Status:** scripts and procedure are versioned; no production backup has been run or restore drill passed yet.

## Security model

- Encrypt every database dump with age before it leaves the host.
- Store the age recipient public key in the backup job environment. Keep the private identity offline or in a separately protected secret manager; never commit it.
- Store the encrypted output on a separate provider/account using an rclone remote. GitHub is not a database backup.
- Keep production database credentials, age identity, rclone credentials and application secrets out of the repository and logs.
- The backup script requires an off-site remote and verifies the uploaded encrypted file with rclone check. It exits non-zero if upload or verification fails.
- Local retention is configurable. Configure remote retention/lifecycle in the storage provider after confirming legal and operational retention needs.

## Host prerequisites

Install and patch:
- PostgreSQL client tools matching the server major version (pg_dump, pg_restore).
- age.
- rclone, configured with a dedicated least-privilege remote that can write only to the backup destination.

Configure secrets through a protected service environment or secret manager:
- DATABASE_URL: PostgreSQL connection URI. Use URL-encoded credentials; script strips SQLAlchemy's +asyncpg or +psycopg driver suffix for libpq.
- AGE_RECIPIENT: public age recipient.
- OFFSITE_RCLONE_REMOTE: remote destination, for example backup:thorchain-db.
- Optional BACKUP_DIR and BACKUP_RETENTION_DAYS.

## Create a backup

Run from the repository root:

    bash scripts/backup_postgres.sh

The script:
1. Creates a PostgreSQL custom-format dump in a restricted-permission temporary file.
2. Checks that pg_restore --list can read the dump.
3. Encrypts it with age, atomically publishes the encrypted local file, and removes the plaintext temporary file.
4. Uploads the encrypted file off-site and verifies the remote copy.
5. Applies local retention only.

A successful command is necessary but not sufficient: monitor the resulting timestamp, size and remote object. Alert if the last verified backup exceeds the agreed interval.

## Restore drill

Never test restoration against the live production database. Create a separate empty PostgreSQL database in an isolated recovery environment. Download the encrypted backup from the off-site provider, then:

    BACKUP_FILE=/secure/path/portal-YYYYMMDDTHHMMSSZ.dump.age \
    AGE_IDENTITY_FILE=/secure/path/age-identity.txt \
    RESTORE_DATABASE_URL='postgresql://restore_user:...@restore-host:5432/portal_restore' \
    RESTORE_CONFIRMATION=RESTORE_TO_TARGET_DATABASE \
    bash scripts/restore_postgres.sh

The restore script uses --clean --if-exists; it modifies objects in the target database. The explicit confirmation variable is mandatory.

After restore:
- Verify Alembic reports the expected schema revision.
- Verify table names, row counts, earliest/latest timestamps and representative BTC/pool records.
- Run API tests against the restored database.
- Check that restored timestamps and source fields remain intact.
- Record restore duration and any missing data; update measured RPO/RTO.
- Destroy the isolated recovery environment securely after review.

## Recovery order

1. Provision a patched host and firewall/network rules.
2. Restore encrypted database backup to an isolated PostgreSQL instance.
3. Deploy the exact versioned application image/source and matching configuration.
4. Run Alembic status check; do not blindly downgrade a database.
5. Run readiness and application-level validation.
6. Reconnect external monitoring and notification channels.
7. Switch traffic only after operator approval and a documented integrity check.

## Current limitations

- These scripts have not yet been executed against a real hosted database or cloud remote.
- No RPO/RTO commitment is made until a measured restore drill is completed.
- The user has not yet supplied the independent GitLab repository or off-site storage account/remote. Configure these separately; do not place secrets in GitHub.
- A Docker named volume is persistence for container recreation, not an independent backup.

## CI verification evidence (2026-12-17)

GitHub Actions run 50070634559 completed successfully with the backup and restore step enabled. The test:
- used an ephemeral PostgreSQL 16 database and matching PostgreSQL 16 client tools;
- generated a temporary age keypair and encrypted the custom-format dump;
- uploaded the encrypted file to a local rclone filesystem destination and verified it with rclone check;
- restored the encrypted dump into a separate empty PostgreSQL database;
- verified that BTC candle rows were restored and that Alembic revision 0002_service_heartbeats was present.

This is a genuine end-to-end CI test of dump, encryption, copy verification and restore logic. The rclone destination was local to the ephemeral runner, not a real cloud/off-site account. A production-host backup and an isolated restore from a real remote provider remain mandatory before launch.