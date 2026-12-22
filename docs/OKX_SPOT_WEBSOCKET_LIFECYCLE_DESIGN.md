# OKX Spot WebSocket Lifecycle Design

**Status:** design baseline; implementation not yet enabled  
**Scope:** public, read-only OKX Spot BTC-USDT market data only  
**Related adapter:** `src/bot/okx_spot_adapter.py`

## Safety boundary

The protocol adapter remains a deterministic parser/state machine. It must not open sockets, manage credentials, submit orders, sign transactions, or authorize execution. A future lifecycle component may own a public WebSocket connection and pass decoded messages to the adapter, but it must remain read-only and must not be wired into trading or valuation decisions until source-quality review and explicit integration tests are complete.

No private channels, API keys, wallet access, order endpoints, or transaction paths are in scope.

## Endpoint and protocol facts verified against current OKX documentation

- Public endpoint: `wss://ws.okx.com/ws/v5/public` (default TLS port 443). OKX announced discontinuation of public WebSocket port 8443 for public internet on 2026-10-31; the previous explicit `:8443` URL is obsolete after that date.
- OKX documents that the connection may be closed when no data is pushed for more than 30 seconds and prescribes the text `ping`/`pong` heartbeat. The lifecycle must therefore implement the application heartbeat, not rely only on WebSocket control frames.
- For the documented JSON WebSocket V5 heartbeat, the client sends the literal text `ping` after a bounded receive-idle interval and expects the literal text `pong` in response. The documentation does not specify a server-initiated text `ping`; do not invent a response rule for one.
- WebSocket protocol-level Ping/Pong control frames are distinct from OKX's text heartbeat. The WebSocket library/transport is responsible for protocol-level control-frame handling; the supervisor's application heartbeat tracks only text `ping`/`pong`.
- Successful subscription acknowledgements include the matching `arg` channel/instrument; failures use an `event=error` response.
- Primary protocol reference: https://www.okx.com/docs-v5/en/#overview

## Connection state model

The lifecycle supervisor should expose explicit states and monotonic transitions:

1. `DISCONNECTED` — no active socket; no data may be emitted as live.
2. `CONNECTING` — opening the configured public endpoint.
3. `SUBSCRIBING` — sending the exact adapter subscription for `books` and `trades`.
4. `AWAITING_ACK` — waiting for successful acknowledgement of each requested channel/instrument pair.
5. `AWAITING_BOOK_SNAPSHOT` — subscriptions acknowledged, but the order book is not yet usable.
6. `LIVE` — a valid fresh book snapshot has been accepted; individual channel health remains separately tracked.
7. `DEGRADED` — socket is open but a channel is unhealthy, stale, silent, or awaiting recovery.
8. `STOPPING` / `STOPPED` — shutdown requested; no reconnect is permitted.

A successful subscription acknowledgement is not proof of market-data health. A connection is not book-live until the adapter accepts a fresh snapshot. Trade-channel health must be tracked separately from book-channel health.

## Subscription and message handling

- Send only `OKXSpotBTCUSDTAdapter.subscription_message()`; do not duplicate instrument/channel constants in the transport.
- Validate each acknowledgement against the exact requested channel and instrument. A negative acknowledgement, missing acknowledgement, duplicate unexpected acknowledgement, or timeout fails the session closed.
- Handle OKX JSON control events separately from data messages: `event=subscribe`, `event=error`, and `event=unsubscribe`. Handle the client-originated text heartbeat `pong` only while a matching text `ping` is outstanding.
- Do not interpret an arbitrary control message as market data. A server-initiated text `ping` is not part of the documented JSON V5 heartbeat contract and must not be answered based on an assumption.
- Decode JSON with strict error handling. Malformed frames must be counted and logged without exposing raw secrets (there should be no secrets in this public client).
- Route `books` messages only to `apply_book_message`; route `trades` messages only to `parse_trade_message`.
- Capture a timezone-aware receive timestamp immediately after frame receipt and pass that exact timestamp to the adapter.
- An invalid book message or sequence discontinuity invalidates the adapter book. Do not emit further L2 observations until a new valid WebSocket snapshot is accepted.
- Do not use REST order-book snapshots to bridge or repair OKX WebSocket sequence continuity. No such bridge is established by this design.
- Trade events may be independently parsed, but a healthy trade channel must never imply a healthy book channel (or vice versa).

