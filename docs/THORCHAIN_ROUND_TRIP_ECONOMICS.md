# THORChain round-trip economics

Status: first pure, read-only two-quote evaluator. It is not connected to a collector,
signal engine, risk gate, persistent journal, or Paper broker.

## Contract

- A round trip is evaluated in the original input asset and its native base units.
  The platform does not force the result into BTC or USD.
- The forward quote is normalized and cost-valued first. The reverse quote must
  have been requested for the exact forward expected net output after additional
  known fees. A reverse quote for the gross output is rejected.
- Both quote observations require explicit source IDs and timezone-aware observation
  timestamps. Each must be fresh at evaluation time and unexpired. The reverse
  quote must be observed after the forward quote, within a configurable maximum
  observation gap; out-of-order evidence is rejected.
- Additional costs are valued independently for each leg in that leg's output
  asset. Missing metadata, FX, or conditional-refund probability blocks the result.
- Net P&L = reverse expected net output in the original asset minus original input.
  Net return bps is calculated against original input, without lossy float conversion.
- Raw quote hashes and source IDs are retained in the result for evidence linkage.

## Important limits

- This is a quote-based estimate, not a fill guarantee. The two swaps occur
  sequentially; price movement between the two observations, quote expiry during
  manual execution, network congestion, failed transactions, MEV, and execution
  variance can change realized P&L.
- Quote source IDs and timestamps are caller-supplied evidence. This primitive
  does not prove source independence, authenticate clocks, or persist raw payloads.
- It does not choose trade size, infer missing fees, forecast refund probabilities,
  or authorize a strategy. It has no wallet, memo, transaction, signing, or broadcast
  functionality.
- A complete positive result is not sufficient for a trade: a separate risk gate
  must compare the edge with uncertainty margins, liquidity/depth, portfolio
  exposure, and operational constraints before any Paper simulation.
- No live endpoint smoke test or live transaction is performed by this module.
