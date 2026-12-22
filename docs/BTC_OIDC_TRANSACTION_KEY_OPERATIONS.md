# OIDC Transaction Encryption-Key Operations

Status: implementation guidance for the storage primitive; not a production deployment approval.

## Scope and security boundary

The OIDC transaction repository encrypts the PKCE verifier with AES-256-GCM. It stores only SHA-256 digests of state, nonce, and the browser-binding value. Each row records an encryption-key version so readers can select the correct decryption key.

Key material must be supplied by a deployment KMS or secret manager. It must not be stored in PostgreSQL, the source repository, an APK, CI logs, or ordinary application configuration files. Never log raw state, nonce, browser binding, PKCE verifier, session token, or encryption-key bytes.

This module is a storage primitive only. It does not implement OIDC discovery, provider trust, token exchange, ID-token/JWKS/signature validation, exact callback allowlisting, secure browser cookies, CSRF/Origin middleware, or an authenticated callback route. Do not mount or expose an administrative OIDC route until those boundaries are implemented and independently reviewed.

## Keyring configuration

Each key version is a stable, non-secret identifier (maximum 32 characters). Each AES key must be exactly 32 random bytes. Configure every running application instance with every key version that may still be needed to decrypt a live transaction, and configure exactly one current write version.

Illustrative shape only; values below are placeholders, not usable keys:

~~~python
BtcOidcLoginTransactionRepository(
    sessions,
    encryption_keys={
        "legacy-v1": old_key_from_secret_manager,
        "2026-12-a": new_key_from_secret_manager,
    },
    current_encryption_key_version="2026-12-a",
)
~~~

The compatibility argument encryption_key maps writes to legacy-v1. New deployments should use the versioned keyring interface. Do not reuse a version identifier for different key bytes.

Legacy rows retain the original v1 AES-GCM associated-data format. New non-legacy versions use the v2 format, which also authenticates the key-version identifier. An unavailable key version, malformed ciphertext, or failed authentication tag causes consumption to fail closed. The state is already atomically consumed before decryption, so the failed transaction cannot be replayed.

## Planned rotation procedure

1. **Prepare the new key.** Generate a cryptographically random 256-bit key inside the KMS/secret manager. Assign a never-before-used version identifier. Restrict read access to the application workload identity and a small operations group. Record key owner, creation time, purpose, and rotation ticket in the secret manager's audit trail; never record key bytes in the ticket.
2. **Deploy dual-read capability everywhere.** Add both old and new key versions to every application instance, but keep the old version as current. Confirm every instance has loaded the dual keyring before proceeding. This prevents a rolling deployment from leaving an instance unable to decrypt transactions created by another instance.
3. **Switch writes.** Change the current version to the new identifier. Confirm all instances now write the new version and that no old-version writer remains. Preserve the old key in the read keyring.
4. **Drain old transactions.** The repository's maximum transaction TTL is 10 minutes and the default cleanup retention is 1 hour after expiry/consumption. As a conservative minimum, wait at least 70 minutes after the last old-version writer is removed, plus the cleanup scheduling interval and deployment/drain margin. This is a minimum waiting period, not proof that no old ciphertext remains.
5. **Run bounded cleanup.** Invoke the repository cleanup operation repeatedly until each invocation deletes fewer rows than the configured batch size (or returns zero), and inspect the database to verify that no rows with the old key version remain. Cleanup is bounded to at most 1,000 rows per call. It selects expired rows or rows consumed before the retention cutoff; active, unexpired transactions and recently consumed rows are retained.
6. **Verify before retirement.** Query the count of rows for the old version and require zero. Also confirm there are no old-version writers, no pending callback workers that might still need the old key, and no restore/recovery procedure that expects it.
7. **Retire the old key.** Remove the old version from application keyrings only after the zero-row check and operational sign-off. Disable/deactivate the old key in the KMS according to the provider's recovery policy. Preserve only non-secret rotation metadata and audit evidence.
8. **Test recovery.** Rehearse restore in an isolated environment. A database backup containing ciphertext is not recoverable unless the corresponding key version is also available through the approved KMS recovery process. Do not put keys inside the database backup.

Example verification query (adjust schema/database role as required):

~~~sql
SELECT encryption_key_version, COUNT(*)
FROM btc_oidc_login_transactions
GROUP BY encryption_key_version
ORDER BY encryption_key_version;
~~~

Do not remove an old key based on elapsed time alone. The database row count and deployment inventory are the decisive checks.

## Cleanup operation and current limitation

The cleanup API is bounded and accepts a batch size from 1 to 1,000. Its default retention is one hour. It uses row locking with SKIP LOCKED where supported, so multiple workers can claim disjoint candidate rows without waiting on each other's locked rows.

**A periodic cleanup scheduler/worker is not wired by this change.** Until one is implemented, an operator or a separately controlled maintenance job must invoke cleanup. Do not assume expired rows are automatically removed. The operation must be monitored for errors and backlog, and should run with a narrowly scoped database identity.

## Release gates still open

Before production use, complete and test all of the following:

- A provider-specific issuer/client configuration and exact redirect-URI allowlist. HTTPS syntax validation alone is not an allowlist.
- Full Authorization Code + PKCE callback implementation with trusted issuer, audience, signature/algorithm, JWKS rotation, expiry, nonce, and state validation.
- Secure, HttpOnly, SameSite cookie policy, scoped path, short lifetime, Origin allowlisting, CSRF protection, and rate limiting at the HTTP boundary.
- A trusted adapter that alone supplies verified identity and assurance claims to the admin-session repository.
- A scheduled, observable cleanup worker with retry/backlog alerts and PostgreSQL operational testing.
- KMS access policy, key backup/recovery, rotation rehearsal, incident response, and independent security review.
- A full migration/restore rehearsal against the production-like PostgreSQL version.

The successful CI run is evidence for automated tests and smoke checks, not a production security certification. The admin OIDC boundary must remain closed until the release gates are satisfied.
