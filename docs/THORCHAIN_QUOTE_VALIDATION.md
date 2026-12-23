# THORChain quote validation contract

Status: implemented as a read-only validation primitive; not yet wired to a strategy, risk gate, Paper broker, or live execution.

## What is implemented

- `ThorchainClient.quote_swap` rejects booleans, floats, strings, zero/negative amounts, and invalid streaming parameters before making a request. The destination is optional for read-only quote research; it is only sent when explicitly supplied because it is needed to generate a transaction memo, not to evaluate indicative output.
- `normalize_thorchain_swap_quote` validates the requested input/output asset identities, positive input/output amounts, the recommended minimum input, quote expiry, fee asset, fee component arithmetic, and basis-point fields.
- Amounts remain integer THORChain base units (1e8); no binary floating-point conversion is used.
- The normalized immutable quote carries a SHA-256 digest of the complete raw response for evidence correlation.
- The normalized quote deliberately does not expose the ephemeral inbound address or memo. Those must never become reusable stored trade instructions.
- Expiry is enforced at the exact endpoint expiry second.
- The fee breakdown is retained for audit, but is not subtracted again from `expected_amount_out`.

## Important accounting boundary

The THORChain quote's `expected_amount_out` is the protocol's expected output after the quoted output-side fees. Its `fees` breakdown identifies affiliate, outbound and liquidity fees in the output asset. Subtracting `fees.total` again would double-count them.

The quote alone is **not** a complete net-edge calculation. A future cost engine must additionally account for input-chain inbound transaction fees, possible refund/source-chain outbound fees, wallet/network costs, execution delay, adverse movement and the opportunity cost of capital. Those costs may be denominated in different assets and must be converted using independently sourced, fresh rates before comparison. Missing conversions or fee inputs must produce UNKNOWN / no signal, not zero-cost assumptions.

The quote's recommended minimum input is checked before it can become a normalized quote. Streaming and non-streaming quotes must be fetched and evaluated separately; the selected streaming parameters and quoted duration are evidence, not proof of final execution price.

## Current limitations / next gates

1. The client and normalizer are not yet connected to the internal candidate pipeline or persistent quote-evidence ledger. Destination-free quote behavior is covered by an HTTP-mock test; a live endpoint smoke check is still outstanding.
2. There is no THORChain buy/sell round-trip evaluator, common-asset cost conversion, executable edge calculation, or risk-gate integration yet.
3. No live THORChain quote was used in CI; tests use deterministic fixture responses and HTTP mocks.
4. No quote is an order, trade authorization, inbound deposit instruction, or permission to broadcast a transaction.
5. The Paper broker currently accounts for one quote currency per strategy portfolio. Cross-currency cash accounting and multi-leg route simulation remain separate work.
6. No wallet, key, signing, transaction submission, Railway deployment, or paid provider was introduced.

## Verification

The deterministic test suite covers fee arithmetic, output asset identity, recommended minimum input, expiry boundary, booleans and malformed integer fields, invalid clocks, raw payload hashing, and the absence of ephemeral address/memo fields from the normalized object. The existing THORChain client retry test remains in place, with added request-parameter validation tests.
