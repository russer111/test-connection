# BTC Security Role Registry Review — 2026-12-22

## Scope and evidence

Reviewed branch `feature/btc-paper-valuation-history` at commit `542a671c29d759c1018181c10e040ceb96889d34`, without modifying runtime code or mounting API routes.

GitHub Actions run `51051298876` completed successfully for that exact HEAD. The job completed all steps:
- SQLite and PostgreSQL test suite;
- Ruff lint;
- shell and portal JavaScript syntax checks;
- encrypted backup and isolated restore;
- Docker Compose and DEMO Compose validation;
- isolated DEMO and full-stack smoke tests.

Run: https://github.com/russer111/test-connection/actions/runs/51051298876

## Migration chain review

The inspected migration chain is linear:
- `0025_portal_identity_tenants` creates `portal_users` and `external_identities`;
- `0026_portal_sessions` creates tenant-bound `portal_sessions`;
- `0038_okx_spot_l2_observations`;
- `0039_btc_approval_registry`;
- `0040_btc_security_roles`, with `down_revision = "0039_btc_approval_registry"`.

Migration 0040 creates `btc_security_role_events` with foreign keys to `portal_users.id`, RESTRICT deletion, role/event checks, unique event ID and a principal/role/time index. `migrations/env.py` imports `bot.btc_security_storage` to register the model in shared metadata.

The source review confirms the intended model/migration shape. The successful CI run is evidence that the repository's configured migration/restore and SQLite/PostgreSQL test paths pass; it is not a substitute for a separately rehearsed production database upgrade.

## Findings and required gates

### 1. Role mutation is not yet authorization-safe

`BtcSecurityRoleRegistry.append_role_event()` currently documents that its caller must authenticate the actor and check `security_admin`, but it does not itself enforce that permission. The actor ID is an ordinary string parameter. This is acceptable only as an internal storage primitive; it must not be exposed through routes or called by an untrusted boundary.

**Gate:** before any API integration, introduce a service boundary that accepts only a server-resolved admin-session principal and verifies the actor's active `security_admin` role inside the same database transaction that locks the actor/target and appends the role event. Recheck the actor role after acquiring the relevant locks. Fail closed on missing, suspended, unknown, or tampered principals/role history. Keep direct storage access private to the service layer.

### 2. First-admin bootstrap remains intentionally absent

There is no first-user-wins or self-grant path. The first `security_admin` must be provisioned by a documented, controlled out-of-band ceremony with independent audit evidence. Do not add a bootstrap secret, production key, or privileged identity to the repository or ordinary environment configuration.

### 3. External identity and tenant sessions are separate concerns

`ExternalIdentity` uniquely maps the trusted pair `(issuer, subject)` to `PortalUser`. Existing `IdentityRepository` resolves a tenant principal and requires active tenant membership; this is not an appropriate prerequisite for global BTC security roles. Admin authentication must resolve an already-provisioned `PortalUser` by exact verified issuer/subject, without email matching, auto-linking, or auto-provisioning.

Existing `PortalSession` is tenant-bound. It must not be reused as a BTC admin session. A separate admin-session model and OIDC transaction lifecycle remain unimplemented.

### 4. Reviewer-key schema compatibility needs a deliberate migration

Migration 0039 currently stores reviewer-key `principal_id` as `String(120)` and does not foreign-key it to `portal_users`; migration 0040 stores security-role principal IDs as `String(36)` with a foreign key. Do not silently narrow or backfill existing reviewer-key records. Before binding reviewer keys to portal principals, audit all existing key/decision rows and define an explicit compatibility/backfill migration. Legacy key-row `roles` metadata must never grant effective permissions.

### 5. Concurrency and audit limitations

The registry locks actor/target PortalUser rows in sorted order and derives role state from the hash-chained event history. SQLite does not prove PostgreSQL row-lock behavior. Add PostgreSQL concurrency tests for role revoke versus privileged mutation, including actor-role revocation racing with a role grant. The application hash chain is tamper-evident, not immutable against a database owner who can rewrite the entire chain; DB-level permissions/triggers and independent audit export remain release gates.

### 6. API and production status

No BTC security role API routes, OIDC login, admin sessions, bootstrap ceremony, reviewer-key enrollment, or production approvals are implemented by this review. No route should be mounted until the authorization boundary and its negative/race tests pass.

## Next implementation sequence

1. Define an immutable internal admin-session principal type that cannot be constructed from request JSON.
2. Add exact `(issuer, subject)` lookup for an existing active `PortalUser`; no email-based linking or auto-provisioning.
3. Implement `BtcSecurityAuthorization` with role resolution and atomic, transaction-scoped authorization for role grant/revoke.
4. Test no-role actor, revoked admin, suspended actor/target, self-grant, role-history tampering, identity mismatch, and PostgreSQL revoke/grant races.
5. Design and test the out-of-band first-admin ceremony before implementing OIDC routes.
6. Only then implement isolated admin sessions and OIDC adapter; keep customer sessions and legacy `ADMIN_API_TOKEN` out of this authority path.

## Change control

This is a review record only. No runtime code, API routes, production settings, secrets, or live transaction capability were changed. PR #34 remains Draft and must not be merged without explicit user approval.
