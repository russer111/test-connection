# Market-data source resilience audit

Date: 2026-12-21
Scope: read-only audit of the BTC market-data quality gate and persisted-source quorum on PR #34.

## Confirmed findings

### 1. The BTC execution-quality evidence contract is Binance-specific

`src/bot/market_data_quality.py` currently accepts only `BTCUSDT`. Its quote-binding check requires all of the following:

- venue: `binance`
- source: `binance_spot_diff_depth`
- symbol: `BTCUSDT`
- quote currency: `USDT`

The parser also requires the flow order-book sample to identify Binance and the Binance diff-depth source. Consequently, a healthy alternate venue cannot currently satisfy this quality contract, even if it supplies a valid, fresh, synchronized BTC/USDT book and trade flow. The observed HTTP 451 therefore has no implemented order-book failover path in this gate.

This is not a reason to weaken the gate or to relabel an alternate feed as Binance. A source change must retain its actual venue, instrument, quote currency, event time, sequence identity, and provenance.

### 2. A provider-neutral lineage envelope already exists, but is not wired into execution quality

`market_data_sources.py` defines immutable `SourceLineage` and `MarketDataObservation` contracts for persisted spot-price observations. `MarketDataObservation` is price-centric: one positive price plus lineage, event/receive/persist times, raw-payload hash, and optional sequence/trade IDs. `assess_independent_quorum` rejects unknown lineage and overlapping upstream roots.

`paper_btc_observation_adapter.py` uses persisted source-version lineage for direct `ASSET/BTC` valuation quorum. This is appropriate for conservative BTC mark-to-market valuation. It does not establish executable liquidity, synchronized order-book continuity, or trade-flow coverage. In particular, the existing price observation must not be stretched to represent an L2 book or an aggregate-trade window.

The execution-quality gap has two parts. `MarketDataQualityReport` still parses Binance-specific status keys and hard-codes Binance identity when binding the quality-checked book quote. Separately, `api.py` currently labels the latest stored order-book sample as Binance when constructing flow-health output, while the persisted sample itself does not carry a complete immutable provider/endpoint/upstream provenance record. Thus the current source identity is partly inferred at the API boundary rather than proven by the stored observation. The generic price envelope is not yet a suitable source-of-truth contract for this evidence class.

### 3. Current failure behavior is conservative

When the required order-book or aggregate-trade evidence is absent or unhealthy, the quality report is blocked. The BTC valuation adapter also blocks when it cannot form the required independent direct-spot quorum. This fail-closed behavior should remain in place while provider diversity is developed.

## Required design before implementing failover

1. Add a distinct immutable evidence contract for L2 book samples and aggregate-trade windows. It must carry provider/source ID, `SourceLineage`, instrument, market type, quote asset where applicable, endpoint/method/version, event and receive times, sequence/trade identity, and canonical raw-payload hash. Keep the existing price-only `MarketDataObservation` contract for valuation quotes.
2. Persist this identity with each observation at collection time. API serializers must read the stored identity; they must not manufacture provider identity from the configured collector or symbol. Legacy rows without provenance remain readable for history but are ineligible for a healthy execution-quality report.
3. Keep source-specific adapters responsible for protocol details, sequence bridging, reconnects, and native timestamps. Normalize only after validating those source-specific invariants.
4. Bind a quality report to the exact selected observations and their immutable provenance. Validate source ID, provider, upstream roots, instrument, quote asset, endpoint/method/version, event and receive timestamps, sequence/update identity, and payload hash together.
5. Evaluate independent-source diversity using reviewed upstream roots. Two vendor names backed by the same exchange/API must not count as independent. Unknown lineage must not increase quorum.
6. Define explicit policies for each evidence type. A spot quote quorum may support valuation; an executable-liquidity gate additionally requires a fresh, synchronized L2 book and sufficiently complete trade flow. Do not mix the two.
7. On provider failure, timeout, stale heartbeat, sequence gap, crossed book, or lineage conflict: record the collection attempt and reason, mark the relevant evidence degraded, and block dependent signals. Never silently reuse stale samples or downgrade to a weaker evidence class.
8. Add deterministic tests for provider switch, provider outage, shared-upstream exclusion, unknown lineage, sequence gaps, timestamp skew, quote-currency mismatch, and recovery after a clean resubscription.