## Liveness, timeout, and reconnect

- Follow OKX's documented application heartbeat: when no response message has arrived for a bounded interval below 30 seconds, send the literal text frame `ping` and require the literal text frame `pong` within a bounded deadline. Treat a missing pong as a failed session.
- Do not assume RFC/WebSocket control-frame ping/pong is a substitute for OKX's text heartbeat. A library may additionally use control frames, but OKX text heartbeat remains mandatory.
- Enforce an application receive-idle deadline. Text pong traffic alone must not count as market-data activity.
- Track last received frame, last valid book event, and last valid trade event separately. Enforce independent configurable idle deadlines for `books` and `trades`; successful text `pong` frames and unrelated channel traffic must not refresh either market-data deadline. A channel idle deadline breach fails the session closed and forces a clean reconnect/resnapshot.
- On disconnect, receive timeout, failed heartbeat, failed subscription acknowledgement, malformed control protocol, or unrecoverable transport error: invalidate the local book, mark channel health degraded, close the socket, and return to `DISCONNECTED`.
- Reconnect with capped exponential backoff and bounded random jitter. Reset backoff only after a stable, healthy session interval—not immediately after TCP/WebSocket connect.
- Cancellation and shutdown must interrupt backoff and socket receive promptly. Do not swallow `asyncio.CancelledError`.
- Ensure only one supervisor owns a given instrument/channel connection. No duplicate concurrent sessions for BTC-USDT.
- Downstream book/trade callbacks must be asynchronous and non-blocking. Bound each awaited callback with a configurable processing deadline; timeout or any callback exception is a failed session, invalidates the book, and reconnects with backoff. Propagate cancellation without converting it into a callback failure. A callback must not perform blocking CPU or synchronous I/O on the event loop; move such work to an executor or a separately bounded worker.
- Queueing, if introduced, must be bounded. Queue overflow is data loss: mark the affected channel degraded and restart/resynchronize rather than silently dropping events.

## Evidence and health semantics

- A book observation is eligible for downstream consideration only after a fresh snapshot and uninterrupted `seqId/prevSeqId` continuity.
- A trade observation is eligible only after its own parser and event-freshness checks.
- Record connection/session ID, state transitions, channel acknowledgement status, reconnect count, close/error category, last valid event times, and dropped/invalid frame counters.
- Never mark a source healthy based solely on socket-open state, subscription acknowledgement, ping/pong, or historical REST data.
- Preserve provider lineage and raw payload hashes produced by the adapter. Transport metadata must not overwrite provider identity.
- Existing quality gates remain fail-closed. No quorum, freshness, or source-independence threshold may be relaxed to make the new source appear healthy.

## Test plan before implementation is accepted

Use a fake WebSocket connector and injected clock/random source. CI must not depend on live OKX connectivity.

Required cases:

- connect failure and retry/backoff bounds;
- successful and negative subscription acknowledgements;
- missing, duplicated, mismatched, and unexpected acknowledgements;
- client-originated text ping/pong handling, transport-level control-frame handling by the WebSocket library, receive-idle timeout, and independent book/trade market-data idle deadlines (including proof that pong traffic cannot mask a silent channel);
- valid snapshot followed by contiguous updates;
- sequence gap, reset, malformed replacement snapshot, stale event, and future event invalidate the book;
- after invalidation, no L2 output before a new valid snapshot;
- trade parsing and trade-channel health remain independent of book health;
- malformed JSON/frame and queue overflow degrade the session;
- remote close and abrupt network loss reconnect safely;
- cancellation during connect, receive, and backoff stops promptly without reconnect;
- repeated start/stop is idempotent and does not leak tasks or sockets.

## Rollout gates

1. Keep this transport unconnected to production collectors and strategy/risk paths while implementing and testing it.
2. Pass deterministic unit tests and the complete repository CI on the exact branch HEAD.
3. Review OKX's current official protocol documentation for acknowledgement, heartbeat, and channel semantics before freezing transport behavior.
4. Run an isolated read-only soak test with persisted session diagnostics and no trading integration.
5. Audit data lineage, freshness, sequence continuity, reconnect behavior, and source independence before any downstream enablement.

Until all gates are met, the OKX adapter remains isolated and contributes no production signal or valuation evidence.
