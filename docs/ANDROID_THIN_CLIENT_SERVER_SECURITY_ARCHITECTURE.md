# Android Thin Client and Controlled Server Architecture

**Status:** Accepted architectural baseline  
**Decision date:** 2026-12-22  
**Applies to:** THORCHAIN BTC ACCUMULATOR / crypto analytics portal  
**Canonical repository:** `russer111/test-connection`  
**Working branch at adoption:** `feature/btc-paper-valuation-history`

## 1. Decision

The publicly distributed Android APK is a thin client only. It contains the minimum presentation and device-side functionality needed to access the portal. The application's intellectual property and trusted business logic remain on infrastructure controlled by the project owner.

The following must not be shipped inside the APK:
- trading, signal-generation, valuation, risk-management, or strategy engines;
- private datasets, proprietary historical research, or internal knowledge bases;
- database credentials or direct database connectivity;
- API provider secrets, signing keys, administrative credentials, or other reusable server secrets;
- privileged administrative functions or internal operational tooling.

The server-side platform remains the source of truth for identity, authorization, subscriptions, calculations, signals, data, audit records, and operational policy.

This is a defense-in-depth architecture, not a claim that an APK can be made impossible to reverse engineer, copy, patch, or re-sign. A distributed client is controlled by its device owner and must always be treated as potentially modified or hostile.

## 2. Trust boundaries and components

### 2.1 Public Android client
Allowed responsibilities:
- render server-authorized screens and results;
- collect user input and send requests to the public API;
- display market data, news, charts, notifications, and permitted analytics;
- manage non-secret local preferences and limited cache;
- support secure account sign-in.

The client is not authoritative for prices, calculations, entitlements, roles, policy decisions, or transaction approval. Hiding a screen or disabling a button is a usability measure, never an authorization control.

### 2.2 Public API edge
The API is the only supported application entry point from the APK. It must:
- authenticate each user session and authorize each protected request server-side;
- validate all input and enforce request size, rate, quota, and abuse limits;
- apply entitlement checks on every paid/protected operation;
- return only the data required by the requested client feature;
- avoid exposing internal service topology, database details, stack traces, or secrets;
- support revocation, session expiry, and account suspension;
- log security-relevant events without logging passwords, tokens, private keys, or unnecessary personal data.

The API must not trust client-supplied role names, subscription state, user IDs, prices, P&L, risk decisions, approval status, device integrity claims, or calculated results.

### 2.3 Private application services
The following remain server-side and are not directly reachable from the public Internet:
- trading and analytics core;
- strategy evaluation and signal generation;
- risk-management and capital-protection logic;
- Paper Trading engine and journal;
- historical market-data processing and proprietary research;
- source quality, anomaly, and provenance systems;
- internal administration and operational control services.

Internal services should communicate over private networking or authenticated service-to-service channels with least-privilege identities. The public API must not have unrestricted access to every internal capability.

### 2.4 Databases and object storage
Databases, queues, internal object storage, backups, and research archives are private infrastructure. The APK never connects to them directly. Database credentials are available only to the specific server-side services that need them.

Use separate credentials and permissions by service and environment. Encrypt sensitive data in transit and at rest. Restrict administrative database access, record privileged actions, and periodically test restore procedures.

### 2.5 Separate administrative plane
Administrative interfaces and operational controls are not part of the public APK. They must use a separate access path, stronger authentication (OIDC with phishing-resistant Passkeys/WebAuthn where supported), least-privilege roles, short-lived sessions, and auditable actions.

The previously accepted identity and BTC policy approval design remains applicable. A shared API token, client-supplied actor ID, or APK-integrated secret is not proof of administrator identity. Role changes and sensitive policy approvals must follow the separately documented authorization and independent-review controls.

## 3. Client integrity and official distribution

The release pipeline must:
- build a non-debug release variant with appropriate R8 shrinking/obfuscation and resource optimization;
- keep debug symbols and mapping files in restricted release storage;
- sign releases with a controlled signing key held outside source control, APK contents, and ordinary build logs;
- restrict signing access to a minimal, audited release process;
- preserve signing-key recovery/rotation procedures and document the consequences of key loss;
- publish official version information, signing-certificate fingerprint, and cryptographic checksums through a trusted official channel;
- verify package identity, version, signing certificate, and release provenance before publication;
- test upgrades and signature continuity.

For direct APK distribution, publish only through official project-controlled channels over HTTPS and provide independently verifiable checksums and signing-certificate information. Google Play distribution may additionally use Play App Signing and Play Integrity where appropriate.

Obfuscation, anti-debugging, anti-tamper checks, root/emulator signals, and runtime integrity checks are defense-in-depth friction only. They can be bypassed and must not be treated as the security boundary. Do not brick or destructively alter a user's device when checks fail.

## 4. Device and app attestation

Where supported and appropriate, the client may provide platform attestation signals (for example, Google Play Integrity) to the server. The server verifies the response and makes a risk-based decision. Never accept a client-generated boolean such as `is_genuine=true` as evidence.

Because Play Integrity depends on Google services and distribution/device eligibility, it must not be the only authentication or authorization mechanism for users installing the APK outside Google Play. Define a documented fallback policy for unsupported devices and regions. Attestation supplements user authentication and server authorization; it does not replace them.

## 5. Secrets, cryptography, and transport