## Implementation status (2026-12-21)

The first provenance implementation is now present on the Draft PR branch:

- Binance Spot L2 samples receive a persisted provenance object at collection time. It records source ID, provider, venue, market type, instrument, quote currency, endpoint contract, upstream root, observation/receive timestamps, sequence ID, normalized-sample hash, and a separate provenance-metadata hash.
- The API reads provenance from the stored sample. It verifies both hashes, the stored sequence ID, instrument/quote identity, endpoint contract, observation timestamp, and receive-time freshness before reporting the sample healthy. It no longer assigns a healthy Binance identity solely from the requested symbol.
- Aggregate-trade records now have nullable provenance columns. New known Binance WS/REST rows record source ID, provider, spot market type, endpoint contract, upstream root, ingestion timestamp, and a provenance hash bound to the existing normalized trade payload hash. A REST-to-WS replay upgrade refreshes the provenance identity.
- Alembic revisions 0034_trade_source_provenance and 0035_trade_provenance_hash add the aggregate-trade fields. Existing rows are intentionally left NULL rather than backfilled with inferred lineage.
- The quality gate requires fresh, verified L2 and aggregate-trade provenance. Historical rows without provenance remain available for analytics but cannot satisfy the execution-quality gate. The quality report retains the checked provenance fields and binds the L2 quote to the provenance hashes.

### Verified CI follow-up

The latest GitHub Actions run for the current Draft PR #34 head, `96cd74f15d2c42acf3c92f988483218331364f02`, completed successfully on 2026-12-21:

- 920 tests passed across SQLite and PostgreSQL; one non-blocking Starlette/httpx deprecation warning was reported.
- Ruff passed.
- Shell and portal JavaScript syntax checks passed.
- Encrypted PostgreSQL backup, isolated restore, and remote-copy verification passed.
- Docker Compose validation, isolated DEMO Compose validation, isolated DEMO build/smoke test, and full Compose build/smoke test passed.
- All 14 primary workflow steps completed successfully.

Run: https://github.com/russer111/test-connection/actions/runs/50701953599

The preceding run `50700679878` also passed, but it tested the earlier head `81edd9196793c0a18e4b023d9ebf9a887121dc5e`. The current-head run above is the authoritative CI evidence for this draft revision.

The DEMO smoke test previously confirmed that Binance Spot WebSocket streams returned HTTP 451 in that CI environment. Order-book and aggregate-trade streams therefore remained degraded with no samples. The smoke test is a container/health check, not proof that all external data sources are available.

### Preliminary review of alternate public market-data APIs

Official vendor documentation confirms that several exchanges publish public L2 and trade feeds. These are candidates for a separate adapter, not yet approved or integrated:

| Venue | Public market-data interface | Relevant documented feed | Important protocol distinction |
|---|---|---|---|
| OKX Spot | `wss://ws.okx.com/ws/v5/public` | `books` and `trades` channels | Book snapshots and incremental updates use `seqId` / `prevSeqId`; the `trades` channel may aggregate multiple matches into one taker-order update. |
| Coinbase Advanced Trade | `wss://advanced-trade-ws.coinbase.com` | `level2` and `market_trades` channels | Public channels do not require authentication. Its common BTC product is BTC-USD, not BTC-USDT, so it cannot be substituted into a USDT quote gate without an explicit, separately verified conversion model. |
| Kraken Spot | `wss://ws.kraken.com/v2` | `book` and `trade` channels | L2 snapshots and updates carry CRC32 checksums; updates must be applied in sequence and checksum-validated. |

Official documentation reviewed:

- OKX API V5: https://www.okx.com/docs-v5/en/ (production public WebSocket URL, order-book sequence rules, and trade-channel aggregation semantics).
- Coinbase Advanced Trade WebSocket guide: https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/guides/websocket
- Kraken WebSocket v2 book: https://docs-legacy.kraken.com/api/docs/websocket-v2/book/

Initial engineering assessment:

