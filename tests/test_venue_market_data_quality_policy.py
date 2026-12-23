import pytest

from bot.venue_market_data_quality_policy import get_venue_quality_policy


def test_bybit_policy_requires_exact_provider_market_and_native_cursors():
    policy = get_venue_quality_policy("bybit_spot")
    assert policy is not None
    good = {
        "provider_id": "bybit_spot",
        "source_id": "bybit_spot_l2",
        "market_type": "spot",
        "endpoint_id": "bybit_v5_public_spot_ws",
        "upstream_roots": ("exchange:bybit",),
        "sequence_id": "500",
        "sequence_metadata": {"update_id": 500, "cross_sequence": 72},
    }
    assert policy.accepts_book(**good)
    assert not policy.accepts_book(**{**good, "market_type": "perpetual"})
    assert not policy.accepts_book(**{**good, "upstream_roots": ("exchange:other",)})
    assert not policy.accepts_book(**{
        **good, "sequence_metadata": {"update_id": 499, "cross_sequence": 72},
    })
    assert not policy.accepts_book(**{
        **good, "sequence_metadata": {"update_id": 500, "cross_sequence": -1},
    })


def test_okx_policy_requires_both_native_sequence_cursors():
    policy = get_venue_quality_policy("okx_spot")
    assert policy is not None
    good = {
        "provider_id": "okx_spot",
        "source_id": "okx_spot_l2",
        "market_type": "spot",
        "endpoint_id": "okx_spot_public_ws",
        "upstream_roots": ("exchange:okx",),
        "sequence_id": "900",
        "sequence_metadata": {"seq_id": 900, "prev_seq_id": 899},
    }
    assert policy.accepts_book(**good)
    assert not policy.accepts_book(**{
        **good, "sequence_metadata": {"seq_id": 900, "prev_seq_id": "899"},
    })


def test_coinbase_and_kraken_remain_disabled_until_integrity_evidence_is_wired():
    for provider_id in ("coinbase_exchange", "kraken_spot"):
        policy = get_venue_quality_policy(provider_id)
        assert policy is not None
        assert policy.enabled is False
        assert not policy.accepts_trades(
            provider_id=provider_id,
            source_id=policy.trade_source_id,
            market_type="spot",
            endpoint_id=policy.trade_endpoint_ids[0],
            upstream_roots=(policy.upstream_root,),
        )


def test_unknown_provider_fails_closed():
    assert get_venue_quality_policy("unknown_exchange") is None
