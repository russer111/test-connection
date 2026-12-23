from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bot.venue_market_data_storage import VenueSpotL2Evidence, VenueSpotTradeEvidence


def _trade(provider: str, trade_id: str) -> VenueSpotTradeEvidence:
    now = datetime.now(UTC)
    return VenueSpotTradeEvidence(
        provider_id=provider,
        source_id=f"{provider}_spot_trades",
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        market_type="spot",
        endpoint_id=f"{provider}_public_spot_ws",
        upstream_ids=[f"exchange:{provider}"],
        venue_trade_id=trade_id,
        event_time=now,
        received_at=now,
        persisted_at=now,
        side="buy",
        price="65000.10",
        base_quantity="0.001",
        quote_quantity="65.0001",
        raw_payload_sha256="a" * 64,
        normalized_payload_sha256="b" * 64,
        trade_payload={"id": trade_id},
    )


def test_trade_ids_are_scoped_to_provider_and_instrument():
    engine = create_engine("sqlite://")
    VenueSpotTradeEvidence.__table__.create(engine)
    with Session(engine) as session:
        session.add_all([_trade("bybit_spot", "123"), _trade("okx_spot", "123")])
        session.commit()
        assert session.query(VenueSpotTradeEvidence).count() == 2


def test_duplicate_trade_id_within_same_provider_is_rejected():
    engine = create_engine("sqlite://")
    VenueSpotTradeEvidence.__table__.create(engine)
    with Session(engine) as session:
        session.add(_trade("bybit_spot", "123"))
        session.commit()
        session.add(_trade("bybit_spot", "123"))
        with pytest.raises(IntegrityError):
            session.commit()


def test_l2_evidence_identity_keeps_provider_and_sequence_semantics():
    engine = create_engine("sqlite://")
    VenueSpotL2Evidence.__table__.create(engine)
    now = datetime.now(UTC)
    row = VenueSpotL2Evidence(
        provider_id="bybit_spot",
        source_id="bybit_spot_l2",
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        market_type="spot",
        endpoint_id="bybit_v5_public_spot_ws",
        upstream_ids=["exchange:bybit"],
        sequence_semantics="bybit_update_id_and_cross_sequence",
        sequence_id="9001",
        sequence_metadata={"update_id": 9001, "cross_sequence": 77},
        event_time=now,
        received_at=now,
        snapshot_received_at=now,
        persisted_at=now,
        snapshot_payload_sha256="a" * 64,
        raw_payload_sha256="b" * 64,
        normalized_book_sha256="c" * 64,
        previous_evidence_sha256=None,
        evidence_sha256="d" * 64,
        evidence_hash_semantics="sha256_chain_v1",
        applied_event_count=1,
        observation_payload={"bids": [["65000", "1"]], "asks": [["65001", "1"]]},
    )
    with Session(engine) as session:
        session.add(row)
        session.commit()
        saved = session.query(VenueSpotL2Evidence).one()
        assert saved.sequence_metadata == {"update_id": 9001, "cross_sequence": 77}
        assert saved.market_type == "spot"