- OKX is the most direct first candidate for a BTC/USDT failover because its documented public Spot book and trade channels use the same quote asset as the current Binance quality gate. This is only a protocol-fit assessment, not an access or reliability guarantee.
- Coinbase BTC-USD and Kraken BTC/USD must remain separate quote instruments unless a distinct USD/USDT conversion evidence path is explicitly modeled and quality-checked. No implicit 1:1 conversion is allowed.
- The OKX `trades` channel's aggregation semantics are not interchangeable with Binance `aggTrade` IDs or one-event-per-trade assumptions. Trade-flow coverage and aggressor-side calculations require an adapter-specific normalization contract and dedicated tests.
- Kraken's checksum validation and OKX's `seqId`/`prevSeqId` continuity rules require independent protocol implementations. The Binance snapshot-bridge algorithm must not be reused by relabeling the venue.
- Different exchange names alone do not prove independent lineage. Before any source is added to a quorum, record and review the exact official endpoint, upstream root, instrument semantics, terms/access conditions, and whether a shared data vendor or upstream is involved. No alternate venue is currently counted in the approved-source registry.

## Implementation boundary

- No live execution, exchange-account access, signing, or transaction submission.
- No credentials or Railway deployment/spend.
- No provider should be added to the approved-source registry until its upstream provenance, terms/access conditions, instrument semantics, and failure behavior have been reviewed.
- Do not claim that a second provider is independent until its upstream roots have been verified.
- Keep the existing Binance-specific contract intact until a provider-neutral replacement has equivalent or stronger tests; do not make a permissive fallback as a quick fix.

## Next engineering step

Implement the provider-neutral immutable L2/trade evidence contract without weakening the Binance adapter, then implement an isolated OKX Spot BTC-USDT adapter using OKX-native sequence and trade semantics. Keep the adapter read-only and independently testable. Do not wire it into a healthy execution-quality report or approved-source quorum until protocol tests, provenance review, regional connectivity checks, and source-switch/recovery tests pass. Keep BTC valuation quorum separate from executable-liquidity qualification.

### OKX adapter prototype (isolated; not approved for execution)

A separate branch now contains an initial read-only OKX Spot BTC-USDT protocol adapter and provider-neutral immutable evidence contracts:

- `src/bot/market_data_evidence.py` defines immutable L2-book and trade-message evidence envelopes with source lineage, instrument identity, event/receive/persist timestamps, sequence/trade identity, canonical payload SHA-256, and validation of price/quantity structure.
- `src/bot/okx_spot_adapter.py` parses only the public `books` and `trades` channels for `BTC-USDT`. It uses the official OKX public WebSocket endpoint and does not create sockets, use credentials, submit orders, or authorize execution.
- The book adapter requires a fresh WebSocket snapshot before updates, validates `prevSeqId == last seqId`, applies updates atomically, rejects crossed/empty books, and treats unchanged-sequence empty updates as liveness messages. Any in-scope malformed update, sequence gap, or sequence reset now invalidates and clears the local book; incremental updates remain blocked until a new WebSocket snapshot is accepted. `reset_book_state()` is also the explicit disconnect/reconnect boundary for a future socket owner. It intentionally ignores the deprecated checksum field.
- OKX REST `GET /api/v5/market/books` is documented as a public order-book snapshot endpoint, but the reviewed documentation does not establish a safe continuity bridge from its REST `seqId` to an already-running `books` WebSocket incremental stream. Therefore REST data must not seed or repair the WS book. Recovery is fail-closed: discard local depth, resubscribe, and wait for a new WS snapshot. A REST response may only be retained as separate, independently timestamped evidence until sequence parity is explicitly documented and tested.
- The trade adapter preserves OKX's `count` and explicitly labels the message as potentially aggregating multiple matches for one taker order. It does not expand one message into fabricated individual fills or claim Binance aggTrade ID equivalence.
- The adapter emits source identity `okx`, upstream root `okx.com`, instrument `BTC-USDT`, and endpoint-specific lineage. This declared root is provenance metadata, not yet an approved independent-source attestation.
- Deterministic tests cover snapshot initialization, normal update/removal, no-change heartbeat, update-before-snapshot, sequence gap, sequence reset, atomic malformed/crossed updates, instrument/sentinel validation, aggregated trade semantics, and read-only subscription shape.

