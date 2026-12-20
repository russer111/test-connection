# Transaction Security Guard

**Status:** mandatory project requirement and design baseline. This document defines controls that must exist before any transaction-signing or transaction-broadcast capability is enabled. It does not authorize live execution.

## Purpose

Protect the project's BTC capital and any later customer/treasury assets against address substitution, malicious contracts and token approvals, wrong-network transfers, incorrect amounts or fees, missing memo/tag data, replay/nonce errors, stale quotes, failed or ambiguous transactions, and operational mistakes.

Security checks are independent of strategy profitability. A profitable signal must never override a failed, unavailable, stale, or ambiguous security check.

## Non-negotiable policy: fail closed

- Every transaction must pass every applicable mandatory check before it can be approved for signing.
- A mismatch, unknown field, unsupported network/transaction type, unavailable verification source, stale quote, incomplete simulation, or conflicting result blocks the operation.
- No silent fallback, automatic weakening of checks, or operator convenience override is allowed.
- A blocked or uncertain transaction is not automatically retried or replaced. First establish the definitive state of the original transaction.
- No real transaction signing or broadcasting is enabled by this document. Any future live capability requires a separate explicit user authorization and a reviewed release gate.

## Pre-sign transaction manifest

Before a signing request, construct a canonical, immutable transaction manifest containing at least:

- network name and chain ID / network identifier;
- asset identifier, native/token distinction, token contract where applicable, and token decimals;
- full source wallet address and full destination / router / contract addresses;
- transaction type and method/function, decoded call parameters and destination;
- exact input amount in base units, expected output, minimum output and slippage bound;
- every known network, protocol, router, bridge and service fee, gas limit and maximum fee;
- memo, destination tag, payment ID or other chain-specific routing field, including an explicit not-required result when applicable;
- nonce / sequence number and expiry / quote deadline where applicable;
- expected state changes and expected post-transaction balance deltas;
- provenance, timestamp and version of each source used to construct and verify the manifest.

The manifest must be shown and reviewed using complete values. UI truncation may be used for ordinary display, but never for the final confirmation: full addresses and exact integer/base-unit amounts must be available to compare. The manifest must be cryptographically bound to the exact transaction payload presented for signing so it cannot be changed between review and signature.

## Mandatory verification layers

### 1. Wallet and destination identity

- Compare the complete source and destination addresses byte-for-byte against the approved manifest and user-authorized destination.
- Validate address syntax, checksum where defined, network prefix and address type.
- Detect clipboard/address substitution and look-alike addresses; do not treat a recent clipboard value as trusted.
- Verify router, vault, pool, bridge and contract destinations separately from the end-user recipient.
- Require explicit allowlisting or fresh independent verification for new/high-risk destinations. Address-book matches are supporting evidence, not proof.
- Never rely on shortened prefixes/suffixes as the sole comparison.

### 2. Network, asset and amount

- Verify chain/network ID and asset identity at both quote and pre-sign time.
- Verify token contract address and decimals from authoritative chain state; reject symbol-only matching.
- Recalculate amounts in integer base units. Avoid floating-point arithmetic for monetary values.
- Reconcile gross debit, expected net credit, all fee components, dust/minimums and maximum total debit.
- Enforce explicit minimum received and maximum spend / fee limits.
- Reject stale or expired quotes, excessive slippage, unexpected route changes, and any discrepancy between quoted, simulated and signed payload values.
- Recheck balances and spendable amounts, including gas/native-token requirements, immediately before signing.

### 3. Smart-contract and approval safety

For every contract interaction, verify:

- exact contract address, chain and deployed bytecode identity;
- verified source code and compiler/build metadata when available, while recognizing that verification is not a security audit;
- proxy/implementation relationships, upgrade authority, owner/admin roles, pause/blacklist controls and mutable dependencies;
- token permissions and allowance changes, including approve, permit, transferFrom, operator approvals and unlimited approvals;
- decoded function selector, arguments, recipient, spender, value, calldata and all external calls;
- known malicious-contract intelligence from multiple sources with provenance and timestamps;
- independent static/dynamic analysis and transaction simulation where supported.

Default to exact, minimum necessary approvals; do not grant unlimited allowances by default. Existing allowances must be inspected and included in risk assessment. Unknown or un-decodable contract calls fail closed. An audit badge, source verification, simulation, or clean scanner result alone is never treated as proof of safety.

### 4. Chain-specific routing fields

