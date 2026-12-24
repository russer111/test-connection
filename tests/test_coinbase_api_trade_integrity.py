"""Coinbase raw trade provenance and maker/taker normalization checks."""
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from bot.api import _coinbase_exchange_spot_trade_evidence_integrity


def _digest(payload):
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _row():
    event_time = datetime.now(UTC).replace(microsecond=0)
    raw = {
        "type": "match",
        "trade_id": 12345,
        "product_id": "BTC-USDT",
        "side": "buy",
        "price": "65000",
        "size": "0.002",
        "time": event_time.isoformat().replace("+00:00", "Z"),
    }
    canonical = {
        "provider_id": "coinbase_exchange",
        "instrument": "BTCUSDT",
        "market_type": "spot",
        "venue_trade_id": "12345",
        "side": "sell",
        "price": "65000",
        "base_quantity": "0.002",
        "quote_quantity": "130",
        "event_time": event_time.isoformat(),
    }
    return SimpleNamespace(
        provider_id="coinbase_exchange",
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        market_type="spot",
        source_id="coinbase_exchange_spot_trades",
        upstream_ids=["exchange:coinbase"],
        endpoint_id="coinbase_exchange_public_ws",
        venue_trade_id="12345",
        event_time=event_time,
        side="sell",
        price="65000",
        base_quantity="0.002",
        quote_quantity="130",
        trade_payload=raw,
        raw_payload_sha256=_digest(raw),
        normalized_payload_sha256=_digest(canonical),
    )


def test_coinbase_trade_integrity_verifies_maker_to_taker_side():
    row = _row()
    assert _coinbase_exchange_spot_trade_evidence_integrity(
        row, "BTCUSDT", "BTC", "USDT",
    )
    row.side = "buy"
    assert not _coinbase_exchange_spot_trade_evidence_integrity(
        row, "BTCUSDT", "BTC", "USDT",
    )


def test_coinbase_trade_integrity_rejects_raw_payload_tampering():
    row = _row()
    row.trade_payload["price"] = "65001"
    assert not _coinbase_exchange_spot_trade_evidence_integrity(
        row, "BTCUSDT", "BTC", "USDT",
    )


def test_coinbase_trade_integrity_rejects_quote_pair_substitution():
    row = _row()
    assert not _coinbase_exchange_spot_trade_evidence_integrity(
        row, "BTCUSDC", "BTC", "USDC",
    )