Important limitations:
- This prototype is not wired into the production collector, persisted L2 sample schema, market-data quality report, or approved-source registry.
- It does not yet implement WebSocket connection/reconnect lifecycle, REST recovery, receive-age/future-skew policy, subscription acknowledgement handling, or end-to-end regional connectivity tests.
- A clean unit-test result cannot establish that OKX is reachable from the deployment region or that OKX is economically independent from every other source.
- No source switch, failover, or execution-quality upgrade is enabled. Binance's existing gate remains unchanged and fail-closed.

Official protocol references reviewed:
- OKX public WebSocket books sequencing and checksum deprecation: https://app.okx.com/docs-v5/en/
- OKX public trades channel aggregation semantics: https://my.okx.com/docs-v5/en/?language=python
- OKX API change log on checksum deprecation: https://app.okx.com/docs-v5/log_en/


### OKX book freshness and invalid-snapshot boundary

The isolated adapter now applies the following conservative rules before publishing an L2 observation:

- Both malformed snapshots and malformed incremental updates for the configured BTC-USDT `books` channel invalidate the in-memory book. A replacement snapshot is authoritative; if it is malformed or crossed, retaining the previously accepted book would hide that the stream's current state is unknown.
- The adapter enforces event-time freshness against the caller-supplied, timezone-aware receive time. Provisional defaults are a maximum event age of 5 seconds and a maximum future skew of 1 second. They are constructor-configurable so deployment-specific latency and clock behavior can be measured before tuning; they are not claims about OKX guarantees.
- Stale or excessively future-dated book messages are rejected and invalidate the in-scope book state. Naive receive timestamps remain rejected. The adapter does not silently clamp timestamps or reuse the prior book after a freshness failure.
- These limits are initial defensive defaults for the isolated parser only. Before any production collector integration, measure observed event-to-receive latency across the intended deployment region, validate host clock synchronization, and set policy from recorded distributions plus a safety margin. Freshness policy must remain fail-closed.

The adapter remains read-only and isolated: no socket lifecycle, collector wiring, source quorum approval, quality-gate substitution, or live execution is enabled.


### OKX trade-event freshness

The same configurable event-time policy now applies to the isolated OKX trade parser as to its L2 book parser. Stale or excessively future-dated trade messages are rejected before an aggregate-trade observation is emitted. This prevents delayed trade-flow evidence from being treated as current merely because it was received recently. The policy defaults remain provisional (5-second maximum age, 1-second future skew) and must be calibrated from measured regional latency and verified host clock synchronization before any collector integration.


## Follow-up implementation audit — 2026-12-21

This follow-up supersedes the earlier "Next engineering step" where the provider-neutral evidence contracts and isolated OKX parser are described as future work. They are now present on the Draft PR branch, but the end-to-end integration gap remains.

### Verified current state

- `market_data_evidence.py` contains frozen/slotted `L2BookObservation` and `AggregateTradeObservation` envelopes. L2 levels are normalized and stored as immutable `Decimal` pairs; the existing evidence tests explicitly verify normalization of string and integer inputs. The earlier concern that normalized values might not be retained is therefore resolved in the current code.
- `AggregateTradeObservation` preserves provider-specific metadata as immutable key/value pairs without imposing OKX fields on other providers. The OKX parser strictly validates its native `source`, `tradeId`, and `count` fields and preserves the aggregation semantics rather than fabricating individual fills.
- `okx_spot_adapter.py` is a protocol parser/state machine only. It emits provider-neutral observations after enforcing OKX-native sequence and freshness rules. It does not own a WebSocket connection, reconnect loop, subscription acknowledgements, collector lifecycle, or persistence.
- `orderbook_stream.py` remains a separate Binance Spot implementation. It bridges a REST snapshot to buffered WebSocket diff-depth updates using Binance update IDs, validates strict decimal-string wire values, applies updates atomically, and discards the session on sequence or protocol errors. Its sequence model must not be reused for OKX.
- `collector.py` currently persists Binance order-book samples through the existing metrics/provenance JSON path. It does not yet convert the stream output into the canonical `L2BookObservation` contract or persist a provider-neutral typed observation.
- `market_data_quality.py` still deliberately requires the Binance BTCUSDT identity and Binance-specific endpoint/upstream provenance when binding a healthy book quote. An OKX observation cannot satisfy this contract today. This is a conservative limitation, not a failover feature.
- The persisted `order_book_samples` table has a JSON payload and sequence/sample columns, but provider-neutral typed L2 evidence is not yet a first-class persisted record with its own immutable source identity and lifecycle.
- The provider-neutral contract and isolated OKX parser are not evidence that OKX is independently operated from all other data services. The `okx.com` upstream root is recorded metadata and still requires a separate independence review before it can count toward a quorum.

