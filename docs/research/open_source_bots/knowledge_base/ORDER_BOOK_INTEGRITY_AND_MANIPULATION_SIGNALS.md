# Order-book integrity, liquidity anomalies and manipulation-resistant signals

**Research date:** 2026-12-25  
**Status:** source-backed design reference; original sequence/freshness prototype only. No market feed or execution path connected.

## Scope and caution

The platform needs order-book depth as a mandatory input where the strategy depends on executable liquidity. A visible book is not proof that displayed liquidity will remain available. This document separates (a) feed integrity, (b) executable depth, and (c) suspicious liquidity behavior. A suspicious pattern is an alert, not proof of spoofing or intent.

CEX order books remain read-only analytics inputs in this project. No CEX order placement is permitted.

## Source-level review: Hummingbot

Pinned upstream revision: `hummingbot/hummingbot` commit `3351adad0a09f6a57a202219d3e52fe794672421` (master snapshot, v2.18.0).

Inspected files:
- `hummingbot/core/data_type/order_book_tracker.py`, blob `5292380f04f91d3fba2ec377eada4f3ed16b54ed`.
- `hummingbot/core/data_type/order_book_message.py`, blob `a158f4eb82ea6918ee80ae86eaebe284f454b8e2`.
- `hummingbot/core/data_type/order_book.pyx`, blob `8142e432913935456b2dea8fdcb0b5859cb5359e`.
- `test/hummingbot/core/data_type/test_order_book_tracker.py`, blob `a2217afc35eb3a2179c406e7c868eb2f93589434`.
- `test/hummingbot/core/data_type/test_order_book.py`, blob `463b1c38d3726ba18768ffce7f9a783dcecfe14e`.

Observed:
1. The tracker routes diff messages, rejects a diff when the current snapshot UID is greater than the diff update ID, and queues messages arriving before the book is ready.
2. The central Cython `apply_diffs` path applies price/amount changes and records the last diff update ID. The inspected central method does not itself enforce a universal contiguous sequence-range rule.
3. Message objects expose `first_update_id` and `update_id`; native sequence semantics therefore remain an adapter/data-source responsibility. Do not assume one generic sequence rule works for every venue.
4. Tracker metrics distinguish processed/rejected/queued diffs, snapshots and trades, and record processing latency. Sampling reduces telemetry overhead; sampled latency metrics are not a substitute for raw event evidence.
5. The inspected tests cover tracker metrics and message handling. The reviewed test subset does not establish that every connector's sequence semantics are correct.

**Engineering conclusion (INFERRED):** require each venue adapter to normalize its native sequence/checksum rules into an explicit integrity contract. A book is signal-eligible only after a valid snapshot and continuous diffs, and only while fresh. On gap, checksum mismatch, malformed event or stale feed: invalidate the book, request resnapshot, suppress all dependent signals and do not silently keep using the last visible depth.

## Source-level review: Freqtrade stake callback failure behavior

Pinned upstream revision: `freqtrade/freqtrade` commit `98b7264b67284b0d5b50d6886e88d46528e5be31`.

Inspected:
- `freqtrade/freqtradebot.py`, blob `dd174e20ea68c8cde41ba2476b79e29f387bfbdc`.
- `freqtrade/strategy/interface.py`, blob `8e8460f60849273f022e286f6e7d451f5d1b50a3`.
- `freqtrade/strategy/strategy_wrapper.py`, blob `dd4827ec8b486773b4a638e99db68f51d427dc6e`.
- `tests/freqtradebot/test_freqtradebot.py`, blob `852441259706fc081c5728c4fefec6a915ead037`.

The stake callback is wrapped with `default_retval=stake_amount`; its exception path can therefore fall back to the proposed stake. The upstream test explicitly raises division-by-zero in `custom_stake_amount` and asserts that entry still succeeds at the default stake (2.0 in that fixture). This is an intentional safe-wrapper fallback in that project, but it is **not acceptable for our risk gateway**.

**Project requirement:** risk sizing is a fail-closed authorization check. Any exception, missing input, NaN/infinity, stale quote, unavailable balance, failed reservation, invalid precision or failed constraint must yield NO_ENTRY, never a default size. A separately named, explicitly configured conservative fallback is only acceptable if it is independently risk-checked and never activated by an exception.

Freqtrade's callback/API is a useful extension point, but its float-based sizing and exception fallback must not be copied as an authoritative risk control. Its documented position-adjustment callbacks can add entries/exits and fees; DCA-style position increases require reserving the future capital budget before the initial entry.

## Defensive liquidity and spoofing indicators

