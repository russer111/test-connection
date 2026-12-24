from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.storage import MarketStore


@pytest.mark.asyncio
async def test_btc_candles_round_trip_and_upsert():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    candle = {
        "symbol": "BTCUSDT",
        "interval": "1d",
        "open_time": datetime(2026, 12, 16, tzinfo=UTC),
        "close_time": datetime(2026, 12, 16, 23, 59, tzinfo=UTC),
        "open": Decimal("64000"),
        "high": Decimal("66000"),
        "low": Decimal("63500"),
        "close": Decimal("65000"),
        "volume": Decimal("12.5"),
        "quote_volume": Decimal("800000"),
        "trades": 100,
        "source": "test",
    }
    await store.save_btc_candles([candle])
    await store.save_btc_candles([{**candle, "close": Decimal("65100")}])
    rows = await store.get_btc_candles()
    assert len(rows) == 1
    assert rows[0].close == Decimal("65100.0000000000")
    await store.close()


@pytest.mark.asyncio
async def test_thorchain_pool_snapshot_round_trip():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.save_pool_snapshots([{
        "asset": "BTC.BTC",
        "status": "Available",
        "assetDepth": "123456",
        "runeDepth": "789012",
        "assetPriceUSD": "65000",
        "liquidityInUSD": "1000000",
        "volume24h": "250000",
    }])
    rows = await store.get_pool_snapshots("BTC.BTC")
    assert len(rows) == 1
    assert rows[0].asset_depth == Decimal("123456.0000000000")
    await store.close()


@pytest.mark.asyncio
async def test_midgard_historical_depth_buckets_are_persisted_idempotently():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    interval = {
        "startTime": "1797379200000",
        "endTime": "1797465600000",
        "assetDepth": "123456",
        "runeDepth": "789012",
        "assetPriceUSD": "65000",
    }
    await store.save_pool_history("BTC.BTC", [interval])
    await store.save_pool_history("BTC.BTC", [interval])
    rows = await store.get_pool_snapshots("BTC.BTC")
    assert len(rows) == 1
    assert rows[0].asset_price_usd == Decimal("65000.0000000000")
    await store.close()


@pytest.mark.asyncio
async def test_service_heartbeat_tracks_startup_and_success():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.update_service_heartbeat("market_collector", "starting", started=True)
    await store.update_service_heartbeat("market_collector", "healthy", mark_success=True)
    heartbeat = await store.get_service_heartbeat("market_collector")
    assert heartbeat is not None
    assert heartbeat.status == "healthy"
    assert heartbeat.last_success_at is not None
    assert heartbeat.last_heartbeat_at >= heartbeat.started_at
    await store.close()



@pytest.mark.asyncio
async def test_news_items_upsert_and_filter_by_severity_and_tag():
    from datetime import UTC, datetime
    from bot.news import NewsSource, parse_feed

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    source = NewsSource("thor", "THORChain", "https://example.com/feed", "protocol_primary", "primary")
    payload = b"""<rss><channel><item><title>THORChain critical vulnerability exploit</title>
    <link>https://example.com/incident</link><pubDate>Wed, 17 Dec 2026 10:00:00 GMT</pubDate>
    <description>Security breach</description></item></channel></rss>"""
    items = parse_feed(payload, source, datetime.now(UTC))
    assert await store.save_news_items(list(items)) == 1
    assert await store.save_news_items(list(items)) == 1
    all_items = await store.get_news_items()
    critical = await store.get_news_items(severity="critical_review")
    tagged = await store.get_news_items(tag="THORCHAIN")
    incidents = await store.get_recent_high_priority_news(hours=24)
    assert len(all_items) == len(critical) == len(tagged) == len(incidents) == 1
    assert all_items[0].trust_tier == "primary"
    await store.close()



@pytest.mark.asyncio
async def test_news_source_health_preserves_last_success_after_failed_poll():
    from datetime import UTC, datetime, timedelta
    from bot.news import NewsSourceResult

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime.now(UTC)
    latest_published = now - timedelta(minutes=3)
    success = NewsSourceResult(
        source_id="thor", source_name="THORChain", source_type="protocol_primary",
        trust_tier="primary", status="healthy", attempted_at=now - timedelta(minutes=1),
        http_status=200, item_count=5, latest_published_at=latest_published,
        error_code=None,
    )
    failure = NewsSourceResult(
        source_id="thor", source_name="THORChain", source_type="protocol_primary",
        trust_tier="primary", status="error", attempted_at=now,
        http_status=503, item_count=0, latest_published_at=None,
        error_code="HTTPStatusError",
    )
    assert await store.save_news_source_health([success]) == 1
    assert await store.save_news_source_health([failure]) == 1
    delayed_success = NewsSourceResult(
        source_id="thor", source_name="THORChain", source_type="protocol_primary",
        trust_tier="primary", status="healthy", attempted_at=now - timedelta(minutes=2),
        http_status=200, item_count=9, latest_published_at=now,
        error_code=None,
    )
    assert await store.save_news_source_health([delayed_success]) == 0
    rows = await store.get_news_source_health()
    assert len(rows) == 1
    row = rows[0]
    def as_utc(value):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    assert row.last_status == "error"
    assert as_utc(row.last_attempt_at) == failure.attempted_at
    assert as_utc(row.last_success_at) == success.attempted_at
    assert as_utc(row.last_error_at) == failure.attempted_at
    assert row.last_http_status == 503
    assert row.last_success_item_count == 5
    assert as_utc(row.latest_published_at) == latest_published
    assert row.last_error_code == "HTTPStatusError"
    await store.close()


@pytest.mark.asyncio
async def test_high_priority_news_alert_is_only_claimed_after_delivery():
    from datetime import UTC, datetime
    from bot.news import NewsSource, parse_feed

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    source = NewsSource("thor", "THORChain", "https://example.com/feed", "protocol_primary", "primary")
    payload = b"""<rss><channel><item><title>THORChain exploit and security breach</title>
    <link>https://example.com/alert</link><pubDate>Wed, 17 Dec 2026 10:00:00 GMT</pubDate>
    <description>Critical exploit incident.</description></item></channel></rss>"""
    items = parse_feed(payload, source, datetime.now(UTC))
    await store.save_news_items(list(items))
    pending = await store.get_unalerted_news_items()
    assert len(pending) == 1
    await store.mark_news_item_alerted(pending[0].id)
    assert await store.get_unalerted_news_items() == []
    stored = await store.get_news_items()
    assert stored[0].alerted_at is not None
    await store.close()


@pytest.mark.asyncio
async def test_protection_snapshots_are_persisted_and_deduplicated():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    snapshot = {
        "schema_version": "1.0",
        "generated_at": datetime(2026, 12, 17, tzinfo=UTC).isoformat(),
        "state": "blocked_incomplete_inputs",
        "inputs": {"bitcoin_1m": {"status": "healthy", "observed_at": "2026-12-17T00:00:00+00:00", "age_seconds": 5}},
        "missing_inputs": ["portfolio_exposure"],
        "new_risk_allowed": False,
        "execution_authorized": False,
    }
    first_id = await store.record_protection_snapshot(snapshot)
    second_id = await store.record_protection_snapshot({
        **snapshot,
        "generated_at": datetime(2026, 12, 17, 0, 1, tzinfo=UTC).isoformat(),
        "inputs": {"bitcoin_1m": {"status": "healthy", "observed_at": "2026-12-17T00:00:00+00:00", "age_seconds": 65}},
    })
    events = await store.get_protection_events()
    assert first_id == second_id
    assert len(events) == 1
    assert events[0].state == "blocked_incomplete_inputs"
    assert events[0].payload["execution_authorized"] is False
    await store.close()


@pytest.mark.asyncio
async def test_latest_pool_snapshot_can_be_filtered_to_btc_pool():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.save_pool_snapshots([
        {"asset": "ETH.ETH", "status": "Available", "liquidityInUSD": "2000000"},
        {"asset": "BTC.BTC", "status": "Available", "liquidityInUSD": "1000000"},
    ])
    latest_btc = await store.get_latest_pool_snapshot(pool="BTC.BTC")
    assert latest_btc is not None
    assert latest_btc.pool == "BTC.BTC"
    await store.close()


@pytest.mark.asyncio
async def test_stablecoin_price_observations_round_trip_latest_quote():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    observed = datetime.now(UTC)
    await store.save_stablecoin_prices([
        {
            "symbol": "USDC",
            "name": "USD Coin",
            "price_usd": Decimal("0.9998"),
            "observed_at": observed,
            "source": "test",
        }
    ])
    rows = await store.get_latest_stablecoin_prices(["USDC", "USDT"])
    assert len(rows) == 1
    assert rows[0].symbol == "USDC"
    assert rows[0].price_usd == Decimal("0.999800000000")
    await store.close()


@pytest.mark.asyncio
async def test_pool_snapshot_query_can_separate_historical_buckets_from_live_snapshots():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.save_pool_snapshots([{
        "asset": "BTC.BTC",
        "status": "Available",
        "assetDepth": "1",
        "runeDepth": "2",
        "assetPriceUSD": "65000",
        "liquidityInUSD": "100000",
    }])
    await store.save_pool_history("BTC.BTC", [{
        "endTime": "1797465600000",
        "assetDepth": "3",
        "runeDepth": "4",
        "assetPriceUSD": "66000",
    }])
    all_rows = await store.get_pool_snapshots("BTC.BTC")
    history = await store.get_pool_snapshots("BTC.BTC", source="thorchain_midgard_history")
    live = await store.get_pool_snapshots("BTC.BTC", source="thorchain_midgard")
    assert len(all_rows) == 2
    assert len(history) == 1
    assert history[0].asset_depth == Decimal("3.0000000000")
    assert len(live) == 1
    await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_sequence", [True, 987.5, " 987 ", "+987", "-1"])
async def test_order_book_storage_rejects_noncanonical_sequence_id(invalid_sequence):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="sequence ID"):
        await store.save_order_book_sample("BTCUSDT", {
            "sampled_at": datetime.now(UTC).isoformat(),
            "lastUpdateId": invalid_sequence,
        })
    assert await store.get_order_book_samples("BTCUSDT", hours=1) == []
    await store.close()


