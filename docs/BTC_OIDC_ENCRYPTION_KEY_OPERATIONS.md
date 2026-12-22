# BTC Admin OIDC Encryption Key Operations

Status: operational design for the OIDC login-transaction storage primitive. This document does **not** authorize enabling OIDC routes or using BTC administration in production.

## Scope and protected data

The repository encrypts the short-lived PKCE verifier with AES-256-GCM. It stores only SHA-256 digests of OIDC `state`, `nonce`, and the browser-binding secret. Each encrypted verifier row records the immutable encryption-key version used to create its ciphertext.

The encryption key protects PKCE verifier confidentiality at rest. It is not an OIDC signing key, reviewer signing key, session-cookie secret, database password, or backup-encryption key. Keep those key domains separate.

## Key custody requirements

- Generate a cryptographically random 32-byte key using the deployment KMS/secret manager or an approved cryptographic provisioning process.
- Keep key material only in the deployment KMS/secret manager. Never place raw keys in Git, the database, APK, logs, chat, CI artifacts, Docker images, or ordinary configuration files.
- Give the runtime identity permission to read only the required key versions. Restrict key administration and audit key access separately from application operators.
- Use immutable, non-secret version labels (for example, `2026-12-a`). Never reuse a version label for different key material.
- Configure a versioned keyring with an explicit current version. The application rejects a versioned keyring without an explicit current version and rejects `legacy-v1` as a current write version.
- Keep `legacy-v1` only as a compatibility label for ciphertext created before versioned key metadata existed. It uses the original v1 AES-GCM associated-data format. New writes must use a new version label and the v2 associated-data format.
- Do not print keys or serialized keyring values during diagnostics. Log version labels and operation outcomes only.

## Runtime configuration contract

The repository constructor accepts a mapping of version labels to 32-byte keys and an explicit current version. The following is illustrative Python configuration; retrieve the byte values from the secret manager at runtime, not from source code:

```python
repository = BtcOidcLoginTransactionRepository(
    sessions,
    encryption_keys={
        "legacy-v1": legacy_key_from_secret_manager,
        "2026-12-a": current_key_from_secret_manager,
    },
    current_encryption_key_version="2026-12-a",
)
```

For a deployment with no legacy rows, the keyring may contain only the new version. The legacy one-key constructor remains solely for compatibility and writes the legacy format; do not use it for a new production deployment or a rotation.

The database migration adds `encryption_key_version` with `legacy-v1` as the default for pre-existing rows. Before removing any legacy key, establish that no retained row still requires it.

## Standard rotation procedure

1. **Prepare:** create a new random 32-byte key in the KMS/secret manager under a new immutable version label. Do not overwrite the old secret.
2. **Deploy dual-read:** grant the application read access to both old and new key versions. Deploy the keyring containing both keys, with the new version explicitly selected as current. New transactions now use the new key; existing transactions continue to decrypt with their recorded version.
3. **Verify:** confirm application startup, creation and consumption of a test login transaction, and that newly created rows record the new version. Confirm no key material appears in logs.
4. **Wait out old transactions:** the maximum transaction TTL is 10 minutes. Keep the old key available for at least the maximum TTL plus the configured cleanup retention. The default cleanup retention is 1 hour; therefore, do not consider retirement earlier than 70 minutes after the last old-version writer has been stopped. A longer operational margin is recommended.
5. **Clean and inspect:** run bounded cleanup repeatedly until it reports no further eligible rows. Query the remaining row counts by `encryption_key_version` using an approved read-only operational procedure. Confirm no unexpired or retained row references the old version. Do not infer this only from elapsed time.
6. **Retire:** remove the old key from the runtime keyring only after the row-count check is zero and all application instances are confirmed to use the new version. Revoke runtime read access to the old secret. Preserve KMS audit records according to the security retention policy.
7. **Record:** document the rotation window, version labels (not key values), approver, deployment identifiers, cleanup result, remaining-row check, and any exceptions in the restricted security change log.

Never delete an old key immediately after changing the current version. A row encrypted under that key becomes undecryptable if it is consumed before cleanup.

## Rollback

If the new key causes errors, first stop new login-transaction creation or disable the affected login flow at the trusted application boundary. Do not silently change the current version back and assume the database is homogeneous: rows created during the new-key window still require the new key.

A rollback deployment must retain every key version referenced by retained rows. If reverting new writes to the prior key is approved, configure that prior version explicitly as current while keeping the new version available for decryption. Re-verify transaction consumption and row-version counts before retiring either key. Never rewrite ciphertext or relabel rows to make them appear encrypted under another key.

## Loss, compromise, and recovery

- **Key unavailable:** consumption fails closed after atomically burning the matching transaction. The user must start a fresh login; do not restore replayability or reset `consumed_at` to bypass the failure.
- **Key suspected compromised:** restrict/revoke the affected key's access, stop the login flow if needed, provision a replacement, rotate using the dual-read process, and investigate KMS access logs. Assess whether any retained ciphertext could have been accessed.
- **Database restore:** restore the matching KMS key versions and permissions before enabling transaction consumption. Database backups alone are insufficient to recover encrypted PKCE verifier rows.
- **KMS outage:** fail closed; do not fall back to plaintext, a hard-coded key, or a key stored in the database.
- **Backup separation:** database backup encryption keys and OIDC data-encryption keys must be independent. Test restoration of secret-manager access through the organization's controlled recovery procedure.

## Cleanup policy

The cleanup method deletes at most 1,000 rows per call (default 100), using row locking with `SKIP LOCKED` where supported. It selects rows whose expiry or consumption time is older than the configured retention cutoff. The default retention is one hour; allowed retention is 0–30 days. Production scheduling should use the default or a longer retention, small bounded batches, monitoring, and a maintenance identity with only the required database permissions.

Cleanup is storage maintenance, not a substitute for key lifecycle checks. A zero deletion count means no eligible rows were found in that batch; it does not prove that no row uses an old key unless all eligible batches have been processed and the remaining version counts have been inspected.

**Current wiring limitation:** the cleanup method exists, but this change does not install a periodic scheduler or background worker. Until a separately reviewed maintenance worker is implemented, cleanup must be invoked explicitly by an operator or controlled maintenance job. Do not assume expired rows are automatically removed; monitor invocation results and backlog.

## Security boundaries and release blockers

The transaction repository validates HTTPS URI syntax but does **not** enforce a provider-specific exact redirect-URI allowlist. That allowlist must be enforced by the trusted OIDC provider adapter before any transaction is created or used. This repository also does not perform OIDC discovery, token exchange, JWT/JWKS/signature/issuer/audience validation, browser-cookie handling, rate limiting, or session authentication.

Do not mount or expose OIDC routes until those controls, provider assurance mapping, secure cookie/CSRF handling, dedicated admin-session middleware, PostgreSQL integration tests, and an independent security review are complete. No production key, reviewer credential, or real administrator identity is provisioned by this document.
