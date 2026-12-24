from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from bot.kraken_spot_v2_adapter import KrakenSpotV2Adapter, kraken_v2_book_checksum
from bot.kraken_spot_v2_evidence_collector import (
    build_kraken_l2_evidence,
    build_kraken_trade_evidence,
)
from bot.kraken_spot_v2_integrity import (
    kraken_spot_l2_integrity,
    kraken_spot_trade_integrity,
)


def test_persisted_kraken_book_integrity_recomputes_checksum_and_chain():
    adapter = KrakenSpotV2Adapter()
    now = datetime.now(UTC)
    bids = {Decimal("60000.00"): Decimal("1.25000000")}
    asks = {Decimal("60001.00"): Decimal("2.50000000")}
    message = {
        "channel": "book", "type": "snapshot", "data": [{
            "symbol": "BTC/USD",
            "bids": [{"price": "60000.00", "qty": "1.25000000"}],
            "asks": [{"price": "60001.00", "qty": "2.50000000"}],
            "checksum": kraken_v2_book_checksum(bids, asks),
            "timestamp": (now - timedelta(milliseconds=10)).isoformat(),
        }],
    }
    observation = adapter.apply_book_message(message, received_at=now)
    payload = build_kraken_l2_evidence(observation)
    row = SimpleNamespace(**payload)
    assert kraken_spot_l2_integrity(row, "BTCUSD", "BTC", "USD")
    row.sequence_metadata = {**payload["sequence_metadata"], "checksum": 123}
    assert not kraken_spot_l2_integrity(row, "BTCUSD", "BTC", "USD")


def test_persisted_kraken_trade_integrity_recomputes_raw_and_normalized_digests():
    adapter = KrakenSpotV2Adapter(symbol="ETH/USDC")
    now = datetime.now(UTC)
    message = {
        "channel": "trade", "type": "update", "data": [{
            "symbol": "ETH/USDC", "trade_id": 321, "side": "buy",
            "price": "2000.1250", "qty": "0.5",
            "timestamp": (now - timedelta(milliseconds=10)).isoformat(),
            "ord_type": "market",
        }],
    }
    observation = adapter.parse_trade_message(message, received_at=now)[0]
    payload = build_kraken_trade_evidence(
        observation, base_asset="ETH", quote_asset="USDC",
    )
    row = SimpleNamespace(**payload)
    assert kraken_spot_trade_integrity(row, "ETHUSDC", "ETH", "USDC")
    row.trade_payload = {**payload["trade_payload"], "qty": "0.75"}
    assert not kraken_spot_trade_integrity(row, "ETHUSDC", "ETH", "USDC")
