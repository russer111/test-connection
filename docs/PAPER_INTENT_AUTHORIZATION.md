# Paper Intent Authorization and Ledger Binding

## Status and safety boundary

This document specifies the paper-only authorization path. It does not enable exchange orders, wallet signing, withdrawals, or on-chain transactions. Live execution remains disabled and out of scope.

The SHA-256 fingerprint is an integrity binding between an approved paper intent and its ledger write. It is not a digital signature, HMAC, or proof against an attacker who can rewrite the trusted database and its audit records.

## Canonical intent

The controller creates one canonical JSON-safe intent payload from the immutable `TradeProposal`, the exact `MarketObservation`, and the intended fill event key. It contains:

- strategy, venue, symbol, side;
- quantity, reference price, estimated fee and estimated slippage;
- risk event key and fill event key;
- market venue/symbol, observation timestamp, bid/ask/last, volume, liquidity and sorted source metadata.

Decimal values are serialized as canonical decimal strings. The market timestamp preserves its timezone offset. JSON keys are sorted and separators are fixed before SHA-256 is calculated. Side is normalized to the ledger's uppercase `BUY`/`SELL` representation.

## Authorization and enforcement path

1. **Controller:** builds the canonical payload once and calculates its SHA-256 fingerprint.
2. **Risk runtime:** validates the digest against the payload, checks strategy and risk-event identity, and verifies that the embedded market snapshot is exactly the market observation evaluated by the risk gate. Both payload and fingerprint are stored in the immutable risk audit event.
3. **Paper Broker:** requires a persisted risk result, reconstructs the canonical payload from the current proposal and market observation using the authorized fill key, and compares both payload and digest. A changed proposal, quote, market metadata, or timestamp fails closed.
4. **Paper Ledger bridge:** forwards the fingerprint with the fill request.
5. **Storage transaction:** reloads the exact risk audit event and verifies its NORMAL authorization, strategy, risk key, fingerprint and payload hash. It then compares the authorized strategy, fill key, risk key, base/quote asset pair, side, quantity, price and fee with the actual ledger arguments before updating cash or positions. A risk authorization remains single-use.
6. **Reconciliation:** verifies the paper ledger event payload hash, includes the intent fingerprint in the expected event payload, recomputes the risk intent digest, and compares the authorized intent with the booked fill fields. New events with an event-level fingerprint cannot reconcile without the matching risk intent.

## Fail-closed cases

A new fill is rejected if the canonical payload or fingerprint is absent, malformed, inconsistent, associated with a different strategy or risk key, bound to a different market snapshot, or does not match the actual ledger write. Reusing an authorization for a second fill is rejected. A changed fill cannot be replayed under the same event key.

Historical ledger events created before the event-level fingerprint field existed retain their previous reconciliation semantics. New events explicitly carry the fingerprint and must satisfy the complete binding checks.

## Tests and verification

Regression coverage includes:

- market snapshot substitution before risk authorization;
- proposal/strategy/risk-intent mismatch at the Broker;
- direct storage calls that alter fill quantity after authorization;
- missing or foreign risk authorization;
- single-use authorization and idempotent event replay;
- accounting reconciliation for USD and BTC base portfolios;
- SQLite and PostgreSQL test execution.

The CI run recorded for this implementation is linked from the PR. A successful CI run verifies the tested code paths and isolated compose smoke tests only; it is not a production deployment or approval for live execution.

## Explicit non-goals

This layer does not provide key-based authentication of the risk event, protect against a privileged database writer who can rewrite both payload and digest, or replace the Paper Broker's pre-trade risk checks. Any future live-execution component requires a separate threat model, authorization design, code review, venue/network precision checks and explicit user approval.
