# Market-data quorum comparability and integration boundary

**Status:** SOURCE-VERIFIED design gap; no production integration found in the reviewed source tree.  
**Priority:** P1 before the quorum helper can be used as a risk gate; currently isolated research/helper code.  
**Reviewed refs:** `src/bot/market_data_sources.py` blob `f5c5062d6ce0eacff5969b1596fcd0b66765ccaf`; `tests/test_market_data_sources.py` blob `c31280e93ebe33e86caf57ba0aa606a10b1dea2d`; `src/bot/market_data_quality.py` blob `74d81448a8676e04873dc23f3fa73c43524c55da`; `src/bot/risk_runtime.py` blob `4291375492486ca8845b574c73e6fa2d30923dcd`; `src/bot/paper_controller.py` blob `30296f0fc84523a387e5c9ed79cd1627ecd71b9d`.

## 1. The quorum helper does not enforce comparable instruments

`SourceLineage` stores `instrument` and `market_type`, but `assess_independent_quorum` never checks that selected observations share either value. It selects by freshness and disjoint upstream roots, then computes one median and maximum deviation across all selected prices.

Consequences if callers pass mixed observations:
- BTC/USD and BTC/USDT prices can be combined without an explicit FX/stablecoin conversion.
- Spot and perpetual-futures prices can be combined even though funding/basis differ.
- Different base assets can be counted toward one quorum if they are fresh and have disjoint lineage roots.
- Different venues/instruments with distinct contract definitions or multipliers can be compared as if prices were equivalent.

This is not merely a display issue: a median built from incomparable prices has no defensible interpretation as a reference price.

The function's docstring explains lineage independence but does not state that callers must pre-filter to one normalized instrument and market type. There is no `instrument` or `market_type` argument against which to validate the input set. Treat homogeneous input as an undocumented caller precondition at best, not a property enforced by the helper.

## 2. Duplicate source identity remains input-order dependent

The helper uses `unique.setdefault(source_id, observation)`. If two observations have the same provider/source ID but differ by revision, event time, payload hash or price, the first item wins. The selected result can therefore depend on iterable order. Existing test only passes the exact same object twice; it does not test conflicting duplicate revisions.

Recommended behavior: either reject conflicting duplicate source IDs, or choose a deterministic winner using a documented precedence rule (e.g. valid lineage + newest event time, revision and receive time), while retaining the excluded record and reason for audit. Never silently accept whichever item happens to arrive first.

## 3. Quorum status does not enforce dispersion

`QuorumAssessment.eligible` is based on source count only. The function reports `max_deviation_bps` but does not accept or enforce a maximum deviation threshold. The separate isolated wrapper prototype adds a threshold, but that wrapper is not imported by the active controller/risk path. Any eventual integration must require a policy-versioned dispersion bound and fail closed when deviation is missing or excessive.

## 4. Integration audit

A complete scan of all 60 Python modules under `src/bot/` found no production import or call of:
- `assess_independent_quorum`;
- `MarketDataObservation`;
- `QuorumAssessment`.

The module is used by its dedicated unit tests only. The active paper path instead accepts `MarketDataQualityReport`; that report binds one BTC/USD paper observation to a quality-checked Binance Spot BTCUSDT L2 sample and checks candle/trade/order-book freshness. `risk_runtime` validates that one report is bound to the exact observation. It does not evaluate independent provider quorum.

Provider clients for Binance, CoinGecko, DefiLlama, DexScreener, Hyperliquid and THORChain exist, but their existence does not establish that they provide comparable observations or feed the quorum. Some are not equivalent price sources for the same instrument. Do not infer quorum participation from provider availability.

Therefore GAP-006 remains an integration gap: multi-source lineage assessment is a standalone utility, not an active risk control. This is a conservative boundary, not evidence that the paper controller currently uses an unsafe multi-source median.

## 5. Required repair and test matrix — proposal only

Before integration:
1. Define canonical instrument identity: base asset, quote asset, venue/contract, market type, contract multiplier and settlement currency where applicable.
2. Require all observations in one quorum to match the exact canonical instrument and market type. For different quote currencies, require a separately sourced, fresh conversion rate and explicit normalization; otherwise reject.
3. Reject or deterministically resolve conflicting duplicate source IDs; persist all excluded observations and reasons.
4. Reject float-derived prices at the observation boundary; accept Decimal or canonical decimal strings.
5. Require a policy maximum dispersion threshold; missing, invalid or excessive deviation blocks new risk.
6. Version the source-lineage registry and retain upstream dependency roots. A vendor's declared lineage is metadata, not cryptographic proof.
7. Bind the exact normalized observation set, raw payload hashes, selected/excluded IDs, median, dispersion and policy version to the risk event and intent fingerprint.
8. Keep execution economics separate: target CEX synchronized order book or fresh DEX/THORChain quote determines executable price, not the quorum median.

Tests:
- mixed BTC/USD and BTC/USDT inputs are rejected unless explicit conversion normalization is supplied;
- spot + perpetual observations cannot share one quorum;
- two different base assets cannot form one quorum;
- contract multiplier/settlement mismatch is rejected;
- same source ID with conflicting revisions is rejected or deterministically resolved independent of input order;
- stale/future duplicate revision selection is deterministic;
- maximum deviation exactly at threshold, above threshold and missing deviation;
- unknown/correlated lineage does not inflate count;
- one provider outage and quorum recovery;
- exact normalized set and policy version are bound to risk event;
- end-to-end controller refuses new risk when quorum is missing, stale, incomparable or divergent.

## Decision and limitations

Do not wire the current helper into an execution authorization path until comparability, duplicate identity and dispersion are enforced. The helper is research-only today; its current lack of integration means these defects do not currently drive fills. No code, schema, migration, live account, Railway or production setting was changed. No end-to-end integration or PostgreSQL test was run.