### Integration boundary and next work

1. Keep the existing Binance health gate unchanged and fail-closed while designing a versioned persistence path for canonical L2 observations. Do not silently backfill legacy samples with inferred source identity.
2. Add explicit adapter-to-contract conversion tests for Binance and OKX, preserving native event time, receive time, sequence identity, instrument and quote asset, endpoint lineage, and raw-payload hash.
3. Give OKX its own bounded WebSocket session owner: subscription acknowledgement validation, heartbeat/liveness deadlines, cancellation cleanup, reconnect backoff, and a mandatory fresh WS snapshot after every reconnect or invalidation. Do not use REST snapshots to repair WS sequence continuity without documented proof.
4. Persist the canonical observation and its provenance atomically with the corresponding sample. API and quality serializers must read stored identity rather than infer it from collector configuration or a symbol.
5. Only after persistence and lifecycle tests pass, design a multi-source quality policy that distinguishes (a) valuation/reference-price corroboration from (b) executable L2 liquidity and trade-flow qualification. Independent-source selection must use reviewed upstream roots and compatible quote currencies.
6. Add failure/recovery tests for provider switch, stale/future timestamps, sequence gap, malformed snapshot, disconnect/reconnect, shared-upstream exclusion, unknown lineage, and quote-currency mismatch. No alternate provider is eligible until those tests and regional connectivity evidence are reviewed.

No production failover, approved-source registration, execution authorization, or live trading is enabled by this follow-up.


### Additional adapter-to-evidence contract findings — 2026-12-21

A focused read of the current Binance collector and canonical L2 contract identified two details that must be resolved before writing the adapter:

1. **Hash semantics are not yet aligned.** The Binance collector hashes the serialized `analyze_order_book()` metrics payload and stores that digest as `evidence_provenance.payload_sha256`. This is a hash of a derived normalized sample, not the original exchange wire payload. The canonical `L2BookObservation.raw_payload_sha256` name explicitly promises a raw-payload digest. The adapter must not copy the normalized-sample digest into that field. Preserve distinct fields for (a) raw REST snapshot + WS update evidence (or a precisely defined canonical raw-event bundle) and (b) the normalized book image hash. If retaining raw wire payloads is intentionally out of scope, rename/define the digest semantics rather than mislabeling it as raw.
2. **Receive-time semantics are not yet aligned.** `BinanceOrderBookStream` currently exports the last applied exchange event timestamp and a later `sampled_at`, but it does not expose the local receive timestamp of the event that produced the current book image. `run_order_book_symbol()` sets provenance `received_at` when the sample callback runs. That is a persistence/sample-callback timestamp, not a proven network receive timestamp. The canonical envelope requires distinct event and receive timestamps. Add receive-time capture at the WebSocket receive boundary and carry the timestamp of the latest applied update into the sample. Keep sample creation and persistence timestamps separate.
3. **Snapshot-bridge provenance must be explicit.** A synchronized Binance book is built from a REST snapshot plus one or more buffered WS diff-depth events. A digest of only the latest WS event, or only the resulting metrics, cannot fully identify the evidence used to create the image. Define a bounded, deterministic bridge-evidence identity: snapshot endpoint and snapshot update ID, the accepted bridging update range, latest applied update ID, and hashes/identities of the raw snapshot and relevant WS updates (or an explicitly versioned canonical bridge digest). Do not claim a single raw payload hash represents the entire reconstructed book without defining that bundle.

These are contract-semantics issues, not reasons to loosen current health checks. The current Binance-specific quality gate remains unchanged. The next code change should first add receive-time and bridge-evidence capture with deterministic tests; only then should the collector construct `L2BookObservation`. Persistence integration follows after the evidence identity is unambiguous.



