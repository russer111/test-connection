from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from bot.coinbase_exchange_spot_adapter import CoinbaseExchangeSpotAdapter
from bot.kraken_spot_v2_adapter import KrakenSpotV2Adapter, kraken_v2_book_checksum
from bot.public_feed_compact_shadow import CompactShadowJournal


def stamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def test_compact_shadow_journal_persists_and_replays_both_native_providers(tmp_path):
    now = datetime.now(UTC)
    journal = CompactShadowJournal(tmp_path / "shadow.sqlite3", base="BTC", quote="USD")
    try:
        coinbase = CoinbaseExchangeSpotAdapter(product_id="BTC-USD", evidence_depth=10)
        cb_snapshot = {
            "type": "snapshot", "product_id": "BTC-USD",
            "time": stamp(now - timedelta(milliseconds=100)),
            "bids": [["60000.00", "1.2000"], ["59999.00", "2.000"]],
            "asks": [["60001.00", "1.1000"], ["60002.00", "3.000"]],
        }
        cb_obs = coinbase.apply_book_message(cb_snapshot, received_at=now)
        journal.accept("coinbase_exchange", cb_snapshot, cb_obs)
        cb_update = {
            "type": "l2update", "product_id": "BTC-USD",
            "time": stamp(now - timedelta(milliseconds=50)),
            "changes": [["buy", "60000.00", "0"], ["buy", "59998.50", "4.2500"]],
        }
        cb_obs = coinbase.apply_book_message(cb_update, received_at=now)
        journal.accept("coinbase_exchange", cb_update, cb_obs)

        kraken = KrakenSpotV2Adapter(symbol="BTC/USD", depth=10)
        bids = {Decimal("60000.00"): Decimal("1.25000000"), Decimal("59999.00"): Decimal("2.00000000")}
        asks = {Decimal("60001.00"): Decimal("2.50000000"), Decimal("60002.00"): Decimal("3.00000000")}
        kr_snapshot = {
            "channel": "book", "type": "snapshot",
            "data": [{
                "symbol": "BTC/USD",
                "bids": [{"price": format(p, "f"), "qty": format(q, "f")} for p, q in bids.items()],
                "asks": [{"price": format(p, "f"), "qty": format(q, "f")} for p, q in asks.items()],
                "checksum": kraken_v2_book_checksum(bids, asks),
                "timestamp": stamp(now - timedelta(milliseconds=100)),
            }],
        }
        kr_obs = kraken.apply_book_message(kr_snapshot, received_at=now)
        journal.accept("kraken_spot", kr_snapshot, kr_obs)
        next_bids = dict(bids)
        next_bids.pop(Decimal("59999.00"))
        next_bids[Decimal("59998.00")] = Decimal("4.00000000")
        kr_update = {
            "channel": "book", "type": "update",
            "data": [{
                "symbol": "BTC/USD",
                "bids": [
                    {"price": "59999.00", "qty": "0"},
                    {"price": "59998.00", "qty": "4.00000000"},
                ],
                "asks": [],
                "checksum": kraken_v2_book_checksum(next_bids, asks),
                "timestamp": stamp(now - timedelta(milliseconds=50)),
            }],
        }
        kr_obs = kraken.apply_book_message(kr_update, received_at=now)
        journal.accept("kraken_spot", kr_update, kr_obs)

        result = journal.verify()
        assert result["total_events"] == 4
        assert result["coinbase_exchange"]["final_book_parity"] is True
        assert result["kraken_spot"]["final_book_parity"] is True
        assert result["coinbase_exchange"]["event_count"] == 2
        assert result["kraken_spot"]["event_count"] == 2
        assert result["journal_bytes"] > 0
    finally:
        journal.close()