- Determine whether a memo, destination tag, payment ID, invoice ID or other routing field is required for the exact network and recipient type.
- Verify its exact value and format against the destination instructions obtained through a trusted, independently checked channel.
- If required data is absent, ambiguous or mismatched, block the transfer.
- If a field is not required, record that determination in the manifest rather than silently omitting the check.

### 5. Fees, nonce and replay protection

- Calculate network fees using current network conditions and bounded fee estimates; enforce a user-approved maximum.
- Validate nonce/sequence, account state, expiry, chain ID and replay-protection domain.
- Detect duplicate or conflicting pending transactions.
- Do not automatically bump fees, replace, cancel or resubmit a transaction unless a separately reviewed chain-specific recovery policy proves that action safe.
- Ensure the fee asset is available without consuming funds reserved for the intended transfer.

### 6. Simulation and independent confirmation

- Simulate the exact final transaction payload immediately before signing where the chain supports it.
- Compare simulation output, expected balance changes, decoded calls, route and fees with the manifest.
- Use independent RPC/provider views for high-risk confirmations where practical; track provider lineage and do not count multiple frontends backed by the same upstream as independent.
- A successful simulation is a risk-reduction signal, not a guarantee of execution outcome or contract safety.

## Signing and authorization boundary

- Keep private keys, seed phrases and signing credentials outside the analytics, market-data, notification and web-portal layers.
- Never request, store, log, transmit to Telegram, or expose seed phrases or raw private keys.
- Use an isolated signer / hardware wallet or other separately reviewed signing boundary.
- The signer must display and bind the exact canonical manifest and transaction payload. Any change after approval invalidates approval and requires a fresh review.
- Require explicit human confirmation of the complete transaction details. No strategy signal, background job, AI assistant, or plugin may independently authorize a real transfer.
- The current project phase remains research, simulation and paper testing; live signing/broadcast is disabled.

## Broadcast, settlement and uncertain-state handling

After a separately authorized broadcast, monitor the transaction through a chain-appropriate state machine:

- prepared -> verified -> explicitly approved -> signed -> broadcast -> pending -> confirmed / finalized;
- separately represent rejected, reverted, expired, dropped, replaced, partially completed and unknown/ambiguous states;
- verify the transaction hash and actual on-chain destination, asset, amount, memo/routing data and fee;
- verify required confirmations/finality and actual balance deltas before recording success;
- reconcile bridge, swap and multi-step routes leg by leg; never infer completion from only the first leg;
- on timeout, RPC disagreement, missing receipt or uncertain status, freeze retries and reconcile through independent chain data before any recovery action;
- never mark a transaction successful merely because a wallet or provider returned an acknowledgement.

## Audit trail and privacy

Record a tamper-evident audit record of the manifest hash, check outcomes, source identities and timestamps, policy version, simulation result, human approval event, transaction hash and settlement evidence. Do not store secrets, seed phrases, private keys or unnecessary personal data. Security failures and blocked attempts must remain observable for later review.

## Required test coverage before any signing capability

At minimum, deterministic tests must cover:

- one-character and full-address substitutions, checksum/network mismatch, clipboard poisoning and look-alike destinations;
- wrong chain, wrong token contract, wrong decimals, integer rounding and base-unit boundary cases;
- underfunded gas, fee spikes, fee-on-transfer tokens, dust/minimums, slippage and expired quotes;
- missing/wrong memo or destination tag;
- malicious/unknown contracts, proxy implementation changes, suspicious owner permissions, dangerous calldata and unlimited approvals;
- nonce collision, replay, duplicate submission, replaced/dropped/reverted transactions and provider disagreement;
- partial bridge/swap completion, timeouts, delayed confirmations and ambiguous settlement;
- mutation of any manifest field between review, approval, signing and broadcast;
- fail-closed behavior whenever a required check or verification provider is unavailable.

Tests must use mocks, local fixtures or isolated test networks; never risk user funds. Security review must include independent code review and threat modelling before a live signing path is considered.

## Release gates and ownership

1. Implement the canonical transaction manifest and policy evaluator as an isolated, testable security module.
2. Add chain-specific adapters and independent validators one network at a time; unsupported paths remain blocked.
3. Add malicious-contract/approval analysis, simulation, and signer binding.
4. Add settlement reconciliation and safe uncertain-state recovery.
5. Complete adversarial tests, dependency review, threat model and independent security review.
6. Only then may a separate proposal request explicit authorization for a tightly bounded live pilot. Passing CI alone does not authorize deployment or real transfers.

This module is a capital-preservation control, not a profitability feature. It must take precedence over strategy, execution convenience and trade frequency.