### Binance L2 evidence checkpoint implementation — 2026-12-21

The receive-time and snapshot-bridge work described above has now been implemented and exercised in the collector/storage path. The earlier "next code change" items are resolved for the current Binance Spot path, with the following explicit boundaries:

- The WS receiver captures local UTC receive time and SHA-256 of the original received frame bytes before JSON decoding. The latest applied frame hash remains distinct from the reconstructed-book evidence digest.
- The REST snapshot is identified by a versioned SHA-256 over its canonical JSON response object. This is **not** a digest of raw HTTP response bytes; transport-level raw snapshot bytes are not retained.
- The bridge evidence digest uses a versioned seed from the canonical snapshot-object digest and an ordered chain of applied WS-frame digests. Stale/duplicate frames that do not alter the local book are not included.
- Each persisted typed L2 record now uses schema version 2 and carries the snapshot digest, prior checkpoint digest, ordered applied-event digests since that checkpoint, normalized book-image digest, snapshot/bridge/latest update IDs, cumulative applied-event count, latest raw-frame digest, and current evidence digest. The checkpoint digest binds both the recomputed event-chain segment and the canonical normalized book image.
- Storage recomputes each checkpoint segment digest before insert. A non-initial segment must link to the latest persisted L2 evidence digest for that symbol. A new snapshot starts a new evidence chain. The stream caps a single unpersisted segment at 5,000 applied frames and fails the session closed if that bound is exceeded.
- The typed observation remains embedded in the existing `order_book_samples.payload` JSON record; it is not yet a separate relational L2 evidence table. Sample and typed observation are persisted atomically as one row.
- The stored digest chain makes the recorded hash sequence reproducible and detects accidental or unauthorized changes to the recorded checkpoint inputs. It does **not** prove that the exchange originated those bytes, nor can a reviewer reconstruct the exact raw snapshot/WS payloads from hashes alone because raw payload retention is not enabled. Treat this as tamper-evident metadata, not a cryptographic source-authenticity proof.
- The existing Binance-only quality gate is unchanged. No OKX failover/quorum eligibility, execution permission, or live trading is enabled.

Tests cover stream-side checkpoint recomputation, strict typed-record validation, tampered segment rejection, and sequential checkpoint linkage. CI evidence must be tied to the exact final commit before this implementation is marked verified.


### Storage and lineage follow-up — 2026-12-21

A subsequent audit of the typed L2 persistence boundary and migration history confirms:

1. **Atomic persistence exists, but it is JSON-backed.** The typed observation is validated and written in the same `order_book_samples` row as its derived sample. The current schema already has a JSON payload column (migration `0007_orderbook_samples`); a separate relational evidence table would require a deliberate schema/API migration and is not necessary merely to preserve the current typed record. Keep the existing atomic path until query, retention, indexing, and cross-provider requirements justify a normalized table.
2. **Checkpoint continuity is enforced at insert.** The first checkpoint in a session is seeded from that session's snapshot digest. Subsequent checkpoint segments must name the prior persisted evidence digest for the same symbol. The storage layer recomputes the segment chain and normalized-book digest before accepting the record. A reconnect/new snapshot intentionally starts a new evidence chain; it must not be mistaken for continuity across sessions.
3. **Lineage vocabulary needs a canonical boundary.** The typed `SourceLineage` uses the stable root ID `exchange:binance`, while the legacy `evidence_provenance.upstream_roots` field currently stores `binance.com`. These values can describe the same upstream but are not interchangeable identifiers. Do not compare or union these fields directly in quorum logic. Before any multi-provider quorum consumes both formats, introduce an explicit, versioned normalization/mapping to canonical root IDs and test that aliases cannot create false independent votes. Preserve the legacy field for historical compatibility until its consumers and migration path are audited.
4. **No dedicated L2 relational table is currently required.** The existing JSON payload is the active durable representation, and the typed schema validator rejects unknown/missing fields. Any future table should be introduced only with a migration, dual-read/round-trip tests, backfill policy, and a rollback-safe deployment plan; do not silently change the current JSON contract.

