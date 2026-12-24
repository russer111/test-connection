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
        "sequence_metadata": {"seq_id": 900, "prev_seq_id": 899, "action": "update"},
    }
    assert policy.accepts_book(**good)
    assert not policy.accepts_book(**{
        **good, "sequence_metadata": {"seq_id": 900, "prev_seq_id": "899", "action": "update"},
    })
    snapshot = {
        **good,
        "sequence_id": "900",
        "sequence_metadata": {"seq_id": 900, "prev_seq_id": -1, "action": "snapshot"},
    }
    assert policy.accepts_book(**snapshot)
    assert not policy.accepts_book(**{
        **snapshot,
        "sequence_metadata": {"seq_id": 900, "prev_seq_id": 0, "action": "snapshot"},
    })


def test_coinbase_policy_identifiers_match_persisted_evidence_contract():
    policy = get_venue_quality_policy("coinbase_exchange")
    assert policy is not None
    assert policy.book_source_id == "coinbase_exchange_spot_l2"
    assert policy.trade_source_id == "coinbase_exchange_spot_trades"
    assert policy.book_endpoint_id == "coinbase_exchange_public_ws"
    assert policy.trade_endpoint_ids == ("coinbase_exchange_public_ws",)
    assert policy.enabled is False
    assert not policy.accepts_book(
        provider_id="coinbase_exchange",
        source_id=policy.book_source_id,
        market_type="spot",
        endpoint_id=policy.book_endpoint_id,
        upstream_roots=("exchange:coinbase",),
        sequence_id=None,
        sequence_metadata={},
    )


def test_coinbase_and_kraken_remain_disabled_until_full_live_qualification():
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



def test_binance_policy_matches_persisted_evidence_lineage():
    policy = get_venue_quality_policy("binance")
    assert policy is not None
    assert policy.book_source_id == "binance_spot_l2"
    assert policy.trade_source_id == "binance_spot_trades"
    assert policy.upstream_root == "exchange:binance"
    assert policy.accepts_book(
        provider_id="binance",
        source_id="binance_spot_l2",
        market_type="spot",
        endpoint_id="binance_spot_ws_diff_depth+rest_depth_snapshot",
        upstream_roots=("exchange:binance",),
        sequence_id="123456",
        sequence_metadata={"last_update_id": 123456},
    )
    assert policy.accepts_trades(
        provider_id="binance",
        source_id="binance_spot_trades",
        market_type="spot",
        endpoint_id="binance_spot_ws_aggtrade",
        upstream_roots=("exchange:binance",),
    )
    assert not policy.accepts_trades(
        provider_id="binance",
        source_id="binance_spot_aggtrade",
        market_type="spot",
        endpoint_id="binance_spot_ws_aggtrade",
        upstream_roots=("exchange:binance",),
    )


def test_kraken_policy_uses_exact_v2_checksum_semantics():
    policy = get_venue_quality_policy("kraken_spot")
    assert policy is not None
    assert policy.sequence_semantics == "kraken_v2_crc32_checksum"
    assert policy.book_source_id == "kraken_spot_l2"
    assert policy.trade_source_id == "kraken_spot_trades"
    assert policy.book_endpoint_id == "kraken_spot_v2_public_ws"
    assert policy.enabled is False
