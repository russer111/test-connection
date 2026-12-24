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
    # Kraken's published MATIC/USD snapshot fixture (checksum 2439117997).
    bids = {
        Decimal("0.5666"): Decimal("4831.75496356"),
        Decimal("0.5665"): Decimal("6658.22734739"),
        Decimal("0.5664"): Decimal("18724.91513344"),
        Decimal("0.5663"): Decimal("11563.92544914"),
        Decimal("0.5662"): Decimal("14006.65365711"),
        Decimal("0.5661"): Decimal("17454.85679807"),
        Decimal("0.566"): Decimal("18097.1547"),
        Decimal("0.5659"): Decimal("33644.89175666"),
        Decimal("0.5658"): Decimal("148.3464"),
        Decimal("0.5657"): Decimal("606.70854372"),
    }
    asks = {
        Decimal("0.5668"): Decimal("4410.79769741"),
        Decimal("0.5669"): Decimal("4655.40412487"),
        Decimal("0.567"): Decimal("49844.89424998"),
        Decimal("0.5671"): Decimal("24306.41678"),
        Decimal("0.5672"): Decimal("29783.25223475"),
        Decimal("0.5673"): Decimal("57234.71239278"),
        Decimal("0.5674"): Decimal("45065.04744"),
        Decimal("0.5675"): Decimal("5912.76380354"),
        Decimal("0.5676"): Decimal("42514.92434778"),
        Decimal("0.5677"): Decimal("36304.0847022"),
    }
    assert kraken_v2_book_checksum(bids, asks) == 2439117997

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
