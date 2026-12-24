import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from bot.storage import MarketStore


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _l2(now):
    book = {"instrument": "BTCUSDT", "sequence_id": "9001",
            "bids": [["65000", "1"]], "asks": [["65001", "2"]]}
    normalized = hashlib.sha256(json.dumps(
        book, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode()).hexdigest()
    snapshot_digest = _digest("snapshot")
    evidence = hashlib.sha256(
        b"bybit_spot-spot-l2-snapshot-v1:" + bytes.fromhex(snapshot_digest)
    ).hexdigest()
    return {
        "provider_id": "bybit_spot", "source_id": "bybit_spot_l2",
        "instrument": "BTCUSDT", "base_asset": "BTC", "quote_asset": "USDT",
        "market_type": "spot", "endpoint_id": "bybit_v5_public_spot_ws",
        "upstream_ids": ["exchange:bybit"],
        "sequence_semantics": "bybit_update_id_and_cross_sequence",
        "sequence_id": "9001",
        "sequence_metadata": {"update_id": 9001, "cross_sequence": 77},
        "event_time": now - timedelta(milliseconds=10), "received_at": now,
        "snapshot_received_at": now - timedelta(seconds=1),
        "persisted_at": now + timedelta(milliseconds=1),
        "snapshot_payload_sha256": _digest("snapshot"),
        "raw_payload_sha256": snapshot_digest,
        "normalized_book_sha256": normalized,
        "previous_evidence_sha256": None, "evidence_sha256": evidence,
        "evidence_hash_semantics": "bybit_spot_l2_snapshot_ws_event_chain_v1",
        "applied_event_count": 0,
        "observation_payload": {"bids": book["bids"], "asks": book["asks"]},
    }


def _trade(now, *, provider="bybit_spot", trade_id="123", price="65000"):
    source, root = {
        "bybit_spot": ("bybit_spot_trades", "exchange:bybit"),
        "okx_spot": ("okx_spot_trades", "exchange:okx"),
    }[provider]
    canonical = {
        "provider_id": provider, "instrument": "BTC-USDT", "market_type": "spot",
        "venue_trade_id": trade_id, "side": "buy", "price": price,
        "base_quantity": "0.001", "quote_quantity": "65",
        "event_time": now.isoformat(),
    }
    normalized = hashlib.sha256(json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode()).hexdigest()
    return {
        "provider_id": provider, "source_id": source, "instrument": "BTC-USDT",
        "base_asset": "BTC", "quote_asset": "USDT", "market_type": "spot",
        "endpoint_id": f"{provider}_public_spot_ws", "upstream_ids": [root],
        "venue_trade_id": trade_id, "event_time": now,
        "received_at": now + timedelta(milliseconds=1),
        "persisted_at": now + timedelta(milliseconds=2), "side": "buy",
        "price": price, "base_quantity": "0.001", "quote_quantity": "65",
        "raw_payload_sha256": _digest("raw-" + provider + trade_id),
        "normalized_payload_sha256": normalized, "trade_payload": {"trade_id": trade_id},
    }


@pytest.mark.asyncio
async def test_venue_l2_evidence_is_validated_and_idempotent(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'venue.db'}")
    await store.initialize()
    observation = _l2(datetime.now(UTC))
    first = await store.save_venue_spot_l2_evidence(observation)
    assert await store.save_venue_spot_l2_evidence(observation) == first
    await store.engine.dispose()


@pytest.mark.asyncio
async def test_bybit_l2_rejects_mismatched_update_id(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'bad-l2.db'}")
    await store.initialize()
    observation = _l2(datetime.now(UTC))
    observation["sequence_metadata"]["update_id"] = 9002
    with pytest.raises(ValueError, match="Bybit"):
        await store.save_venue_spot_l2_evidence(observation)
    await store.engine.dispose()


@pytest.mark.asyncio
async def test_kraken_l2_requires_validated_checksum(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'kraken.db'}")
    await store.initialize()
    observation = _l2(datetime.now(UTC))
    observation.update({
        "provider_id": "kraken_spot", "source_id": "kraken_spot_l2",
        "upstream_ids": ["exchange:kraken"], "sequence_semantics": "kraken_crc32_checksum",
        "sequence_id": None, "sequence_metadata": {"checksum_valid": False},
    })
    with pytest.raises(ValueError, match="checksum"):
        await store.save_venue_spot_l2_evidence(observation)
    await store.engine.dispose()


@pytest.mark.asyncio
async def test_coinbase_sequence_less_l2_evidence_round_trips_through_repository(tmp_path):
    from bot.coinbase_exchange_spot_adapter import (
        CoinbaseExchangeSpotAdapter,
        coinbase_l2_observation_to_venue_evidence_payload,
    )

    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'coinbase-l2.db'}")
    await store.initialize()
    now = datetime.now(UTC)
    adapter = CoinbaseExchangeSpotAdapter("BTC-USD")
    observation = adapter.apply_book_message({
        "type": "snapshot",
        "product_id": "BTC-USD",
        "bids": [["65000", "1.25"], ["64999", "2"]],
        "asks": [["65001", "1.5"], ["65002", "3"]],
    }, received_at=now)
    payload = coinbase_l2_observation_to_venue_evidence_payload(observation)
    assert payload["sequence_id"] is None
    assert payload["sequence_metadata"] == {
        "channel": "level2_batch", "native_sequence_available": False,
    }
    saved_id = await store.save_venue_spot_l2_evidence(payload)
    assert saved_id > 0
    await store.engine.dispose()


