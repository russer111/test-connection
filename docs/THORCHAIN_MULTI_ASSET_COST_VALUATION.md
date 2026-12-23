# THORChain multi-asset cost valuation

Status: first pure, read-only valuation primitive; not connected to strategy signals,
risk authorization, persistence, or Paper broker.

## Accounting contract

- Input and fee amounts are integer base units. Asset identity is the canonical
  chain/protocol asset identifier, never a ticker.
- FX is expressed as human quote-asset units per human fee-asset unit, with an
  observation timestamp and source identifier. Costs are rounded upward to the
  nearest output-asset base unit.
- The normalized THORChain `expected_amount_out` is already net of the quoted
  output-side protocol fees. `fees.total` is retained as audit evidence and is
  never deducted again.
- Additional known costs (for example inbound chain fees) are converted into the
  quote output asset. Missing metadata, missing FX, stale FX, expired quote, or
  non-positive edge blocks a usable net output.
- A conditional refund fee is a separate worst-case scenario. Without a defensible
  probability, expected net output remains UNKNOWN; the implementation does not
  invent a probability or treat the refund fee as either certain or zero.
- This is not a round-trip profitability calculation. It does not infer a future
  reverse quote, price movement, gas estimate, failure probability, or execution
  outcome. Those inputs must be measured and independently supplied before a
  strategy may use the result.

## Current limitations

1. FX source independence and provider lineage are not yet enforced by this
   primitive; callers must apply the market-data source-quality policy.
2. Conversion rate age defaults to 30 seconds; this is a conservative initial
   engineering default, not a validated universal market threshold.
3. No live endpoint smoke test, live trade, wallet, signing, transaction
   preparation, or transaction broadcast is involved.
4. The existing generic Paper broker remains single-quote-currency and is not
   changed by this module.
5. The module must be integrated with persistent evidence and a multi-currency
   ledger only after their contracts are separately designed and tested.