- No reusable server secret or private signing key is embedded in the APK.
- Client-held tokens are short-lived, scoped, revocable, and stored using Android-appropriate secure storage.
- Use modern TLS; evaluate certificate pinning only with a safe rotation and recovery plan. Pinning must not become a single point of permanent lockout.
- Server-to-server credentials are unique, scoped, rotated, and kept in a managed secret store or protected deployment secret mechanism.
- Signing and approval keys remain separate from application runtime credentials.
- Never commit secrets, production credentials, private keys, signing materials, or real user data to Git.

## 6. User access, subscriptions, and feature tiers

Free, paid, and administrative feature tiers are enforced by the server on every relevant API operation. The APK may present different navigation and labels for usability, but those client-side restrictions are not security controls.

The server owns subscription status, expiry, quotas, feature entitlements, account suspension, and revocation. A modified client cannot grant itself VIP access by changing local flags, API parameters, or UI code.

Design paid features so that the server returns only the authorized result, not hidden premium datasets or complete proprietary strategy definitions for the client to inspect.

## 7. Data protection, availability, and operations

- Keep production, demo, and development environments isolated with separate credentials and datasets.
- Minimize collection of personal data and define retention/deletion rules.
- Centralize security logs, service health, error rates, unusual access patterns, and administrative audit events.
- Apply rate limiting, abuse detection, dependency patching, host hardening, firewall rules, and least-privilege deployment identities.
- Keep encrypted backups outside the primary failure domain; verify backup integrity and perform scheduled restore rehearsals.
- Document incident response, credential rotation, account/session revocation, recovery, and user communication.
- Do not expose management ports, databases, metrics endpoints, or internal dashboards publicly.

A single rented server may be a reasonable initial deployment target, but it is a single point of failure. Before public launch, document recovery objectives and establish tested backup/restore and redeployment procedures. Add redundancy when usage and budget justify it.

## 8. Trading and financial safety boundary

The public client displays information and submits requests; it does not execute trades. The project remains read-only and Paper Trading oriented unless the user explicitly approves a separate future change after security review.

No exchange signing keys, wallet private keys, seed phrases, transaction authorization secrets, or live execution capability may be added to the APK. No live transaction path may be enabled as an incidental consequence of this architecture work.

Production BTC policy approval remains subject to the separate four-eyes identity, reviewer-key, signed-decision, and fail-closed requirements. A client integrity check is not a substitute for that approval process.

## 9. Required verification and release gates

Before a public APK release, CI/release verification must cover at least:

1. Release build has debug mode disabled and expected obfuscation/minification settings.
2. APK package identity and signing certificate match the approved release identity.
3. No secrets, private keys, database URLs/credentials, or privileged tokens are present in the APK or its resources.
4. Static inspection and dependency/security scanning are performed; findings are reviewed rather than blindly suppressed.
5. Modified, re-signed, downgraded, or tampered client builds cannot bypass server-side authorization or obtain privileged functions.
6. Free users cannot access paid endpoints by editing the client or replaying requests.
7. Revoked, expired, suspended, or unauthenticated sessions are rejected server-side.
8. API input validation, rate limits, abuse controls, and safe error handling are tested.
9. Public network scanning confirms databases and private admin/internal services are not exposed.
10. Backup restoration and deployment recovery are rehearsed.
11. Security logs and alerts cover authentication failures, privilege changes, suspicious request patterns, and administrative operations.
12. Release artifacts and build provenance are retained with restricted access.

A successful unit-test suite alone does not satisfy these release gates. Record evidence, commit references, artifact fingerprints, and unresolved risks for each release.

## 10. Phased implementation plan

### Phase A — Architecture and threat model
- Treat this document as the governing baseline.
- Map data flows, trust boundaries, assets, attacker goals, and abuse cases.
- Classify each current portal module as public-client, public-API, private-service, or administrative-only.
- Review existing repository code for accidental client-side secrets or direct database coupling.

### Phase B — Thin-client/API contract
- Define minimal client endpoints and response schemas.
- Implement server-side identity, authorization, entitlements, quotas, and revocation.
- Keep strategy logic and proprietary data behind private service boundaries.
- Add negative tests proving that client-supplied claims cannot grant privileges.

### Phase C — Android release hardening
- Create controlled release build configuration, obfuscation, signing, and artifact verification.
- Add safe integrity/attestation handling with a documented non-Google-Play fallback.
- Establish official APK publication, checksums, certificate fingerprint, and update process.

### Phase D — Server hardening
- Isolate public API, private services, databases, and admin plane.
- Apply secret management, network controls, least privilege, monitoring, backups, and restore tests.
- Add incident response and operational runbooks.

### Phase E — Independent security testing
- Review API authorization and business logic.
- Test APK tampering, repackaging, reverse engineering exposure, replay, entitlement bypass, and service isolation.
- Review dependencies, deployment configuration, and backup/recovery.
- Fix critical/high findings before public release; document accepted residual risks.

## 11. Non-goals and explicit limitations

This architecture does not promise that APK copying, reverse engineering, patching, or re-signing can be made impossible. It aims to keep valuable logic and secrets off-device, detect or constrain suspicious clients where practical, and ensure the server independently enforces every security decision.

This document records an accepted architectural direction. It does not claim that any of these controls have already been implemented, deployed, or security-tested. Implementation status must be tracked separately with code, tests, CI evidence, and release artifacts.

## 12. Change control

Changes that move proprietary logic, sensitive data, database access, server secrets, privileged administration, or trade execution into the public APK require explicit architectural review and approval. Any proposal to enable live trading requires a separate decision and security review. Existing project pauses and the prohibition on merging PRs without explicit user approval remain in force.