Current disposition: retain the fail-closed Binance-only path; do not enable source quorum or alternate-provider failover based on the legacy domain field. Next work should audit every consumer of `upstream_roots` and define the canonical lineage registry before changing persisted identifiers.


### Canonical upstream-root registry audit — 2026-12-21

A read-only audit of all current lineage paths narrows the earlier naming concern and identifies the next safe design boundary:

- The provider-neutral quorum module consumes `SourceLineage.upstream_ids` only. It normalizes case/whitespace and excludes observations with overlapping root strings, but it does not resolve aliases or validate roots against a canonical registry.
- The BTC valuation evidence path reads immutable `market_source_versions` metadata. The entry hash proves that the stored declaration has not changed relative to its recorded hash; it does not prove that the declared upstream IDs are canonical or factually correct. `record_source_version()` currently accepts any non-empty root strings.
- The Binance market-flow quality path is a separate legacy contract. Its strict checks require exactly `binance.com` for both trade and order-book provenance, and API serialization preserves that vocabulary. It must not be changed to `exchange:binance` as part of this audit: doing so would alter a working fail-closed contract and its historical interpretation.
- The Binance typed L2 envelope uses `exchange:binance` to identify the underlying exchange root. This is a separate typed lineage contract, not currently fed directly into the legacy market-flow quality gate.
- No single canonical root registry or alias-resolution layer is currently enforced across these contracts. Therefore the values `binance.com` and `exchange:binance` must not be assumed equivalent by string comparison, nor should both be counted as separate roots.

**Decision:** do not normalize persisted values in place and do not loosen any current quality check. Before multi-provider quorum or cross-contract lineage aggregation is enabled, introduce a versioned canonical-root registry with reviewed alias mappings, provider/source-version binding, explicit unknown-root rejection, and migration/compatibility tests. Until then, keep the BTC valuation quorum isolated to its own registered source-version lineage and keep the Binance market-flow gate on its existing legacy identifier. No source is added to an approved allowlist by this documentation change.


## Canonical lineage enforcement in BTC quorum — 2026-12-21

The separate canonical-root registry foundation is now connected to the read-only BTC
observation adapter and paper valuation collector. The integration is intentionally
fail-closed and does not change legacy Binance market-flow quality requirements.

- Each persisted observation is first checked against the immutable source-version
  entry hash. A failed integrity check is excluded before lineage resolution.
- The adapter then resolves the exact `source_id`, `source_version`, `provider_id`,
  and every declared upstream root against the explicitly supplied
  `CanonicalRootRegistry`.
- Missing registry, unknown roots, unapproved aliases, and mismatched provider/version
  bindings exclude the observation. There is no raw-root pass-through.
- Quorum selection receives canonical root IDs only. Declared roots remain attached
  separately for audit, so the normalization is not destructive.
- BTC valuation requires every constituent to carry the same registry version and
  SHA-256 digest; canonical root identifiers must be namespaced and unique, and the
  aggregate quote root set must equal the union of constituent roots.
- The collector will not persist a position-bearing valuation if no registry is
  supplied or the canonicalized quorum is incomplete. Cash-only BTC portfolios do
  not need external quote evidence.
- The implementation does not supply or approve any production registry mapping.
  Synthetic test fixtures verify that `binance.com` and `exchange:binance` collapse
  to one root when, and only when, an explicit reviewed alias mapping is provided.
- Registry snapshots are currently passed as immutable in-memory objects. Persisting
  registry snapshots and pinning their version/digest directly to source-version rows
  remains a future hardening task. The valuation evidence itself records the exact
  registry version/digest used.

This is lineage canonicalization, not proof of truthful data or operational
independence. Approved source IDs remain a separate control; alias registration
never approves a source for use.


## BTC quorum dispersion-policy ceiling — 2026-12-22

The BTC quorum dispersion threshold is a risk-policy input, not a value that may be widened without bound by a caller. The observation adapter now rejects non-finite, non-positive, or greater-than-10,000-basis-point thresholds. The BTC snapshot persistence boundary and historical read verifier independently enforce the same upper ceiling before accepting the reported quorum median and dispersion. This ceiling is a hard sanity bound; it does not authenticate the operator's chosen threshold or replace a future versioned, controlled policy registry. The selected threshold remains recorded with each valuation for audit and replay.
