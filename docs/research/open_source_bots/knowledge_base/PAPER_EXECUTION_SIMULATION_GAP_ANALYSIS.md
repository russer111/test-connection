# Paper execution simulation: canonical gap analysis and reference model

**Status:** isolated research prototype; no production implementation.  
**Priority:** P1 / GAP-005.  
**Canonical files reviewed:** src/bot/paper.py blob 67c6fb894dd3f8c893135e33aba05f8405df4a24; src/bot/risk.py blob c4f5cc8800dcedaed233a241af756555f547ac59; src/bot/models.py blob f9037749630a8f519ea82ceb69eb5d94e46ed219; src/bot/market_liquidity.py blob 3318fcb54c9de5fc2af5c2861069e4398fd76063; src/bot/paper_controller.py blob 30296f0fc84523a387e5c9ed79cd1627ecd71b9d; tests/test_paper.py blob 04b9443d8bde4a0b1ca1594c4f399cd958f51f31.

## Canonical implementation finding

Current PaperBroker:
- validates persisted NORMAL risk event, intent key, strategy, market evidence and proposal market identity;
- calls RiskManager, which checks market age, best-bid/ask validity, spread and whether estimated_slippage_bps exceeds a configured threshold;
- computes notional as proposal.quantity × proposal.reference_price and returns the estimated fee;
- does not adjust fill price for the estimated slippage, does not consume L2 depth, and has no partial-fill or queue model.

PaperExecutionController's deterministic mock strategy chooses market.last or the bid/ask midpoint as reference price. The ledger records that reference price as the fill price. Thus estimated slippage is currently a rejection threshold, not an execution-price adjustment. BUY and SELL fills are not separately priced against asks and bids.

The separate market_liquidity analyzer can calculate indicative depth and VWAP for sample USD notionals, but its source describes the data as a REST snapshot rather than a sequence-synchronized live book; it emits float outputs and explicitly excludes fees, latency and market impact. It is an analytics tool, not the current PaperBroker fill engine. The MarketDataQualityReport binds a market observation and selected book evidence, but the reviewed PaperBroker does not receive full L2 level arrays.

## Required distinction between venue types

- CEX read-only market data can support simulated order-book execution. It must not be used as a live execution venue in this project.
- THORChain/DEX swaps must use the quote guard and protocol economics (expected output, fees, slip, expiry, minimums, streaming duration). A CEX order book cannot stand in for THORChain pool execution.
- Passive limit-order queue simulation requires sequence-correct L2 event history and a queue model. It must not be inferred from periodic depth snapshots.

## Conservative staged model

### Stage A — marketable orders against synchronized depth

1. Require a sequence-synchronized, fresh, non-crossed snapshot with known venue/symbol and event time.
2. Consume asks for BUY and bids for SELL in price order.
3. Calculate exact Decimal VWAP and quote notional; retain each consumed level and remaining quantity.
4. If visible depth is insufficient, report a partial fill and unfilled remainder. Never assume full fill.
5. Apply actual fee schedule by maker/taker and fee currency; unknown fee schedule means mark economics incomplete.
6. Apply a configurable adverse latency/impact buffer only when calibrated from recorded latency/market response. Store the buffer and calibration version separately from observed book prices.
7. Respect limit price and quantity/lot-step rules. A limit that cannot consume further depth leaves a partial remainder.
8. Persist the exact snapshot ID, sequence, observed time, fee model version and simulation parameters with the paper fill.

### Stage B — passive orders (later)

Only after raw sequence-correct L2 events are retained:
- model queue ahead, cancellations ahead, trades at price, hidden liquidity uncertainty and order-arrival latency;
- model partial fills and cancel/replace races;
- validate against observed trade prints and replayed book state;
- use conservative queue assumptions and confidence bands.

### Stage C — DEX quote simulation (separate)

- re-fetch/validate quote economics and expiry;
- account for each fee in its native currency, recommended minimum, dust, liquidity tolerance, streaming output and duration;
- no CEX queue/depth assumptions;
- never store/reuse ephemeral inbound addresses;
- no signing/broadcasting is authorized.

## Prototype

- prototypes/paper_execution_model.py
- prototypes/test_paper_execution_model.py

The isolated prototype consumes visible levels for marketable BUY/SELL, calculates Decimal VWAP/notional/fee/slippage, supports a price limit and returns partial remainder. It rejects stale or unsynchronized snapshots, crossed books, invalid side, non-finite/float amounts and invalid fee/buffer values. It does not model passive queues, hidden liquidity, latency distributions, exchange fee tiers or future price movement. The adverse buffer is an explicit scenario input, not a measured prediction.

Local Python 3.13 harness: 12/12 test cases passed. The repository could not be cloned because outbound DNS was unavailable; local tests were reconstructed from fetched committed content, not a byte-for-byte checkout and not CI.

## Required acceptance tests

1. BUY consumes asks and SELL consumes bids; exact VWAP reconciles to consumed levels.
2. Insufficient depth creates partial fill/remainder, not a full fill.
3. Price limit stops consumption and preserves unfilled quantity.
4. stale, future-dated, crossed, unsynchronized or wrong-symbol book blocks the simulation.
5. level ordering and sequence continuity are validated by the adapter.
6. fees use the correct maker/taker schedule and currency.
7. latency and adverse impact parameters are recorded, versioned and calibrated; no hidden default.
8. fills are idempotent and bound to the exact risk intent/snapshot.
9. partial fills, cancellation and reconciliation are represented as separate state transitions.
10. replaying the same book/trade stream and parameters reproduces identical output.
11. DEX quote simulation remains separate from CEX book simulation.

No canonical code, DB schema, Railway, secrets, wallets or live execution changed.