@pytest.mark.asyncio
async def test_binance_aggtrade_evidence_round_trips_through_repository(tmp_path):
    from bot.collector import build_binance_spot_trade_evidence
    from bot.trade_flow import normalize_aggregate_trade

    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'binance-trades.db'}")
    await store.initialize()
    now_ms = int(datetime.now(UTC).timestamp() * 1000) - 1000
    for trade_id in (7001, 7002):
        payload = {
            "e": "aggTrade",
            "E": now_ms + (trade_id - 7001),
            "s": "BTCUSDT",
            "a": trade_id,
            "p": "65000",
            "q": "0.001",
            "T": now_ms + (trade_id - 7001),
            "m": trade_id == 7002,
        }
        trade = normalize_aggregate_trade(payload, expected_symbol="BTCUSDT")
        evidence = build_binance_spot_trade_evidence(trade)
        saved_id = await store.save_venue_spot_trade_evidence(evidence)
        assert saved_id > 0
        assert await store.save_venue_spot_trade_evidence(evidence) == saved_id

    rows = await store.get_venue_spot_trade_evidence(
        "BTCUSDT", provider_id="binance", limit_per_provider=2,
    )
    assert [row.venue_trade_id for row in rows["binance"]] == ["7001", "7002"]
    assert rows["binance"][0].trade_payload["e"] == "aggTrade"
    assert rows["binance"][1].side == "sell"
    assert rows["binance"][1].endpoint_id == "binance_spot_ws_aggtrade"
    await store.engine.dispose()


@pytest.mark.asyncio
async def test_trade_ids_are_scoped_by_venue_and_replay_is_idempotent(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'trades.db'}")
    await store.initialize()
    now = datetime.now(UTC)
    bybit = _trade(now, provider="bybit_spot")
    okx = _trade(now, provider="okx_spot")
    first = await store.save_venue_spot_trade_evidence(bybit)
    assert await store.save_venue_spot_trade_evidence(bybit) == first
    second = await store.save_venue_spot_trade_evidence(okx)
    assert second != first
    await store.engine.dispose()


@pytest.mark.asyncio
async def test_venue_trade_reads_are_bounded_per_provider_and_chronological(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'bounded-trades.db'}")
    await store.initialize()
    now = datetime.now(UTC)
    for provider in ("bybit_spot", "okx_spot"):
        for index in range(4):
            observed_at = now + timedelta(seconds=index)
            row = _trade(
                observed_at,
                provider=provider,
                trade_id=f"{provider}-{index}",
            )
            row["received_at"] = observed_at + timedelta(milliseconds=1)
            row["persisted_at"] = observed_at + timedelta(milliseconds=2)
            await store.save_venue_spot_trade_evidence(row)

    result = await store.get_venue_spot_trade_evidence(
        "BTC-USDT", limit_per_provider=2,
    )
    assert set(result) == {"bybit_spot", "okx_spot"}
    for provider, rows in result.items():
        assert [row.venue_trade_id for row in rows] == [
            f"{provider}-2", f"{provider}-3",
        ]
        assert len(rows) == 2
        assert rows[0].event_time <= rows[1].event_time
    await store.engine.dispose()


@pytest.mark.asyncio
async def test_trade_id_conflicting_payload_is_rejected(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'conflict.db'}")
    await store.initialize()
    now = datetime.now(UTC)
    await store.save_venue_spot_trade_evidence(_trade(now))
    with pytest.raises(ValueError, match="Conflicting"):
        await store.save_venue_spot_trade_evidence(_trade(now, price="65001"))
    await store.engine.dispose()


