# THORChain quote validation and swap economics

**Status:** research-only read-only validation design and pure-Python prototype.  
**Priority:** P1 / GAP-004.  
**Canonical files reviewed:** src/bot/providers/thorchain.py blob 574ed22b5be23c3903d6d316e9d8925d21c56e54; tests/test_thorchain.py blob c0e6abfd9916f09bdd959046e9abf15259c285fd, both on foundation/modular-bot.

## Canonical implementation finding

The current ThorchainClient is read-only and has useful bounded retry/backoff for transport errors, HTTP 429 and server errors. quote_swap checks that amount is positive and the three text inputs are truthy, adds optional streaming parameters, calls /thorchain/quote/swap, and returns the raw dictionary.

The current implementation does not validate at runtime that amount_base_units is an integer (Python bool is an int subclass); it does not validate streaming parameter types/ranges; it does not request liquidity_tolerance_bps; and it does not normalize or validate response expiry, expected output, fee totals, recommended minimum input, dust threshold, slippage, streaming estimates or response identity. Existing THORChain test only covers retrying a transient 503 response. This is a scoped finding from the reviewed client and test file, not a claim about all other project modules.

## Official THORChain requirements observed

1. **Units:** THORChain API amounts are expressed in 1e8 base units, including assets whose native chain precision differs. Native decimal conversion must use asset metadata and never float arithmetic.
2. **Quote lifetime:** the developer quickstart says quotes should be considered valid for 10 minutes; do not cache inbound addresses and request a fresh quote immediately before any future user-approved transaction.
3. **Rate limiting:** quote endpoints are documented at 1 request per second per IP. Add a centralized per-IP rate limiter and bounded 429 backoff; per-worker local throttles are insufficient when multiple workers share one egress IP.
4. **Fees:** account for source-chain inbound gas, swap/liquidity slip, optional affiliate fee and destination-chain outbound fee. Quote response includes fee asset and fee components; never add fees across currencies without conversion and correct fee ordering.
5. **Minimums:** respect both recommended_min_amount_in and source-chain dust_threshold; below-minimum quotes can fail or be unobservable.
6. **Price protection:** prefer liquidity_tolerance_bps for a bounded output loss. The docs warn that tolerance_bps does not account for swap/outbound fees in the same way and can cause more failed swaps. If no bounded tolerance is configured, the project should not treat the quote as risk-approved.
7. **Streaming:** streaming swaps are the documented default; interval/quantity affect subswap count, slippage and duration. Keep streaming output separate from non-streaming output; empty/missing is unknown, not zero or equal by assumption.
8. **Chain status:** official querying docs say inspect halted, chain/global trading pause and new_swaps_paused conditions; quote endpoint also refuses paused pairs. Inbound vault addresses churn and must never be reused from stale cache.
9. **Provenance:** save request parameters, fetch time, response hash, endpoint/provider and parsed economic fields for research; do not persist or reuse the ephemeral inbound address as durable execution state.

Sources:
- Quickstart and quote response contract: https://dev.thorchain.org/swap-guide/quickstart-guide.html
- Fee types/order and timing: https://dev.thorchain.org/swap-guide/fees-and-wait-times.html and https://dev.thorchain.org/concepts/fees.html
- Chain status, 1e8 units, vault/address cautions: https://dev.thorchain.org/concepts/querying-thorchain.html

## Isolated prototype

- prototypes/thorchain_quote_guard.py
- prototypes/test_thorchain_quote_guard.py

The prototype:
- requires a typed request and integer base-unit amount (rejects bool and float);
- checks fetch-time and expiry against the documented 10-minute window;
- requires positive expected output, recommended minimum input, dust threshold and fee object;
- validates integer fee/slippage fields and bounded basis-point values;
- keeps streaming output/time as optional unknown values;
- deliberately does not return or retain inbound_address.

Local validation: 17 test cases passed in a local Python 3.13 isolated harness. The guard now requires all three fee components and reconciles their sum to the fee total; it normalizes numeric-string request amounts and keeps quote/fee/streaming slippage fields distinct. Combined reconstructed local prototype suite: 49/49 passed. The harness keeps top-level quote slippage, fee-calculated slippage and streaming slippage as separate fields and checks fee-component sum when all three components are supplied. The repository was not cloned into the local runtime because outbound DNS/network access was unavailable; the test harness was reconstructed from the fetched committed source/test content, so this is not a byte-for-byte GitHub checkout run and not a CI result. The committed test file still requires CI or a checkout run for exact repository validation.

## Limits and production requirements

- This prototype is a response-shape/economics gate, not a full THORChain SDK or transaction safety engine.
- It does not cryptographically verify that quote output matches the original request; production should persist a request envelope and bind all parsed output to the exact request, provider and fetch timestamp.
- It does not validate destination address against target chain, asset pool availability, inbound vault status, global/chain halt flags, memo correctness, network-specific address formats or chain confirmation assumptions.
- It does not calculate native-asset/USD conversions or guarantee that fees and expected output are comparable; production economics must retain each fee currency and use fresh independent price observations.
- It does not build, sign or broadcast transactions. No such capability is authorized.
- liquidity_tolerance_bps is represented in the request model but must be wired into the production HTTP query only after its intended configured policy is approved.
- The prototype assumes a 600-second maximum quote lifetime. Production should treat the endpoint's returned expiry as authoritative and use a conservative clock-skew margin, not extend validity.
- Never store inbound addresses in durable history; if raw payload archival is needed, redact the address and any destination-sensitive fields.

## Required production acceptance tests

1. bool, float, zero, negative and out-of-range amount/streaming arguments rejected.
2. expired, stale, future-dated and malformed expiry rejected.
3. missing/invalid fee asset, fee component, total, expected output, min input, dust and slippage rejected.
4. liquidity_tolerance_bps sent and enforced; no implicit unbounded-slip default.
5. 429 rate limit enforced centrally across workers sharing one egress IP.
6. empty streaming fields remain unknown; non-streaming and streaming estimates are not conflated.
7. asset metadata conversion preserves exact integer base units for BTC, EVM assets and 6-decimal tokens.
8. inbound address never persisted; fresh quote fetched immediately before any future approved send.
9. halted, paused or unavailable chain/pool blocks the signal.
10. all economics are recorded with provider lineage, quote fetch time, expiry and response hash.

No canonical code, DB schema, Railway, secrets, wallets or live execution changed.