@pytest.mark.asyncio
async def test_order_book_sample_round_trip_and_history():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime.now(UTC)
    payload = {
        "sampled_at": now.isoformat(),
        "lastUpdateId": 987,
        "data_status": "sequence_synchronised",
        "spread_bps": 2.5,
        "depth_usd": {"0.5": {"bid_usd": 100000, "ask_usd": 90000}},
        "l2_observation": {
            "schema_version": 2,
            "source_id": "binance_spot_l2",
            "provider_id": "binance",
            "upstream_ids": ["exchange:binance"],
            "instrument": "BTCUSDT",
            "market_type": "spot",
            "endpoint": "binance_spot_ws_diff_depth+rest_depth_snapshot",
            "base_asset": "BTC",
            "quote_asset": "USDT",
            "event_time": now.isoformat(),
            "received_at": now.isoformat(),
            "sequence_id": "987",
            "bids": [["100", "2.5"], ["99", "4"]],
            "asks": [["101", "3"], ["102", "5"]],
            "raw_payload_sha256": "a" * 64,
            "evidence_sha256": "d0dbe7683efc21aeb2196b2e6af019fedbcb58b78ebbca5927d5b1cb731a59ce",
            "evidence_hash_semantics": "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3",
            "snapshot_payload_sha256": "c" * 64,
            "normalized_book_sha256": "ecbb3c342a362977b7487bc511139eb67a38a62b4ef995e4cf68f6bd69e0a57b",
            "previous_evidence_sha256": "21eb245820997c5170a5a6ec08f850e5651d6b5feefbd12efed70f3b2a644f6c",
            "event_payload_sha256": ["a" * 64],
            "snapshot_update_id": 986,
            "first_update_id": 987,
            "latest_update_id": 987,
            "applied_event_count": 1,
        },
    }
    await store.save_order_book_sample("BTCUSDT", payload)
    latest = await store.get_latest_order_book_sample("BTCUSDT")
    history = await store.get_order_book_samples("BTCUSDT", hours=1)
    assert latest is not None
    assert latest.last_update_id == 987
    assert latest.data_status == "sequence_synchronised"
    assert latest.payload["spread_bps"] == 2.5
    restored = latest.payload["l2_observation"]
    assert restored["source_id"] == "binance_spot_l2"
    assert restored["instrument"] == "BTCUSDT"
    assert restored["sequence_id"] == "987"
    assert restored["bids"] == [["100", "2.5"], ["99", "4"]]
    assert restored["asks"] == [["101", "3"], ["102", "5"]]
    assert restored["raw_payload_sha256"] == "a" * 64
    assert restored["evidence_sha256"] == (
        "d0dbe7683efc21aeb2196b2e6af019fedbcb58b78ebbca5927d5b1cb731a59ce"
    )
    assert restored["evidence_hash_semantics"] == (
        "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3"
    )
    assert len(history) == 1
    assert history[0].payload["l2_observation"] == restored
    assert await store.prune_order_book_samples(retention_days=30) == 0
    await store.close()



@pytest.mark.asyncio
async def test_order_book_storage_links_consecutive_l2_evidence_checkpoints():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime.now(UTC)
    first_digest = "d55f62247ac3f6884f02c71a90d3209412ecd82dee84e6de85157f1736bf36ca"
    second_digest = "d195595fcb3a9f71f5837c94a42182bef1a2a3bf4086ee84a31ad85666b1ba4d"
    seed = "21eb245820997c5170a5a6ec08f850e5651d6b5feefbd12efed70f3b2a644f6c"
    first = {
        "sampled_at": now.isoformat(), "lastUpdateId": 987,
        "l2_observation": {
            "schema_version": 2, "source_id": "binance_spot_l2",
            "provider_id": "binance", "upstream_ids": ["exchange:binance"],
            "instrument": "BTCUSDT", "market_type": "spot",
            "endpoint": "binance_spot_ws_diff_depth+rest_depth_snapshot",
            "base_asset": "BTC", "quote_asset": "USDT",
            "event_time": now.isoformat(), "received_at": now.isoformat(),
            "sequence_id": "987", "bids": [["100", "2"], ["99", "4"]],
            "asks": [["101", "3"], ["102", "5"]],
            "raw_payload_sha256": "a" * 64, "evidence_sha256": first_digest,
            "evidence_hash_semantics": "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3",
            "snapshot_payload_sha256": "c" * 64,
            "normalized_book_sha256": "15c9314dbcaaf1af60aab695eda80c55a875a944b2cf8929eeee64c66354f6d1",
            "previous_evidence_sha256": seed,
            "event_payload_sha256": ["a" * 64], "snapshot_update_id": 986,
            "first_update_id": 987, "latest_update_id": 987, "applied_event_count": 1,
        },
    }
    await store.save_order_book_sample("BTCUSDT", first)
    second_time = now + timedelta(seconds=1)
    second = {
        "sampled_at": second_time.isoformat(), "lastUpdateId": 988,
        "l2_observation": {
            **first["l2_observation"],
            "event_time": second_time.isoformat(), "received_at": second_time.isoformat(),
            "normalized_book_sha256": "411d87bfcf6e0dedaf8ddf778030c6caf6f7a788f9a96a154e1e7b623f65a1c3",
            "sequence_id": "988", "raw_payload_sha256": "d" * 64,
            "evidence_sha256": second_digest, "previous_evidence_sha256": first_digest,
            "event_payload_sha256": ["d" * 64], "latest_update_id": 988,
            "applied_event_count": 2,
        },
    }
    await store.save_order_book_sample("BTCUSDT", second)
    history = await store.get_order_book_samples("BTCUSDT", hours=1)
    assert len(history) == 2
    assert history[1].payload["l2_observation"]["previous_evidence_sha256"] == first_digest
    await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutate",
    [
        lambda item: item.update(sequence_id="988"),
        lambda item: item.update(raw_payload_sha256="not-a-digest"),
        lambda item: item.update(received_at="2026-12-20T00:00:00+00:00"),
        lambda item: item.update(bids=[["100", "2"], ["101", "1"]]),
        lambda item: item.update(asks=[["100", "2"]]),
        lambda item: item.update(upstream_ids=[]),
        lambda item: item.update(provider_id="unknown"),
        lambda item: item.update(upstream_ids=["exchange:other"]),
        lambda item: item.update(base_asset="ETH"),
        lambda item: item.update(sequence_id="+987"),
        lambda item: item.update(event_payload_sha256=["d" * 64]),
        lambda item: item.update(normalized_book_sha256="d" * 64),
        lambda item: item.update(previous_evidence_sha256="d" * 64),
        lambda item: item.update(applied_event_count=True),
        lambda item: item.update(bids=[[100, "2"]]),
    ],
)
async def test_order_book_storage_rejects_invalid_typed_l2_evidence(mutate):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime.now(UTC)
    observation = {
        "schema_version": 2, "source_id": "binance_spot_l2",
        "provider_id": "binance", "upstream_ids": ["exchange:binance"],
        "instrument": "BTCUSDT", "market_type": "spot",
        "endpoint": "binance_spot_ws_diff_depth+rest_depth_snapshot",
        "base_asset": "BTC", "quote_asset": "USDT",
        "event_time": now.isoformat(), "received_at": now.isoformat(),
        "sequence_id": "987", "bids": [["100", "2.5"], ["99", "4"]],
        "asks": [["101", "3"], ["102", "5"]],
        "raw_payload_sha256": "a" * 64,
        "evidence_sha256": "d0dbe7683efc21aeb2196b2e6af019fedbcb58b78ebbca5927d5b1cb731a59ce",
        "evidence_hash_semantics": "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3",
        "snapshot_payload_sha256": "c" * 64,
        "normalized_book_sha256": "ecbb3c342a362977b7487bc511139eb67a38a62b4ef995e4cf68f6bd69e0a57b",
        "previous_evidence_sha256": "21eb245820997c5170a5a6ec08f850e5651d6b5feefbd12efed70f3b2a644f6c",
        "event_payload_sha256": ["a" * 64], "snapshot_update_id": 986,
        "first_update_id": 987, "latest_update_id": 987,
        "applied_event_count": 1,
    }
    mutate(observation)
    with pytest.raises(ValueError):
        await store.save_order_book_sample("BTCUSDT", {
            "sampled_at": now.isoformat(), "lastUpdateId": 987,
            "data_status": "sequence_synchronised", "l2_observation": observation,
        })
    assert await store.get_order_book_samples("BTCUSDT", hours=1) == []
    await store.close()

@pytest.mark.asyncio
async def test_copy_trader_profile_snapshot_is_append_only_and_forced_unverified():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    snapshot = {
        "venue": "okx",
        "unique_code": "ABCDEF0123456789",
        "inst_type": "SWAP",
        "source": "okx_public_copytrading_profile",
        "observed_at": datetime(2026, 12, 17, tzinfo=UTC).isoformat(),
        "trust_tier": "A",
        "ranking_eligible": True,
        "stats": {"win_ratio": "0.65"},
    }
    assert await store.save_copy_trader_snapshot(snapshot) is True
    assert await store.save_copy_trader_snapshot(snapshot) is False
    rows = await store.get_copy_trader_snapshots("okx", "ABCDEF0123456789")
    assert len(rows) == 1
    assert rows[0].trust_tier == "B"
    assert rows[0].ranking_eligible is False
    assert rows[0].payload["ranking_eligible"] is False
    assert rows[0].payload["stats"]["win_ratio"] == "0.65"
    await store.close()



@pytest.mark.asyncio
async def test_copy_trader_snapshot_rejects_naive_timestamp_and_oversized_identity():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    base = {
        "venue": "okx",
        "unique_code": "ABCDEF0123456789",
        "inst_type": "SWAP",
        "source": "okx_public_copytrading_profile",
        "observed_at": "2026-12-17T00:00:00",
    }
    with pytest.raises(ValueError, match="timezone-aware"):
        await store.save_copy_trader_snapshot(base)
    with pytest.raises(ValueError, match="exceed storage limits"):
        await store.save_copy_trader_snapshot({
            **base,
            "observed_at": datetime(2026, 12, 17, tzinfo=UTC).isoformat(),
            "unique_code": "X" * 33,
        })
    await store.close()