@pytest.mark.asyncio
async def test_okx_l2_uses_adapter_source_id_and_native_sequence(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'okx-l2.db'}")
    await store.initialize()
    now = datetime.now(UTC)
    observation = _l2(now)
    snapshot_digest = observation["snapshot_payload_sha256"]
    observation.update({
        "provider_id": "okx_spot",
        "source_id": "okx_spot_l2",
        "endpoint_id": "okx_v5_public_spot_ws",
        "upstream_ids": ["exchange:okx"],
        "sequence_semantics": "okx_seq_id_prev_seq_id",
        "sequence_id": "9002",
        "sequence_metadata": {"seq_id": 9002, "prev_seq_id": -1, "action": "snapshot"},
        "evidence_hash_semantics": "okx_spot_l2_seqid_chain_v2",
        "evidence_sha256": hashlib.sha256(
            b"okx_spot-spot-l2-snapshot-v2:"
            + bytes.fromhex(snapshot_digest)
            + bytes.fromhex(hashlib.sha256(json.dumps(
                {"seq_id": 9002, "prev_seq_id": -1, "action": "snapshot"},
                sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            ).encode()).hexdigest())
        ).hexdigest(),
    })
    normalized_book = {
        "instrument": observation["instrument"],
        "sequence_id": observation["sequence_id"],
        "bids": observation["observation_payload"]["bids"],
        "asks": observation["observation_payload"]["asks"],
    }
    observation["normalized_book_sha256"] = hashlib.sha256(json.dumps(
        normalized_book, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode()).hexdigest()
    saved_id = await store.save_venue_spot_l2_evidence(observation)
    assert saved_id > 0
    await store.engine.dispose()


def _binance_l2(now):
    snapshot_digest = _digest("binance-snapshot")
    event_digest = _digest("binance-event")
    snapshot_chain = hashlib.sha256(
        b"binance-spot-l2-snapshot-v1:" + bytes.fromhex(snapshot_digest)
    ).hexdigest()
    event_chain = hashlib.sha256(
        b"binance-spot-l2-bridge-v1:"
        + bytes.fromhex(snapshot_chain)
        + bytes.fromhex(event_digest)
    ).hexdigest()
    book = {
        "symbol": "BTCUSDT", "last_update_id": 101,
        "bids": [["65000", "1"]], "asks": [["65001", "2"]],
    }
    normalized = hashlib.sha256(json.dumps(
        book, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode()).hexdigest()
    evidence = hashlib.sha256(
        b"binance-spot-l2-checkpoint-v1:"
        + bytes.fromhex(event_chain)
        + bytes.fromhex(normalized)
    ).hexdigest()
    return {
        "provider_id": "binance", "source_id": "binance_spot_l2",
        "instrument": "BTCUSDT", "base_asset": "BTC", "quote_asset": "USDT",
        "market_type": "spot",
        "endpoint_id": "binance_spot_ws_diff_depth+rest_depth_snapshot",
        "upstream_ids": ["exchange:binance"],
        "sequence_semantics": "binance_diff_depth_update_id_bridge_v1",
        "sequence_id": "101",
        "sequence_metadata": {
            "snapshot_update_id": 100, "first_update_id": 101,
            "latest_update_id": 101,
            "checkpoint_event_payload_sha256": [event_digest],
        },
        "event_time": now - timedelta(milliseconds=10), "received_at": now,
        "snapshot_received_at": now - timedelta(seconds=1),
        "persisted_at": now + timedelta(milliseconds=1),
        "snapshot_payload_sha256": snapshot_digest,
        "raw_payload_sha256": event_digest,
        "normalized_book_sha256": normalized,
        "previous_evidence_sha256": None, "evidence_sha256": evidence,
        "evidence_hash_semantics": (
            "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3"
        ),
        "applied_event_count": 1,
        "observation_payload": {
            "bids": book["bids"], "asks": book["asks"],
        },
    }


@pytest.mark.asyncio
async def test_binance_l2_native_checkpoint_evidence_is_persisted_idempotently(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'binance-l2.db'}")
    await store.initialize()
    observation = _binance_l2(datetime.now(UTC))
    first = await store.save_venue_spot_l2_evidence(observation)
    assert first > 0
    assert await store.save_venue_spot_l2_evidence(observation) == first
    await store.engine.dispose()