Research sources:
- Do & Putnins, *Detecting Layering and Spoofing in Markets* (2023): empirical indicators include unbalanced quotes, high order activity, abnormal cancellation activity, and cyclical depth/cancellation patterns. SSRN paper; do not copy paper text or treat classifier output as proof.
- John et al., *The Impact of Spoofing on Bitcoin Market Microstructure* (2025): examines Coinbase BTC order-book spoofing and its association with spreads and market quality. SSRN license says all rights reserved; cite as research only, no reproduction.

Candidate features (must be calibrated by venue, pair and time of day):
- order-book imbalance at multiple depth bands, not only top-of-book;
- quote churn and add/cancel event rates;
- short-lived displayed depth relative to executed volume;
- repeated large size appearing/disappearing around price levels;
- depth concentration and rapid migration across levels;
- divergence between displayed depth and actual trades/market impact;
- spread widening and resiliency/replenishment after aggressive trades;
- cross-venue price divergence and lead/lag, with synchronized clocks and latency metadata.

Controls against false positives:
- Distinguish cancellation from execution; do not infer intent from a disappearing level alone.
- Normalize by typical activity and tick/lot size for the instrument.
- Require persistence/repetition across independent windows and multiple features.
- Store raw event evidence and feature version; do not reconstruct raw events from sampled telemetry.
- Include benign causes: quote refresh, market-maker inventory changes, auction/volatility states, connectivity loss, feed batching and venue throttling.
- Evaluate precision/recall on labeled, time-separated datasets; prevent leakage between training and test periods.
- Use anomaly scores to reduce confidence, cap size or suppress entries; never automatically trade against a suspected participant.

## Original prototype

`prototypes/order_book_integrity.py` and `prototypes/test_order_book_integrity.py` implement an adapter-neutral sequence/freshness guard. The adapter must translate the venue's sequence semantics to a normalized inclusive [first, final] range. The prototype:
- accepts only a fresh snapshot;
- accepts a diff only when it covers the next expected sequence;
- ignores already-applied duplicates;
- invalidates state on gaps, malformed ranges or stale diffs;
- exposes a separate freshness gate for signal eligibility.

It is a deterministic reference model, not a complete order-book implementation, checksum validator, persistent stream processor or production exchange adapter.

## Project adoption matrix

| Pattern | Decision |
|---|---|
| Venue-specific snapshot/diff/checksum validation | DESIGN REQUIREMENT |
| Stale-book suppression and mandatory resnapshot after gaps | DESIGN REQUIREMENT |
| Raw event retention with sequence IDs and receive timestamps | DESIGN REQUIREMENT |
| Depth-aware sizing and participation limits | DESIGN REQUIREMENT |
| Spoofing/quote-churn features | RESEARCH / PAPER ONLY |
| ML classifier that labels a trader as manipulative | NOT APPROVED |
| CEX order execution | PROHIBITED BY PROJECT DESIGN |

## Revalidation

Before any future adapter work, pin the exact connector revision and inspect its native websocket snapshot/diff implementation, checksum logic, reconnect/resubscribe path, and connector tests. The core tracker alone is not enough.


## Additional connector-specific check: Hummingbot Binance Spot depth stream

Pinned Hummingbot revision remains `3351adad0a09f6a57a202219d3e52fe794672421`.
Additional inspected files:
- `hummingbot/connector/exchange/binance/binance_api_order_book_data_source.py`, blob `fd937ae4ea8fe52646e4ae96572c4e126ec3fa7c`.
- `hummingbot/connector/exchange/binance/binance_order_book.py`, blob `ad2a0f11b60b5e9f2a0a2a53329a95ad7f6a5b56`.
- `test/hummingbot/connector/exchange/binance/test_binance_api_order_book_data_source.py`, blob `ce1d56fb8ca97a860a009f67996d991e5326d48e`.
- `test/hummingbot/connector/exchange/binance/test_binance_order_book.py`, blob `8f216c3c49973a7ee94029716b08356a9ec9f097`.

The inspected Binance parser maps native `U` to `first_update_id` and `u` to `update_id`; the websocket source queues the parsed event. The inspected tests verify field mapping and snapshot retrieval, but do not test sequence-gap recovery. Combined with the previously inspected generic tracker/router and Cython apply path, no `U <= local_update_id + 1 <= u` gap gate or forced resnapshot was observed in this selected Binance Spot path.

Binance's official Spot documentation explicitly requires buffering websocket events around snapshot retrieval, discarding events already covered by the snapshot, ignoring old events, and restarting the snapshot process when an event begins beyond local update ID + 1. Source: https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md

**Scoped finding:** treat this as a concrete integration risk in the inspected Hummingbot Binance Spot code path and its selected tests, not as a claim about every Hummingbot connector or release. Before relying on that connector's book for signal generation, implement and test the venue's exact snapshot-buffer-diff continuity contract in an independent guard. Verify again against the exact release and live connector behavior before any adoption. No Hummingbot code copied.