@pytest.mark.asyncio
async def test_copy_trader_snapshot_normalizes_identity_and_utc_timestamp():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    snapshot = {
        "venue": " OKX ",
        "unique_code": " ABCDEF0123456789 ",
        "inst_type": "swap",
        "source": " okx_public_copytrading_profile ",
        "observed_at": "2026-12-17T02:00:00+02:00",
    }
    assert await store.save_copy_trader_snapshot(snapshot) is True
    rows = await store.get_copy_trader_snapshots("okx", "ABCDEF0123456789")
    assert len(rows) == 1
    assert rows[0].instrument_type == "SWAP"
    assert rows[0].observed_at.replace(tzinfo=UTC) == datetime(2026, 12, 17, tzinfo=UTC)
    assert rows[0].payload["observed_at"] == "2026-12-17T00:00:00+00:00"
    await store.close()



@pytest.mark.asyncio
async def test_copy_trader_snapshot_deduplicates_equivalent_timezone_offsets():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    base = {
        "venue": "okx",
        "unique_code": "ABCDEF0123456789",
        "inst_type": "SWAP",
        "source": "okx_public_copytrading_profile",
    }
    first = {
        **base,
        "observed_at": "2026-12-17T00:00:00+00:00",
    }
    same_instant_different_offset = {
        **base,
        "observed_at": "2026-12-17T02:00:00+02:00",
    }
    assert await store.save_copy_trader_snapshot(first) is True
    assert await store.save_copy_trader_snapshot(same_instant_different_offset) is False
    rows = await store.get_copy_trader_snapshots("okx", "ABCDEF0123456789")
    assert len(rows) == 1
    await store.close()



