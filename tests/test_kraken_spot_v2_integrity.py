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



def test_kraken_v2_checksum_matches_official_documentation_fixture():
    # Kraken's published BTC/USD v2 checksum fixture (checksum 3310070434).
    bids = {
        Decimal("45283.5"): Decimal("0.10000000"),
        Decimal("45283.4"): Decimal("1.54582015"),
        Decimal("45282.1"): Decimal("0.10000000"),
        Decimal("45281.0"): Decimal("0.10000000"),
        Decimal("45280.3"): Decimal("1.54592586"),
        Decimal("45279.0"): Decimal("0.07990000"),
        Decimal("45277.6"): Decimal("0.03310103"),
        Decimal("45277.5"): Decimal("0.30000000"),
        Decimal("45277.3"): Decimal("1.54602737"),
        Decimal("45276.6"): Decimal("0.15445238"),
    }
    asks = {
        Decimal("45285.2"): Decimal("0.00100000"),
        Decimal("45286.4"): Decimal("1.54571953"),
        Decimal("45286.6"): Decimal("1.54571109"),
        Decimal("45289.6"): Decimal("1.54560911"),
        Decimal("45290.2"): Decimal("0.15890660"),
        Decimal("45291.8"): Decimal("1.54553491"),
        Decimal("45294.7"): Decimal("0.04454749"),
        Decimal("45296.1"): Decimal("0.35380000"),
        Decimal("45297.5"): Decimal("0.09945542"),
        Decimal("45299.5"): Decimal("0.18772827"),
    }
    assert kraken_v2_book_checksum(bids, asks) == 3310070434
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
    assert payload["sequence_semantics"] == "kraken_v2_crc32_checksum"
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
