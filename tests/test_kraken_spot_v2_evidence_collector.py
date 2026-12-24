from datetime import UTC, datetime, timedelta
from decimal import Decimal

from bot.kraken_spot_v2_adapter import KrakenSpotV2Adapter, kraken_v2_book_checksum
from bot.kraken_spot_v2_evidence_collector import (
    ENDPOINT_ID,
    build_kraken_l2_evidence,
    build_kraken_trade_evidence,
)


def test_kraken_l2_bridge_persists_provider_native_checksum_metadata():
    adapter = KrakenSpotV2Adapter()
    now = datetime.now(UTC)
    bids = {Decimal("60000.00"): Decimal("1.25000000")}
    asks = {Decimal("60001.00"): Decimal("2.50000000")}
    message = {
        "channel": "book",
        "type": "snapshot",
        "data": [{
            "symbol": "BTC/USD",
            "bids": [{"price": "60000.00", "qty": "1.25000000"}],
            "asks": [{"price": "60001.00", "qty": "2.50000000"}],
            "checksum": kraken_v2_book_checksum(bids, asks),
            "timestamp": (now - timedelta(milliseconds=10)).isoformat(),
        }],
    }
    observation = adapter.apply_book_message(message, received_at=now)
    payload = build_kraken_l2_evidence(observation)
    assert payload["provider_id"] == "kraken_spot"
    assert payload["endpoint_id"] == ENDPOINT_ID
    assert payload["sequence_id"] is None
    assert payload["sequence_metadata"]["checksum_valid"] is True
    assert payload["applied_event_count"] == 0


def test_kraken_trade_bridge_uses_exact_spot_assets_and_venue_local_id():
    adapter = KrakenSpotV2Adapter(symbol="ETH/USDC")
    now = datetime.now(UTC)
    message = {
        "channel": "trade", "type": "update", "data": [{
            "symbol": "ETH/USDC", "trade_id": 987654, "side": "sell",
            "price": "2000.1250", "qty": "0.5",
            "timestamp": (now - timedelta(milliseconds=10)).isoformat(),
            "ord_type": "limit",
        }],
    }
    observation = adapter.parse_trade_message(message, received_at=now)[0]
    payload = build_kraken_trade_evidence(
        observation, base_asset="ETH", quote_asset="USDC",
    )
    assert payload["instrument"] == "ETHUSDC"
    assert payload["base_asset"] == "ETH"
    assert payload["quote_asset"] == "USDC"
    assert payload["venue_trade_id"] == "987654"
    assert payload["side"] == "sell"
    assert payload["endpoint_id"] == ENDPOINT_ID