@pytest.mark.asyncio
async def test_copy_trader_snapshot_rejects_blank_normalized_instrument_type():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="missing identity"):
        await store.save_copy_trader_snapshot({
            "venue": "okx",
            "unique_code": "ABCDEF0123456789",
            "inst_type": "   ",
            "source": "okx_public_copytrading_profile",
            "observed_at": datetime(2026, 12, 17, tzinfo=UTC).isoformat(),
        })
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_ledger_storage_is_idempotent_and_preserves_payload():
    from bot.providers.hyperliquid import HyperliquidLedgerPage, HyperliquidLedgerUpdate

    account = "0x" + "1" * 40
    raw = {"time": 2000, "hash": "0xabc", "delta": {"type": "deposit", "usdc": "100"}}
    event = HyperliquidLedgerUpdate(
        venue="hyperliquid", account=account, event_id="a" * 64,
        timestamp=datetime.fromtimestamp(2, tz=UTC), event_type="deposit",
        delta=raw["delta"], raw_payload=raw, transaction_hash="0xabc",
        source="hyperliquid_info_user_non_funding_ledger_updates",
    )
    page = HyperliquidLedgerPage(
        events=(event,), start_time_ms=1000, end_time_ms=3000,
        possible_truncation=False, source="userNonFundingLedgerUpdates",
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    assert await store.save_hyperliquid_ledger_page(account, page) == 1
    assert await store.save_hyperliquid_ledger_page(account, page) == 0
    rows = await store.get_hyperliquid_ledger_events(account)
    assert len(rows) == 1
    assert rows[0].raw_payload == raw
    assert rows[0].delta == raw["delta"]
    assert rows[0].ranking_eligible is False
    ingestions = await store.get_hyperliquid_ledger_ingestions(account)
    assert len(ingestions) == 1
    assert ingestions[0].events_count == 1
    assert ingestions[0].complete is False
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_ledger_storage_rejects_mismatched_account_and_false_completeness():
    from bot.providers.hyperliquid import HyperliquidLedgerPage, HyperliquidLedgerUpdate

    account = "0x" + "1" * 40
    event = HyperliquidLedgerUpdate(
        venue="hyperliquid", account="0x" + "2" * 40, event_id="b" * 64,
        timestamp=datetime.fromtimestamp(2, tz=UTC), event_type="withdraw",
        delta={"type": "withdraw", "usdc": "1"},
        raw_payload={"delta": {"type": "withdraw", "usdc": "1"}},
        transaction_hash=None, source="hyperliquid_info_user_non_funding_ledger_updates",
    )
    page = HyperliquidLedgerPage(
        events=(event,), start_time_ms=1000, end_time_ms=3000,
        possible_truncation=True, source="userNonFundingLedgerUpdates",
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="account or venue mismatch"):
        await store.save_hyperliquid_ledger_page(account, page)
    event = HyperliquidLedgerUpdate(
        venue="hyperliquid", account=account, event_id="c" * 64,
        timestamp=datetime.fromtimestamp(2, tz=UTC), event_type="withdraw",
        delta={"type": "withdraw", "usdc": "1"},
        raw_payload={"delta": {"type": "withdraw", "usdc": "1"}},
        transaction_hash=None, source="hyperliquid_info_user_non_funding_ledger_updates",
    )
    truncated = HyperliquidLedgerPage(
        events=(event,), start_time_ms=1000, end_time_ms=3000,
        possible_truncation=True, source="userNonFundingLedgerUpdates",
    )
    with pytest.raises(ValueError, match="cannot be marked complete"):
        await store.save_hyperliquid_ledger_page(account, truncated, complete=True)
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_ledger_storage_rejects_out_of_window_timestamp_and_non_boolean_complete():
    from bot.providers.hyperliquid import HyperliquidLedgerPage, HyperliquidLedgerUpdate

    account = "0x" + "1" * 40
    event = HyperliquidLedgerUpdate(
        venue="hyperliquid", account=account, event_id="d" * 64,
        timestamp=datetime.fromtimestamp(4, tz=UTC), event_type="deposit",
        delta={"type": "deposit", "usdc": "1"},
        raw_payload={"time": 4000, "delta": {"type": "deposit", "usdc": "1"}},
        transaction_hash=None, source="hyperliquid_info_user_non_funding_ledger_updates",
    )
    page = HyperliquidLedgerPage(
        events=(event,), start_time_ms=1000, end_time_ms=3000,
        possible_truncation=False, source="userNonFundingLedgerUpdates",
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="outside page range"):
        await store.save_hyperliquid_ledger_page(account, page)
    with pytest.raises(ValueError, match="complete must be a boolean"):
        await store.save_hyperliquid_ledger_page(account, page, complete="yes")
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_paginated_history_can_be_saved_as_complete_window():
    from bot.providers.hyperliquid import HyperliquidLedgerHistory, HyperliquidLedgerUpdate

    account = "0x" + "1" * 40
    event = HyperliquidLedgerUpdate(
        venue="hyperliquid", account=account, event_id="e" * 64,
        timestamp=datetime.fromtimestamp(2, tz=UTC), event_type="deposit",
        delta={"type": "deposit", "usdc": "10"},
        raw_payload={"time": 2000, "delta": {"type": "deposit", "usdc": "10"}},
        transaction_hash=None, source="hyperliquid_info_user_non_funding_ledger_updates",
    )
    history = HyperliquidLedgerHistory(
        events=(event,), start_time_ms=1000, end_time_ms=3000,
        pages_fetched=2, complete=True, possible_truncation=False,
        source="userNonFundingLedgerUpdates", stop_reason=None,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    assert await store.save_hyperliquid_ledger_page(account, history, complete=history.complete) == 1
    ingestions = await store.get_hyperliquid_ledger_ingestions(account)
    assert len(ingestions) == 1
    assert ingestions[0].complete is True
    assert ingestions[0].possible_truncation is False
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_fill_history_storage_is_idempotent_and_preserves_decimal_strings():
    from bot.providers.hyperliquid import HyperliquidFill, HyperliquidFillHistory

    account = "0x" + "1" * 40
    raw = {
        "coin": "BTC", "side": "B", "dir": "Open Long",
        "sz": "0.1234567890123456789012345",
        "px": "60000.1234567890123456789",
        "time": 2000, "closedPnl": "-1.2300", "fee": "0.000100",
        "feeToken": "USDC", "tid": 123, "hash": "0xabc",
    }
    fill = HyperliquidFill(
        venue="hyperliquid", account=account, event_id="123",
        timestamp=datetime.fromtimestamp(2, tz=UTC), symbol="BTC",
        side="buy", direction="Open Long",
        quantity=Decimal(raw["sz"]), price=Decimal(raw["px"]),
        closed_pnl=Decimal(raw["closedPnl"]), fee=Decimal(raw["fee"]),
        fee_token="USDC", transaction_hash="0xabc", raw_payload=raw,
        source="hyperliquid_info_user_fills_by_time",
    )
    history = HyperliquidFillHistory(
        fills=(fill,), start_time_ms=1000, end_time_ms=3000,
        pages_fetched=1, pagination_complete=True, possible_truncation=False,
        api_history_limit=10000, history_cap_may_apply=True,
        history_cap_reached=False, source="userFillsByTime",
        stop_reason=None, estimated_request_weight=21, request_weight_budget=1000,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    assert await store.save_hyperliquid_fill_history(account, history) == 1
    assert await store.save_hyperliquid_fill_history(account, history) == 0
    rows = await store.get_hyperliquid_fills(account)
    assert len(rows) == 1
    assert rows[0].quantity == raw["sz"]
    assert rows[0].price == raw["px"]
    assert rows[0].closed_pnl == raw["closedPnl"]
    assert rows[0].fee == raw["fee"]
    assert rows[0].raw_payload == raw
    assert rows[0].ranking_eligible is False
    ingestions = await store.get_hyperliquid_fill_ingestions(account)
    assert len(ingestions) == 1
    assert ingestions[0].pagination_complete is True
    assert ingestions[0].history_cap_may_apply is True
    assert ingestions[0].history_cap_reached is False
    assert ingestions[0].estimated_request_weight == 21
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_incomplete_fill_history_is_stored_as_incomplete():
    from bot.providers.hyperliquid import HyperliquidFillHistory

    account = "0x" + "1" * 40
    history = HyperliquidFillHistory(
        fills=(), start_time_ms=1000, end_time_ms=3000,
        pages_fetched=8, pagination_complete=False, possible_truncation=True,
        api_history_limit=10000, history_cap_may_apply=True,
        history_cap_reached=False, source="userFillsByTime",
        stop_reason="request_weight_budget",
        estimated_request_weight=960, request_weight_budget=1000,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    assert await store.save_hyperliquid_fill_history(account, history) == 0
    rows = await store.get_hyperliquid_fill_ingestions(account)
    assert len(rows) == 1
    assert rows[0].pagination_complete is False
    assert rows[0].possible_truncation is True
    assert rows[0].stop_reason == "request_weight_budget"
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_fill_storage_rejects_mismatched_account_and_inconsistent_flags():
    from bot.providers.hyperliquid import HyperliquidFill, HyperliquidFillHistory

    account = "0x" + "1" * 40
    fill = HyperliquidFill(
        venue="hyperliquid", account="0x" + "2" * 40, event_id="tid-1",
        timestamp=datetime.fromtimestamp(2, tz=UTC), symbol="BTC",
        side="buy", direction="Open Long", quantity=Decimal("1"),
        price=Decimal("10"), closed_pnl=Decimal("0"), fee=None,
        fee_token=None, transaction_hash=None, raw_payload={"tid": 1},
    )
    history = HyperliquidFillHistory(
        fills=(fill,), start_time_ms=1000, end_time_ms=3000,
        pages_fetched=1, pagination_complete=True, possible_truncation=False,
        api_history_limit=10000, history_cap_may_apply=True,
        history_cap_reached=False, source="userFillsByTime",
        stop_reason=None, estimated_request_weight=21, request_weight_budget=1000,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="account or venue mismatch"):
        await store.save_hyperliquid_fill_history(account, history)
    invalid = HyperliquidFillHistory(
        fills=(), start_time_ms=1000, end_time_ms=3000,
        pages_fetched=1, pagination_complete=False, possible_truncation=False,
        api_history_limit=10000, history_cap_may_apply=True,
        history_cap_reached=False, source="userFillsByTime",
        stop_reason="cursor_no_progress",
        estimated_request_weight=21, request_weight_budget=1000,
    )
    with pytest.raises(ValueError, match="completeness and truncation flags"):
        await store.save_hyperliquid_fill_history(account, invalid)
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_fill_storage_rejects_non_finite_decimal_and_out_of_window_timestamp():
    from bot.providers.hyperliquid import HyperliquidFill, HyperliquidFillHistory

    account = "0x" + "1" * 40
    base_fill = HyperliquidFill(
        venue="hyperliquid", account=account, event_id="tid-invalid",
        timestamp=datetime.fromtimestamp(2, tz=UTC), symbol="BTC",
        side="buy", direction="Open Long", quantity=Decimal("NaN"),
        price=Decimal("10"), closed_pnl=Decimal("0"), fee=None,
        fee_token=None, transaction_hash=None, raw_payload={"tid": "tid-invalid"},
    )
    history = HyperliquidFillHistory(
        fills=(base_fill,), start_time_ms=1000, end_time_ms=3000,
        pages_fetched=1, pagination_complete=True, possible_truncation=False,
        api_history_limit=10000, history_cap_may_apply=True,
        history_cap_reached=False, source="userFillsByTime",
        stop_reason=None, estimated_request_weight=21, request_weight_budget=1000,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="non-finite Decimal"):
        await store.save_hyperliquid_fill_history(account, history)

    out_of_range = HyperliquidFill(
        venue="hyperliquid", account=account, event_id="tid-outside",
        timestamp=datetime.fromtimestamp(4, tz=UTC), symbol="BTC",
        side="buy", direction="Open Long", quantity=Decimal("1"),
        price=Decimal("10"), closed_pnl=Decimal("0"), fee=None,
        fee_token=None, transaction_hash=None, raw_payload={"tid": "tid-outside"},
    )
    invalid_history = HyperliquidFillHistory(
        fills=(out_of_range,), start_time_ms=1000, end_time_ms=3000,
        pages_fetched=1, pagination_complete=True, possible_truncation=False,
        api_history_limit=10000, history_cap_may_apply=True,
        history_cap_reached=False, source="userFillsByTime",
        stop_reason=None, estimated_request_weight=21, request_weight_budget=1000,
    )
    with pytest.raises(ValueError, match="outside requested range"):
        await store.save_hyperliquid_fill_history(account, invalid_history)
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_portfolio_history_storage_upserts_points_and_audits_fetches():
    from bot.providers.hyperliquid import (
        HyperliquidPortfolioHistory,
        HyperliquidPortfolioPoint,
        HyperliquidPortfolioWindow,
    )

    account = "0x" + "1" * 40
    observed_at = datetime.fromtimestamp(3, tz=UTC)
    window = HyperliquidPortfolioWindow(
        name="allTime", volume=Decimal("9000.5"),
        raw_payload={
            "accountValueHistory": [[1000, "100.25"]],
            "pnlHistory": [[1000, "1.25"]],
            "vlm": "9000.5",
        },
    )
    points = (
        HyperliquidPortfolioPoint(
            window="allTime", metric="account_value",
            timestamp=datetime.fromtimestamp(1, tz=UTC), value=Decimal("100.25"),
            raw_payload={"timestamp_ms": 1000, "value": "100.25"},
        ),
        HyperliquidPortfolioPoint(
            window="allTime", metric="pnl",
            timestamp=datetime.fromtimestamp(1, tz=UTC), value=Decimal("1.25"),
            raw_payload={"timestamp_ms": 1000, "value": "1.25"},
        ),
    )
    history = HyperliquidPortfolioHistory(
        account=account, observed_at=observed_at, points=points,
        windows=(window,), source="hyperliquid_info_portfolio",
        completeness="partial_until_transfers_funding_fills_and_equity_are_reconciled",
        ranking_eligible=False,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    assert await store.save_hyperliquid_portfolio_history(history) == 2
    assert await store.save_hyperliquid_portfolio_history(history) == 0
    rows = await store.get_hyperliquid_portfolio_observations(account)
    assert len(rows) == 2
    account_value = next(row for row in rows if row.metric == "account_value")
    assert account_value.value == "100.25"
    assert account_value.ranking_eligible is False
    ingestions = await store.get_hyperliquid_portfolio_ingestions(account)
    assert len(ingestions) == 2
    assert ingestions[0].windows_payload["allTime"]["vlm"] == "9000.5"

    revised_point = HyperliquidPortfolioPoint(
        window="allTime", metric="account_value",
        timestamp=datetime.fromtimestamp(1, tz=UTC), value=Decimal("100.50"),
        raw_payload={"timestamp_ms": 1000, "value": "100.50"},
    )
    revised = HyperliquidPortfolioHistory(
        account=account, observed_at=datetime.fromtimestamp(4, tz=UTC),
        points=(revised_point,), windows=(window,),
        source="hyperliquid_info_portfolio",
        completeness="partial_until_transfers_funding_fills_and_equity_are_reconciled",
        ranking_eligible=False,
    )
    assert await store.save_hyperliquid_portfolio_history(revised) == 0
    rows = await store.get_hyperliquid_portfolio_observations(
        account, window="allTime", metric="account_value"
    )
    assert len(rows) == 1
    assert rows[0].value == "100.50"
    assert len(await store.get_hyperliquid_portfolio_ingestions(account)) == 3
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_portfolio_storage_rejects_negative_account_value():
    from bot.providers.hyperliquid import (
        HyperliquidPortfolioHistory,
        HyperliquidPortfolioPoint,
        HyperliquidPortfolioWindow,
    )

    account = "0x" + "1" * 40
    history = HyperliquidPortfolioHistory(
        account=account, observed_at=datetime.now(UTC),
        points=(HyperliquidPortfolioPoint(
            window="allTime", metric="account_value",
            timestamp=datetime.fromtimestamp(1, tz=UTC), value=Decimal("-1"),
            raw_payload={"timestamp_ms": 1000, "value": "-1"},
        ),),
        windows=(HyperliquidPortfolioWindow(
            name="allTime", volume=Decimal("0"), raw_payload={}
        ),),
        source="hyperliquid_info_portfolio",
        completeness="partial_until_transfers_funding_fills_and_equity_are_reconciled",
        ranking_eligible=False,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="cannot be negative"):
        await store.save_hyperliquid_portfolio_history(history)
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_account_family_snapshot_storage_preserves_verified_membership():
    from bot.providers.hyperliquid import HyperliquidAccountFamily, HyperliquidSubAccount

    account = "0x" + "1" * 40
    subaccount = "0x" + "2" * 40
    raw_subaccount = {
        "name": "sub", "subAccountUser": subaccount, "master": account,
        "clearinghouseState": {}, "spotState": {},
    }
    family = HyperliquidAccountFamily(
        requested_account=account, role="user", master_account=account,
        members=(account, subaccount),
        subaccounts=(HyperliquidSubAccount(
            address=subaccount, master=account, name="sub",
            clearinghouse_state={}, spot_state={}, raw_payload=raw_subaccount,
        ),),
        scope_verified=True, observed_at=datetime.now(UTC),
        source="userRole+subAccounts",
        completeness="master_and_all_reported_subaccounts_observed",
        raw_role_payload={"role": "user"},
        raw_subaccounts_payload=(raw_subaccount,),
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    first_id = await store.save_hyperliquid_account_family(family)
    second_id = await store.save_hyperliquid_account_family(family)
    assert first_id != second_id
    rows = await store.get_hyperliquid_account_family_snapshots(account)
    assert len(rows) == 2
    assert rows[0].scope_verified is True
    assert rows[0].master_account == account
    assert set(rows[0].members) == {account, subaccount}
    assert rows[0].raw_subaccounts_payload[0]["subAccountUser"] == subaccount
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_account_family_storage_rejects_unverified_membership_claims():
    from bot.providers.hyperliquid import HyperliquidAccountFamily

    account = "0x" + "1" * 40
    family = HyperliquidAccountFamily(
        requested_account=account, role="subAccount", master_account=None,
        members=(account, "0x" + "2" * 40), subaccounts=(),
        scope_verified=False, observed_at=datetime.now(UTC),
        source="userRole+subAccounts",
        completeness="account_role_does_not_confirm_master_scope",
        raw_role_payload={"role": "subAccount"},
        raw_subaccounts_payload=(),
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="cannot claim master or additional members"):
        await store.save_hyperliquid_account_family(family)
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_vault_discovery_storage_preserves_equity_and_details_snapshots():
    from bot.providers.hyperliquid import (
        HyperliquidUserVaultEquities,
        HyperliquidUserVaultPosition,
        HyperliquidVaultDetails,
        HyperliquidVaultDiscovery,
        HyperliquidVaultFollower,
    )

    account = "0x" + "1" * 40
    vault = "0x" + "3" * 40
    leader = "0x" + "4" * 40
    observed_at = datetime.now(UTC)
    position_raw = {"vaultAddress": vault, "equity": "123.456"}
    position = HyperliquidUserVaultPosition(
        account=account, vault_address=vault, equity=Decimal("123.456"),
        observed_at=observed_at, raw_payload=position_raw,
    )
    equities = HyperliquidUserVaultEquities(
        account=account, positions=(position,), observed_at=observed_at,
        source="hyperliquid_info_user_vault_equities",
        completeness="point_in_time_equity_snapshot_not_historical_return",
    )
    follower_raw = {
        "user": account, "vaultEquity": "123.456", "pnl": "3.25",
        "allTimePnl": "23.5", "daysFollowing": 30,
        "vaultEntryTime": 1000, "lockupUntil": 2000,
    }
    details_raw = {
        "name": "Strategy Vault", "vaultAddress": vault, "leader": leader,
        "description": "test", "followers": [follower_raw],
    }
    details = HyperliquidVaultDetails(
        vault_address=vault, leader=leader, name="Strategy Vault",
        description="test", user=account, apr=Decimal("0.12"),
        leader_fraction=Decimal("0.05"), leader_commission=Decimal("0.1"),
        max_distributable=Decimal("100"), max_withdrawable=Decimal("90"),
        is_closed=False, allow_deposits=True, always_close_on_withdraw=False,
        follower_state={"vaultEquity": "123.456"},
        relationship={"type": "parent"}, portfolio=(),
        followers=(HyperliquidVaultFollower(
            user=account, vault_equity=Decimal("123.456"), pnl=Decimal("3.25"),
            all_time_pnl=Decimal("23.5"), days_following=30,
            vault_entry_time_ms=1000, lockup_until_ms=2000, raw_payload=follower_raw,
        ),),
        observed_at=observed_at, raw_payload=details_raw,
    )
    discovery = HyperliquidVaultDiscovery(
        account=account, equities=equities, details=(details,),
        details_complete=True, stop_reason=None, observed_at=observed_at,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    result = await store.save_hyperliquid_vault_discovery(discovery)
    assert result["equity_snapshots"] == 1
    assert result["vault_detail_snapshots"] == 1
    equity_rows = await store.get_hyperliquid_user_vault_equity_snapshots(account)
    assert len(equity_rows) == 1
    assert equity_rows[0].equity == "123.456"
    detail_rows = await store.get_hyperliquid_vault_details_snapshots(vault, user=account)
    assert len(detail_rows) == 1
    assert detail_rows[0].leader == leader
    assert detail_rows[0].apr == "0.12"
    ingestion_rows = await store.get_hyperliquid_vault_discovery_ingestions(account)
    assert len(ingestion_rows) == 1
    assert ingestion_rows[0].details_complete is True
    assert ingestion_rows[0].vault_addresses == [vault]
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_vault_discovery_storage_rejects_unlinked_details():
    from bot.providers.hyperliquid import (
        HyperliquidUserVaultEquities,
        HyperliquidUserVaultPosition,
        HyperliquidVaultDiscovery,
        HyperliquidVaultDetails,
    )

    account = "0x" + "1" * 40
    vault = "0x" + "3" * 40
    other_vault = "0x" + "5" * 40
    observed_at = datetime.now(UTC)
    position = HyperliquidUserVaultPosition(
        account=account, vault_address=vault, equity=Decimal("10"),
        observed_at=observed_at, raw_payload={"vaultAddress": vault, "equity": "10"},
    )
    equities = HyperliquidUserVaultEquities(
        account=account, positions=(position,), observed_at=observed_at,
        source="hyperliquid_info_user_vault_equities",
        completeness="point_in_time_equity_snapshot_not_historical_return",
    )
    detail = HyperliquidVaultDetails(
        vault_address=other_vault, leader="0x" + "4" * 40,
        name="Unlinked", description="", user=account,
        apr=None, leader_fraction=None, leader_commission=None,
        max_distributable=None, max_withdrawable=None,
        is_closed=None, allow_deposits=None, always_close_on_withdraw=None,
        follower_state=None, relationship=None, portfolio=(), followers=(),
        observed_at=observed_at, raw_payload={"vaultAddress": other_vault},
    )
    discovery = HyperliquidVaultDiscovery(
        account=account, equities=equities, details=(detail,),
        details_complete=True, stop_reason=None, observed_at=observed_at,
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="not linked"):
        await store.save_hyperliquid_vault_discovery(discovery)
    await store.close()

@pytest.mark.asyncio
async def test_hyperliquid_reconciliation_runs_are_content_addressed_and_fail_closed():
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class AccountFamilySource:
        requested_account: str

    @dataclass(frozen=True)
    class Source:
        account: str

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    account = "0x" + "1" * 40
    source_refs = {}
    for source_key in (
        "account_family", "fills", "funding", "non_funding_ledger",
        "portfolio", "vault_discovery",
    ):
        source = (
            AccountFamilySource(requested_account=account)
            if source_key == "account_family"
            else Source(account=account)
        )
        source_refs[source_key] = await store.save_hyperliquid_collection_source_snapshot(
            account, source_key, source
        )
    payload = {
        "schema_version": "1",
        "venue": "hyperliquid",
        "account": account,
        "generated_at": "2026-12-18T00:00:00+00:00",
        "source_snapshot_refs": source_refs,
        "report": {
            "account": "0x" + "1" * 40,
            "verified_return_available": False,
            "ranking_eligible": False,
            "flags": ["coverage_only"],
        },
        "verified_return_available": False,
        "ranking_eligible": False,
        "classification": "coverage_only_unverified",
    }
    first = await store.save_hyperliquid_reconciliation_run(payload)
    duplicate = await store.save_hyperliquid_reconciliation_run(payload)
    assert first == duplicate
    rows = await store.get_hyperliquid_reconciliation_runs("0x" + "1" * 40)
    assert len(rows) == 1
    assert rows[0].verified_return_available is False
    assert rows[0].ranking_eligible is False
    assert rows[0].source_snapshot_refs == payload["source_snapshot_refs"]

    swapped_refs = dict(source_refs)
    swapped_refs["fills"], swapped_refs["funding"] = (
        source_refs["funding"], source_refs["fills"]
    )
    with pytest.raises(ValueError, match="fills snapshot"):
        await store.save_hyperliquid_reconciliation_run({
            **payload, "source_snapshot_refs": swapped_refs,
        })

    other_account = "0x" + "2" * 40
    foreign_fill_id = await store.save_hyperliquid_collection_source_snapshot(
        other_account, "fills", Source(account=other_account)
    )
    foreign_refs = dict(source_refs)
    foreign_refs["fills"] = foreign_fill_id
    with pytest.raises(ValueError, match="fills snapshot"):
        await store.save_hyperliquid_reconciliation_run({
            **payload, "source_snapshot_refs": foreign_refs,
        })

    invalid = {**payload, "ranking_eligible": True}
    with pytest.raises(ValueError, match="cannot enable"):
        await store.save_hyperliquid_reconciliation_run(invalid)
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_collection_source_snapshots_are_immutable_and_content_addressed():
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class PortfolioSource:
        account: str
        observed_at: datetime
        equity: Decimal
        raw_payload: dict

    account = "0x" + "1" * 40
    observed_at = datetime(2026, 12, 18, tzinfo=UTC)
    source = PortfolioSource(
        account=account, observed_at=observed_at,
        equity=Decimal("123.4500"), raw_payload={"equity": "123.4500"},
    )
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()

    first_id = await store.save_hyperliquid_collection_source_snapshot(
        account, "portfolio", source
    )
    duplicate_id = await store.save_hyperliquid_collection_source_snapshot(
        account, "portfolio", source
    )
    assert first_id == duplicate_id

    revised = PortfolioSource(
        account=account, observed_at=observed_at,
        equity=Decimal("124.00"), raw_payload={"equity": "124.00"},
    )
    revised_id = await store.save_hyperliquid_collection_source_snapshot(
        account, "portfolio", revised
    )
    assert revised_id != first_id

    rows = await store.get_hyperliquid_collection_source_snapshots(
        account, source_key="portfolio"
    )
    assert {row.id for row in rows} == {first_id, revised_id}
    original = next(row for row in rows if row.id == first_id)
    assert original.source_payload["equity"] == "123.4500"
    assert original.source_payload["observed_at"] == observed_at.isoformat()

    @dataclass(frozen=True)
    class AccountFamilySource:
        requested_account: str
        members: tuple[str, ...]

    subaccount = "0x" + "2" * 40
    family = AccountFamilySource(
        requested_account=account, members=(account, subaccount)
    )
    family_snapshot_id = await store.save_hyperliquid_collection_source_snapshot(
        subaccount, "account_family", family
    )
    family_rows = await store.get_hyperliquid_collection_source_snapshots(
        subaccount, source_key="account_family"
    )
    assert [row.id for row in family_rows] == [family_snapshot_id]
    with pytest.raises(ValueError, match="does not include"):
        await store.save_hyperliquid_collection_source_snapshot(
            "0x" + "3" * 40, "account_family", family
        )
    with pytest.raises(ValueError, match="account mismatch"):
        await store.save_hyperliquid_collection_source_snapshot(
            "0x" + "2" * 40, "portfolio", source
        )

    @dataclass(frozen=True)
    class InvalidNumericSource:
        account: str
        value: Decimal

    with pytest.raises(ValueError, match="non-finite Decimal"):
        await store.save_hyperliquid_collection_source_snapshot(
            account, "portfolio", InvalidNumericSource(account, Decimal("NaN"))
        )

    @dataclass(frozen=True)
    class OversizedSource:
        account: str
        content: str

    with pytest.raises(ValueError, match="10 MB limit"):
        await store.save_hyperliquid_collection_source_snapshot(
            account, "portfolio", OversizedSource(account, "x" * 10_000_001)
        )
    with pytest.raises(ValueError, match="Unsupported"):
        await store.save_hyperliquid_collection_source_snapshot(
            account, "unsupported", source
        )
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_collection_cycle_lifecycle_and_reference_validation():
    from dataclasses import dataclass
    from uuid import uuid4

    @dataclass(frozen=True)
    class Source:
        account: str
        payload: dict

    account = "0x" + "1" * 40
    foreign_account = "0x" + "2" * 40
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    portfolio_id = await store.save_hyperliquid_collection_source_snapshot(
        account, "portfolio", Source(account, {"equity": "100"})
    )
    foreign_portfolio_id = await store.save_hyperliquid_collection_source_snapshot(
        foreign_account, "portfolio", Source(foreign_account, {"equity": "200"})
    )

    refs = {
        "account_family": None, "fills": None, "funding": None,
        "non_funding_ledger": None, "portfolio": portfolio_id,
        "vault_discovery": None,
    }
    source_status = {
        "account_family": "failed", "fills": "failed", "funding": "failed",
        "non_funding_ledger": "failed", "portfolio": "saved",
        "vault_discovery": "failed",
    }
    payload = {
        "schema_version": "1",
        "accounts": [{
            "account": account, "status": "partial",
            "source_snapshot_refs": refs, "source_status": source_status,
            "audit_run_id": None, "coverage_flags": ["missing_fills_history"],
        }],
        "errors": [{"scope": "fills", "code": "TimeoutError"}],
        "summary": {"accounts_collected": 1, "source_failures": 4},
    }
    cycle_id = str(uuid4())
    started_at = datetime(2026, 12, 18, tzinfo=UTC)
    await store.begin_hyperliquid_collection_cycle(
        cycle_id, account, started_at=started_at
    )
    running = await store.get_hyperliquid_collection_cycles(account, limit=10)
    assert len(running) == 1 and running[0].status == "running"
    with pytest.raises(ValueError, match="already exists"):
        await store.begin_hyperliquid_collection_cycle(
            cycle_id, account, started_at=started_at
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        await store.finish_hyperliquid_collection_cycle(
            cycle_id, status="partial", finished_at=datetime(2026, 12, 18),
            cycle_payload=payload,
        )
    await store.finish_hyperliquid_collection_cycle(
        cycle_id, status="partial", finished_at=datetime(2026, 12, 18, 1, tzinfo=UTC),
        cycle_payload=payload,
    )
    finalized = await store.get_hyperliquid_collection_cycles(account, limit=10)
    assert finalized[0].status == "partial"
    assert finalized[0].cycle_payload == payload
    # Retrying the same finalization is idempotent; changing it is forbidden.
    await store.finish_hyperliquid_collection_cycle(
        cycle_id, status="partial", finished_at=datetime(2026, 12, 18, 2, tzinfo=UTC),
        cycle_payload=payload,
    )
    with pytest.raises(ValueError, match="already finalized"):
        await store.finish_hyperliquid_collection_cycle(
            cycle_id, status="completed", finished_at=datetime(2026, 12, 18, 2, tzinfo=UTC),
            cycle_payload=payload,
        )

    foreign_cycle_id = str(uuid4())
    await store.begin_hyperliquid_collection_cycle(
        foreign_cycle_id, account, started_at=started_at
    )
    foreign_refs = {**refs, "portfolio": foreign_portfolio_id}
    with pytest.raises(ValueError, match="this account's portfolio snapshot"):
        await store.finish_hyperliquid_collection_cycle(
            foreign_cycle_id, status="partial",
            finished_at=datetime(2026, 12, 18, 1, tzinfo=UTC),
            cycle_payload={
                **payload,
                "accounts": [{
                    **payload["accounts"][0],
                    "source_snapshot_refs": foreign_refs,
                }],
            },
        )
    await store.close()


@pytest.mark.asyncio
async def test_hyperliquid_completed_collection_cycle_requires_all_sources_and_audit():
    from dataclasses import dataclass
    from uuid import uuid4

    @dataclass(frozen=True)
    class Source:
        account: str
        payload: str = "original"

    @dataclass(frozen=True)
    class Family:
        requested_account: str
        members: tuple[str, ...]

    account = "0x" + "4" * 40
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    refs = {}
    for key in (
        "account_family", "fills", "funding", "non_funding_ledger",
        "portfolio", "vault_discovery",
    ):
        source = (
            Family(requested_account=account, members=(account,))
            if key == "account_family" else Source(account=account)
        )
        refs[key] = await store.save_hyperliquid_collection_source_snapshot(
            account, key, source
        )
    audit_id = await store.save_hyperliquid_reconciliation_run({
        "schema_version": "1", "venue": "hyperliquid", "account": account,
        "generated_at": datetime(2026, 12, 18, tzinfo=UTC).isoformat(),
        "source_snapshot_refs": refs,
        "report": {
            "account": account,
            "verified_return_available": False,
            "ranking_eligible": False,
        },
        "verified_return_available": False,
        "ranking_eligible": False,
        "classification": "coverage_only_unverified",
    })
    cycle_id = str(uuid4())
    await store.begin_hyperliquid_collection_cycle(
        cycle_id, account, started_at=datetime(2026, 12, 18, tzinfo=UTC)
    )
    cycle_payload = {
        "schema_version": "1",
        "accounts": [{
            "account": account, "status": "completed",
            "source_snapshot_refs": refs,
            "source_status": {key: "saved" for key in refs},
            "audit_run_id": audit_id, "coverage_flags": ["history_incomplete"],
        }],
        "errors": [],
        "summary": {"accounts_collected": 1, "audit_runs_saved": 1},
    }
    await store.finish_hyperliquid_collection_cycle(
        cycle_id, status="completed",
        finished_at=datetime(2026, 12, 18, 1, tzinfo=UTC),
        cycle_payload=cycle_payload,
    )
    rows = await store.get_hyperliquid_collection_cycles(account, limit=10)
    assert rows[0].status == "completed"
    assert rows[0].cycle_payload["accounts"][0]["audit_run_id"] == audit_id

    alternate_portfolio_id = await store.save_hyperliquid_collection_source_snapshot(
        account, "portfolio", Source(account, "different")
    )
    mismatched_cycle_id = str(uuid4())
    await store.begin_hyperliquid_collection_cycle(
        mismatched_cycle_id, account, started_at=datetime(2026, 12, 18, tzinfo=UTC)
    )
    mismatched_refs = {**refs, "portfolio": alternate_portfolio_id}
    with pytest.raises(ValueError, match="audit reference/source snapshot mismatch"):
        await store.finish_hyperliquid_collection_cycle(
            mismatched_cycle_id, status="completed",
            finished_at=datetime(2026, 12, 18, 1, tzinfo=UTC),
            cycle_payload={
                **cycle_payload,
                "accounts": [{
                    **cycle_payload["accounts"][0],
                    "source_snapshot_refs": mismatched_refs,
                }],
            },
        )

    incomplete_cycle_id = str(uuid4())
    await store.begin_hyperliquid_collection_cycle(
        incomplete_cycle_id, account, started_at=datetime(2026, 12, 18, tzinfo=UTC)
    )
    incomplete_payload = {
        **cycle_payload,
        "accounts": [{
            **cycle_payload["accounts"][0],
            "source_snapshot_refs": {**refs, "fills": None},
            "source_status": {**{key: "saved" for key in refs}, "fills": "failed"},
        }],
    }
    with pytest.raises(ValueError, match="all six saved source snapshots"):
        await store.finish_hyperliquid_collection_cycle(
            incomplete_cycle_id, status="completed",
            finished_at=datetime(2026, 12, 18, 1, tzinfo=UTC),
            cycle_payload=incomplete_payload,
        )
    await store.close()


@pytest.mark.asyncio
async def test_notification_outbox_persists_transitions_retries_and_preserves_order():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 18, tzinfo=UTC)
    fault = ["API/database readiness check failed"]
    fault_id = await store.record_watchdog_alert_transition(
        fault, fault_message="fault message", recovery_message="recovery message", now=now
    )
    assert fault_id is not None
    assert await store.record_watchdog_alert_transition(
        fault, fault_message="fault message", recovery_message="recovery message",
        now=now + timedelta(seconds=1),
    ) is None

    first_claim = await store.claim_notification_outbox_event(now=now)
    assert first_claim["id"] == fault_id
    assert first_claim["event_type"] == "fault"
    assert first_claim["attempts"] == 1
    # A live lease prevents a second worker from claiming the same event.
    assert await store.claim_notification_outbox_event(
        now=now + timedelta(seconds=30)
    ) is None

    # Simulate a process crash: an expired lease makes the event claimable again.
    second_claim = await store.claim_notification_outbox_event(
        now=now + timedelta(seconds=61)
    )
    assert second_claim["id"] == fault_id
    assert second_claim["attempts"] == 2
    await store.complete_notification_outbox_event(
        fault_id, delivered=False, now=now + timedelta(seconds=61)
    )

    recovery_id = await store.record_watchdog_alert_transition(
        [], fault_message="fault message", recovery_message="recovery message",
        now=now + timedelta(seconds=62),
    )
    assert recovery_id is not None
    # A recovery cannot overtake the failed fault while its backoff is active.
    assert await store.claim_notification_outbox_event(
        now=now + timedelta(seconds=120)
    ) is None
    retry_claim = await store.claim_notification_outbox_event(
        now=now + timedelta(seconds=121)
    )
    assert retry_claim["id"] == fault_id
    assert retry_claim["attempts"] == 3
    await store.complete_notification_outbox_event(
        fault_id, delivered=True, now=now + timedelta(seconds=122)
    )

    recovery_claim = await store.claim_notification_outbox_event(
        now=now + timedelta(seconds=123)
    )
    assert recovery_claim["id"] == recovery_id
    assert recovery_claim["event_type"] == "recovery"
    assert recovery_claim["message"] == "recovery message"
    await store.complete_notification_outbox_event(
        recovery_id, delivered=True, now=now + timedelta(seconds=124)
    )

    rows = await store.get_notification_outbox_events(limit=10)
    assert [row.status for row in rows] == ["sent", "sent"]
    assert [row.attempts for row in rows] == [3, 1]
    assert [row.event_type for row in rows] == ["fault", "recovery"]
    await store.close()


@pytest.mark.asyncio
async def test_notification_outbox_retention_deletes_only_old_sent_events():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 18, tzinfo=UTC)
    old = now - timedelta(days=100)

    await store.record_watchdog_alert_transition(
        ["old fault"], fault_message="old fault", recovery_message="recovered", now=old
    )
    old_fault = await store.claim_notification_outbox_event(now=old)
    await store.complete_notification_outbox_event(
        old_fault["id"], delivered=True, now=old
    )
    await store.record_watchdog_alert_transition(
        [], fault_message="old fault", recovery_message="recovered",
        now=old + timedelta(seconds=1),
    )
    old_recovery = await store.claim_notification_outbox_event(
        now=old + timedelta(seconds=1)
    )
    await store.complete_notification_outbox_event(
        old_recovery["id"], delivered=True, now=old + timedelta(seconds=1)
    )
    await store.record_watchdog_alert_transition(
        ["old pending"], fault_message="old pending", recovery_message="recovered",
        now=old + timedelta(seconds=2),
    )

    deleted = await store.prune_notification_outbox(now=now, keep_days=90)
    assert deleted == 2
    rows = await store.get_notification_outbox_events(limit=10)
    assert len(rows) == 1
    assert rows[0].event_type == "fault"
    assert rows[0].status == "pending"
    with pytest.raises(ValueError, match="between 7 and 365"):
        await store.prune_notification_outbox(now=now, keep_days=1)
    await store.close()


@pytest.mark.asyncio
async def test_notification_outbox_recent_events_are_returned_newest_first():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 18, tzinfo=UTC)
    await store.record_watchdog_alert_transition(
        ["first"], fault_message="first", recovery_message="recovered", now=now
    )
    first = await store.claim_notification_outbox_event(now=now)
    await store.complete_notification_outbox_event(first["id"], delivered=True, now=now)
    await store.record_watchdog_alert_transition(
        [], fault_message="second", recovery_message="recovered",
        now=now + timedelta(seconds=1),
    )
    second = await store.claim_notification_outbox_event(now=now + timedelta(seconds=1))
    await store.complete_notification_outbox_event(
        second["id"], delivered=True, now=now + timedelta(seconds=1)
    )
    recent = await store.get_recent_notification_outbox_events(limit=1)
    assert len(recent) == 1
    assert recent[0].id == second["id"]
    await store.close()


@pytest.mark.asyncio
async def test_risk_audit_events_are_idempotent_and_immutable():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    payload = {
        "reasons": ["protect_drawdown_threshold_reached"],
        "current_drawdown_pct": 6.25,
        "new_entries_blocked": True,
    }
    first = await store.record_risk_event(
        event_key="risk-test-001",
        state="PROTECT",
        profile_version="paper-v1",
        payload=payload,
        created_at=datetime(2026, 12, 18, tzinfo=UTC),
    )
    replay = await store.record_risk_event(
        event_key="risk-test-001",
        state="PROTECT",
        profile_version="paper-v1",
        payload=dict(reversed(list(payload.items()))),
        created_at=datetime(2026, 12, 18, 1, tzinfo=UTC),
    )
    assert replay == first
    rows = await store.get_risk_events()
    assert len(rows) == 1
    assert rows[0].state == "PROTECT"
    assert rows[0].payload == payload
    await store.close()


@pytest.mark.asyncio
async def test_risk_audit_event_key_reuse_with_different_content_is_rejected():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.record_risk_event(
        event_key="risk-test-002", state="NORMAL", payload={"reason": "clear"}
    )
    with pytest.raises(ValueError, match="different risk event content"):
        await store.record_risk_event(
            event_key="risk-test-002", state="EMERGENCY", payload={"reason": "loss"}
        )
    await store.close()


@pytest.mark.asyncio
async def test_risk_audit_events_reject_invalid_states_and_non_finite_payloads():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError, match="unsupported risk state"):
        await store.record_risk_event(
            event_key="risk-test-003", state="LIVE", payload={}
        )
    with pytest.raises(ValueError, match="finite JSON"):
        await store.record_risk_event(
            event_key="risk-test-004", state="BLOCKED", payload={"metric": float("nan")}
        )
    await store.close()


@pytest.mark.asyncio
async def test_aggregate_trade_storage_is_idempotent_and_rejects_conflicting_replay():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    event = {
        "symbol": "BTCUSDT",
        "aggregate_trade_id": 123,
        "price": Decimal("65000.25"),
        "quantity": Decimal("0.01"),
        "quote_quantity": Decimal("650.0025"),
        "trade_time": datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
        "event_time": datetime(2026, 12, 18, 10, 0, 1, tzinfo=UTC),
        "aggressor_side": "buy",
        "source": "binance_spot_aggtrade",
    }
    # The first copy arrives from REST recovery, whose API has no event E.
    rest_event = {
        **event,
        "event_time": event["trade_time"],
        "source": "binance_spot_aggtrade_rest",
    }
    assert await store.get_latest_aggregate_trade_id("BTCUSDT") is None
    assert await store.save_aggregate_trades([rest_event]) == 1
    assert await store.get_latest_aggregate_trade_id("BTCUSDT") == 123
    assert await store.save_aggregate_trades([rest_event]) == 0

    # Later WS replay is the same economic trade, with richer event time.
    assert await store.save_aggregate_trades([event]) == 0
    ws_replay = {
        **event,
        "event_time": datetime(2026, 12, 18, 10, 0, 2, tzinfo=UTC),
    }
    assert await store.save_aggregate_trades([ws_replay]) == 0
    rows = await store.get_aggregate_trades("BTCUSDT")
    assert len(rows) == 1
    assert rows[0].aggregate_trade_id == 123
    assert rows[0].quote_quantity == Decimal("650.002500000000")
    assert rows[0].trade_time.tzinfo is UTC
    assert rows[0].event_time == event["event_time"]
    assert rows[0].source == "binance_spot_aggtrade"
    with pytest.raises(ValueError, match="conflicting payload"):
        await store.save_aggregate_trades([{**event, "quantity": Decimal("0.02")}])
    assert len(await store.get_aggregate_trades("BTCUSDT")) == 1
    await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_id", [1.5, 1.0, True, "1", "1.5", -1])
async def test_aggregate_trade_storage_rejects_non_integer_ids(invalid_id):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    event = {
        "symbol": "BTCUSDT",
        "aggregate_trade_id": invalid_id,
        "price": "65000",
        "quantity": "0.01",
        "quote_quantity": "650",
        "trade_time": datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
        "event_time": datetime(2026, 12, 18, 10, 0, 1, tzinfo=UTC),
        "aggressor_side": "buy",
    }
    with pytest.raises(ValueError, match="Invalid normalized"):
        await store.save_aggregate_trades([event])
    assert await store.get_aggregate_trades("BTCUSDT") == []
    await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_quote", [Decimal("0"), Decimal("-1"), Decimal("NaN"), Decimal("Infinity")])
async def test_aggregate_trade_storage_rejects_invalid_quote_quantity(invalid_quote):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    event = {
        "symbol": "BTCUSDT",
        "aggregate_trade_id": 321,
        "price": Decimal("65000"),
        "quantity": Decimal("0.01"),
        "quote_quantity": invalid_quote,
        "trade_time": datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
        "event_time": datetime(2026, 12, 18, 10, 0, 1, tzinfo=UTC),
        "aggressor_side": "buy",
    }
    with pytest.raises(ValueError, match="Invalid normalized"):
        await store.save_aggregate_trades([event])
    assert await store.get_aggregate_trades("BTCUSDT") == []
    await store.close()


@pytest.mark.asyncio
async def test_aggregate_trade_storage_rejects_inconsistent_quote_quantity():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    event = {
        "symbol": "BTCUSDT",
        "aggregate_trade_id": 323,
        "price": Decimal("65000"),
        "quantity": Decimal("0.01"),
        "quote_quantity": Decimal("649.99"),
        "trade_time": datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
        "event_time": datetime(2026, 12, 18, 10, 0, 1, tzinfo=UTC),
        "aggressor_side": "buy",
    }
    with pytest.raises(ValueError, match="Invalid normalized"):
        await store.save_aggregate_trades([event])
    assert await store.get_aggregate_trades("BTCUSDT") == []
    await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("field,invalid_value", [
    ("price", "not-a-decimal"),
    ("price", None),
    ("quantity", "not-a-decimal"),
    ("quantity", None),
    ("quote_quantity", "not-a-decimal"),
    ("quote_quantity", None),
])
async def test_aggregate_trade_storage_normalizes_malformed_decimal_errors(field, invalid_value):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    event = {
        "symbol": "BTCUSDT",
        "aggregate_trade_id": 322,
        "price": "65000",
        "quantity": "0.01",
        "quote_quantity": "650",
        "trade_time": datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
        "event_time": datetime(2026, 12, 18, 10, 0, 1, tzinfo=UTC),
        "aggressor_side": "buy",
    }
    event[field] = invalid_value
    with pytest.raises(ValueError, match="Invalid normalized"):
        await store.save_aggregate_trades([event])
    assert await store.get_aggregate_trades("BTCUSDT") == []
    await store.close()


@pytest.mark.asyncio
async def test_aggregate_trade_storage_validates_and_filters_by_symbol_and_time():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    event = {
        "symbol": "ETHUSDT", "aggregate_trade_id": 1,
        "price": "2000", "quantity": "0.5", "quote_quantity": "1000",
        "trade_time": datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
        "event_time": datetime(2026, 12, 18, 10, 0, 1, tzinfo=UTC),
        "aggressor_side": "sell",
    }
    assert await store.save_aggregate_trades([event]) == 1
    assert await store.get_aggregate_trades("BTCUSDT") == []
    assert len(await store.get_aggregate_trades("ETHUSDT", start=datetime(2026, 12, 18, 9, 0, tzinfo=UTC))) == 1
    with pytest.raises(ValueError, match="Invalid normalized"):
        await store.save_aggregate_trades([{**event, "aggressor_side": "unknown", "aggregate_trade_id": 2}])
    await store.close()

@pytest.mark.asyncio
async def test_order_book_history_cursor_returns_strictly_older_chronological_pages():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime.now(UTC)
    timestamps = [now - timedelta(minutes=offset) for offset in (3, 2, 1)]
    for index, sampled_at in enumerate(timestamps, start=1):
        await store.save_order_book_sample("BTCUSDT", {
            "sampled_at": sampled_at.isoformat(),
            "last_update_id": 100 + index,
            "data_status": "sequence_synchronised",
        })

    first_page = await store.get_order_book_samples("BTCUSDT", hours=1, limit=2)
    assert [row.last_update_id for row in first_page] == [102, 103]
    cursor = first_page[0].observed_at
    second_page = await store.get_order_book_samples(
        "BTCUSDT", hours=1, limit=2, before=cursor
    )
    assert [row.last_update_id for row in second_page] == [101]
    assert all(row.observed_at < cursor for row in second_page)
    assert set(row.id for row in first_page).isdisjoint(row.id for row in second_page)

    with pytest.raises(ValueError, match="timezone-aware"):
        await store.get_order_book_samples(
            "BTCUSDT", hours=1, limit=2, before=datetime.now()
        )
    await store.close()


@pytest.mark.asyncio
async def test_order_book_history_cursor_pins_original_window_start():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    old_sample = datetime.now(UTC) - timedelta(hours=2)
    await store.save_order_book_sample("BTCUSDT", {
        "sampled_at": old_sample.isoformat(),
        "last_update_id": 77,
        "data_status": "sequence_synchronised",
    })
    with pytest.raises(ValueError, match="window start must be timezone-aware"):
        await store.get_order_book_samples(
            "BTCUSDT", hours=1, limit=10, window_start=datetime.now()
        )
    rows = await store.get_order_book_samples(
        "BTCUSDT", hours=1, limit=10, window_start=datetime.now(UTC) - timedelta(hours=3)
    )
    assert [row.last_update_id for row in rows] == [77]
    await store.close()


@pytest.mark.asyncio
async def test_order_book_sample_storage_restores_utc_timezone_on_sqlite_reads():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    sampled_at = datetime.now(UTC) - timedelta(seconds=5)
    await store.save_order_book_sample("BTCUSDT", {
        "sampled_at": sampled_at.isoformat(),
        "last_update_id": 12345,
        "data_status": "sequence_synchronised",
        "spread_bps": 2.5,
        "depth_usd": {"0.5": {"bid_usd": 1000, "ask_usd": 900, "imbalance": 0.0526}},
    })
    rows = await store.get_order_book_samples("BTCUSDT", hours=1, limit=10)
    latest = await store.get_latest_order_book_sample("BTCUSDT")
    assert len(rows) == 1
    assert rows[0].observed_at.tzinfo is UTC
    assert latest is not None and latest.observed_at.tzinfo is UTC
    assert rows[0].observed_at == sampled_at
    assert rows[0].last_update_id == 12345
    await store.close()


@pytest.mark.asyncio
async def test_aggregate_trade_history_limit_returns_latest_rows_chronologically():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    base = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    events = [
        {
            "symbol": "BTCUSDT",
            "aggregate_trade_id": trade_id,
            "price": "65000",
            "quantity": "0.01",
            "quote_quantity": "650",
            "trade_time": base + timedelta(minutes=trade_id),
            "event_time": base + timedelta(minutes=trade_id, seconds=1),
            "aggressor_side": "buy",
        }
        for trade_id in range(1, 6)
    ]
    assert await store.save_aggregate_trades(events) == 5
    rows = await store.get_aggregate_trades("BTCUSDT", limit=3)
    assert [row.aggregate_trade_id for row in rows] == [3, 4, 5]
    assert [row.trade_time for row in rows] == sorted(row.trade_time for row in rows)
    await store.close()


@pytest.mark.asyncio
async def test_aggregate_trade_id_bounds_and_bounded_id_pages():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    events = []
    for trade_id in (14, 10, 12, 11):
        events.append({
            "symbol": "BTCUSDT",
            "aggregate_trade_id": trade_id,
            "price": Decimal("100"),
            "quantity": Decimal("1"),
            "quote_quantity": Decimal("100"),
            "trade_time": datetime(2026, 12, 19, 12, 0, tzinfo=UTC) + timedelta(seconds=trade_id),
            "event_time": datetime(2026, 12, 19, 12, 0, tzinfo=UTC) + timedelta(seconds=trade_id),
            "aggressor_side": "buy",
            "source": "binance_spot_aggtrade",
        })
    await store.save_aggregate_trades(events)

    assert await store.get_aggregate_trade_id_bounds("BTCUSDT") == (10, 14)
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=9, through_id=14, limit=2) == [10, 11]
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=11, through_id=14, limit=2) == [12, 14]
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=14, through_id=14, limit=2) == []
    assert await store.get_aggregate_trade_id_bounds("ETHUSDT") is None
    await store.close()


@pytest.mark.asyncio
async def test_venue_evidence_reads_remain_isolated_by_provider_and_instrument():
    from bot.venue_market_data_storage import VenueSpotL2Evidence, VenueSpotTradeEvidence

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime.now(UTC)
    async with store.sessions() as session:
        async with session.begin():
            for provider, root, endpoint, seq in (
                ("okx_spot", "exchange:okx", "okx_spot_public_ws", "101"),
                ("bybit_spot", "exchange:bybit", "bybit_v5_public_spot_ws", "202"),
            ):
                session.add(VenueSpotL2Evidence(
                    provider_id=provider, source_id=f"{provider}_spot_l2",
                    instrument="BTCUSDT", base_asset="BTC", quote_asset="USDT",
                    market_type="spot", endpoint_id=endpoint, upstream_ids=[root],
                    sequence_semantics="native_sequence", sequence_id=seq,
                    sequence_metadata={"seq_id": int(seq)},
                    event_time=now, received_at=now, snapshot_received_at=now,
                    persisted_at=now, snapshot_payload_sha256="a" * 64,
                    raw_payload_sha256="b" * 64, normalized_book_sha256="c" * 64,
                    previous_evidence_sha256=None, evidence_sha256=("d" if provider == "okx_spot" else "e") * 64,
                    evidence_hash_semantics="sha256_chain_v1", applied_event_count=1,
                    observation_payload={"bids": [["65000", "1"]], "asks": [["65001", "1"]]},
                ))
                session.add(VenueSpotTradeEvidence(
                    provider_id=provider, source_id=f"{provider}_spot_trades",
                    instrument="BTCUSDT", base_asset="BTC", quote_asset="USDT",
                    market_type="spot", endpoint_id=endpoint, upstream_ids=[root],
                    venue_trade_id="same-id", event_time=now, received_at=now,
                    persisted_at=now, side="buy", price="65000", base_quantity="0.001",
                    quote_quantity="65", raw_payload_sha256="f" * 64,
                    normalized_payload_sha256=("1" if provider == "okx_spot" else "2") * 64,
                    trade_payload={"id": "same-id"},
                ))
    books = await store.get_venue_spot_l2_evidence("BTCUSDT")
    trades = await store.get_venue_spot_trade_evidence("BTCUSDT")
    assert {row.provider_id for row in books} == {"okx_spot", "bybit_spot"}
    assert set(trades) == {"okx_spot", "bybit_spot"}
    assert all(len(rows) == 1 for rows in trades.values())
    assert await store.get_venue_spot_l2_evidence("ETHUSDT") == []
    await store.close()


@pytest.mark.asyncio
async def test_venue_spot_l2_history_returns_bounded_chronological_provider_rows():
    from bot.venue_market_data_storage import VenueSpotL2Evidence

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    start = datetime.now(UTC)
    async with store.sessions() as session:
        async with session.begin():
            for index in (3, 1, 2):
                session.add(VenueSpotL2Evidence(
                    provider_id="kraken_spot", source_id="kraken_spot_l2",
                    instrument="BTCUSD", base_asset="BTC", quote_asset="USD",
                    market_type="spot", endpoint_id="kraken_spot_v2_public_ws",
                    upstream_ids=["exchange:kraken"],
                    sequence_semantics="kraken_v2_crc32_checksum", sequence_id=None,
                    sequence_metadata={"checksum_valid": True},
                    event_time=start + timedelta(seconds=index),
                    received_at=start + timedelta(seconds=index),
                    snapshot_received_at=start, persisted_at=start + timedelta(seconds=index),
                    snapshot_payload_sha256="a" * 64, raw_payload_sha256="b" * 64,
                    normalized_book_sha256="c" * 64,
                    previous_evidence_sha256=None,
                    evidence_sha256=str(index) * 64,
                    evidence_hash_semantics="kraken_spot_l2_checksum_chain_v1",
                    applied_event_count=index,
                    observation_payload={"bids": [["60000", "1"]], "asks": [["60001", "1"]]},
                ))
    rows = await store.get_venue_spot_l2_evidence_history(
        "BTCUSD", provider_id="kraken_spot", limit=2,
    )
    assert [row.applied_event_count for row in rows] == [2, 3]
    assert all(row.persisted_at.tzinfo is UTC for row in rows)
    assert await store.get_venue_spot_l2_evidence_history(
        "BTCUSD", provider_id="bybit_spot",
    ) == []
    await store.close()
