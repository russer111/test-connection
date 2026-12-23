from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from bot.canonical_source_registry import CanonicalRootRegistry, SourceVersionRootBinding
from bot.storage import MarketStore, PaperLedgerEvent, _validate_btc_quote_event_time
from bot.paper_btc_valuation import value_paper_positions_in_btc


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
APPROVED = {"spot-venue-a"}
POSITION = {"asset": "RUNE", "quantity": "100", "average_cost": "0.00009"}
QUOTE = {
    "base_asset": "RUNE", "quote_asset": "BTC", "price": "0.0001",
    "event_time": (NOW - timedelta(seconds=15)).isoformat(),
    "market_type": "spot", "source_id": "spot-venue-a", "source_version": 1,
    "upstream_ids": ["venue-a-public-spot"],
}


def _quorum_registry():
    sources = (("spot-venue-a", "exchange:a"), ("spot-venue-b", "exchange:b"), ("spot-venue-c", "exchange:c"))
    return CanonicalRootRegistry(
        registry_version=1,
        canonical_roots=tuple(root for _, root in sources),
        aliases=(),
        bindings=tuple(
            SourceVersionRootBinding(source, 1, source, root, root)
            for source, root in sources
        ),
    )


def value(**overrides):
    args = {
        "cash_balance": "0.12499", "positions": [POSITION], "quotes": [QUOTE],
        "approved_source_ids": APPROVED, "canonical_root_registry": _quorum_registry(),
        "observed_at": NOW,
    }
    args.update(overrides)
    return value_paper_positions_in_btc(**args)


@pytest.mark.parametrize(
    ("event_offset", "max_age", "valid"),
    [
        (timedelta(seconds=-180), 180, True),
        (timedelta(seconds=-181), 180, False),
        (timedelta(seconds=0), 180, True),
        (timedelta(seconds=1), 180, False),
    ],
)
def test_btc_quote_freshness_is_relative_to_snapshot_time(event_offset, max_age, valid):
    event_time = NOW + event_offset
    if valid:
        _validate_btc_quote_event_time(event_time, NOW, max_age)
    else:
        with pytest.raises(ValueError, match="freshness window"):
            _validate_btc_quote_event_time(event_time, NOW, max_age)


def test_btc_quote_freshness_rejects_invalid_policy_and_naive_timestamps():
    with pytest.raises(ValueError, match="policy or timestamps"):
        _validate_btc_quote_event_time(NOW, NOW, 0)
    with pytest.raises(ValueError, match="policy or timestamps"):
        _validate_btc_quote_event_time(NOW.replace(tzinfo=None), NOW, 180)



def test_btc_quote_future_skew_is_explicit_and_bounded():
    _validate_btc_quote_event_time(
        NOW + timedelta(seconds=2), NOW, 180, max_future_skew_seconds=2,
    )
    with pytest.raises(ValueError, match="freshness window"):
        _validate_btc_quote_event_time(
            NOW + timedelta(seconds=3), NOW, 180, max_future_skew_seconds=2,
        )


def test_btc_valuation_applies_future_skew_to_quote_and_constituents():
    within = {**QUOTE, "event_time": (NOW + timedelta(seconds=1)).isoformat()}
    result = value(quotes=[within], max_future_skew_seconds=2)
    assert result["status"] == "complete"
    beyond = {**QUOTE, "event_time": (NOW + timedelta(seconds=3)).isoformat()}
    result = value(quotes=[beyond], max_future_skew_seconds=2)
    assert result["status"] == "unavailable"


def test_btc_equity_uses_direct_asset_btc_quote_and_decimal_accounting():
    result = value()
    assert result["status"] == "complete"
    assert result["base_currency"] == "BTC"
    assert Decimal(result["market_value"]) == Decimal("0.0100")
    assert Decimal(result["unrealized_pnl"]) == Decimal("0.0010")
    assert Decimal(result["equity"]) == Decimal("0.13499")
    assert result["valued_positions"][0]["instrument"] == "RUNE/BTC"
    assert result["live_execution_enabled"] is False


def test_btc_cash_only_portfolio_is_valued_without_market_quotes():
    result = value(cash_balance="0.135", positions=[], quotes=[])
    assert result["status"] == "complete"
    assert Decimal(result["equity"]) == Decimal("0.135")
    assert Decimal(result["market_value"]) == 0


@pytest.mark.parametrize("changes", [
    {"quote_asset": "USD"},
    {"market_type": "perpetual"},
    {"source_id": "unapproved-source"},
    {"source_version": 0},
    {"upstream_ids": []},
])
def test_wrong_quote_currency_market_or_provenance_is_rejected(changes):
    result = value(quotes=[{**QUOTE, **changes}])
    assert result["status"] == "unavailable"
    assert result["equity"] is None


def test_stale_and_future_quotes_are_rejected():
    stale = {**QUOTE, "event_time": (NOW - timedelta(minutes=5)).isoformat()}
    future = {**QUOTE, "event_time": (NOW + timedelta(seconds=1)).isoformat()}
    assert value(quotes=[stale])["equity"] is None
    assert value(quotes=[future])["equity"] is None


def test_missing_or_ambiguous_direct_pair_never_creates_total_equity():
    assert value(quotes=[])["equity"] is None
    assert value(quotes=[QUOTE, QUOTE])["equity"] is None


def test_usd_price_shape_is_not_accepted_as_btc_quote():
    usd_only = {
        "id": "rune", "symbol": "RUNE", "current_price": "5.0",
        "last_updated": NOW.isoformat(),
    }
    result = value(quotes=[usd_only])
    assert result["equity"] is None


def test_naive_observation_time_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        value(observed_at=datetime(2026, 12, 20, 12, 0))



@pytest.mark.asyncio
async def test_btc_valuation_snapshots_are_currency_checked_idempotent_and_append_only():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id="btc-valuation-storage-test", initial_cash="0.135",
        base_currency="BTC", event_key="btc-valuation-opening",
    )
    first = {
        "status": "complete", "base_currency": "BTC",
        "observed_at": NOW.isoformat(), "equity": "0.135",
        "cash_balance": "0.135", "market_value": "0",
        "unrealized_pnl": "0", "live_execution_enabled": False,
        "position_count": 0, "valued_position_count": 0, "valued_positions": [],
        "market_evidence": {"reports": {}},
    }
    saved = await store.record_paper_portfolio_valuation_snapshot(
        strategy_id="btc-valuation-storage-test", snapshot_key="btc-snapshot-1",
        valuation=first,
    )
    replay = await store.record_paper_portfolio_valuation_snapshot(
        strategy_id="btc-valuation-storage-test", snapshot_key="btc-snapshot-1",
        valuation=first,
    )
    assert saved["replayed"] is False
    assert replay["replayed"] is True
    async with store.engine.connect() as connection:
        raw_amount = await connection.scalar(text(
            "SELECT equity FROM paper_portfolio_valuation_snapshots "
            "WHERE snapshot_key = 'btc-snapshot-1'"
        ))
    assert raw_amount == "0.135"
    assert isinstance(raw_amount, str)

    second = {
        **first, "observed_at": (NOW + timedelta(minutes=1)).isoformat(),
    }
    await store.record_paper_portfolio_valuation_snapshot(
        strategy_id="btc-valuation-storage-test", snapshot_key="btc-snapshot-2",
        valuation=second,
    )
    history = await store.get_paper_portfolio_valuation_history("btc-valuation-storage-test")
    assert history["base_currency"] == "BTC"
    assert history["snapshot_count"] == 2
    assert Decimal(history["points"][0]["equity"]) == Decimal("0.135")
    assert Decimal(history["max_drawdown_pct"]) == Decimal("0")
    await store.close()


@pytest.mark.asyncio
async def test_btc_snapshot_rejects_tampered_append_only_ledger():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-valuation-ledger-tamper"
    await store.open_paper_portfolio(
        strategy_id=strategy, initial_cash="0.135",
        base_currency="BTC", event_key="btc-valuation-ledger-tamper-opening",
    )
    async with store.sessions() as session:
        event = await session.scalar(
            select(PaperLedgerEvent).where(
                PaperLedgerEvent.event_key == "btc-valuation-ledger-tamper-opening"
            )
        )
        event.payload = {**event.payload, "initial_cash": "9"}
        await session.commit()
    valuation = {
        "status": "complete", "base_currency": "BTC",
        "observed_at": NOW.isoformat(), "equity": "0.135",
        "cash_balance": "0.135", "market_value": "0",
        "unrealized_pnl": "0", "live_execution_enabled": False,
        "position_count": 0, "valued_position_count": 0, "valued_positions": [],
        "market_evidence": {"reports": {}},
    }
    with pytest.raises(ValueError, match="BTC paper ledger reconciliation failed"):
        await store.record_paper_portfolio_valuation_snapshot(
            strategy_id=strategy, snapshot_key="btc-ledger-tamper-snapshot",
            valuation=valuation,
        )
    await store.close()


@pytest.mark.asyncio
async def test_btc_snapshot_cannot_be_written_to_usd_portfolio():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id="usd-valuation-storage-test", initial_cash="100",
        event_key="usd-valuation-opening",
    )
    valuation = {
        "status": "complete", "base_currency": "BTC",
        "observed_at": NOW.isoformat(), "equity": "0.135",
        "cash_balance": "0.135", "market_value": "0",
        "unrealized_pnl": "0", "live_execution_enabled": False,
        "position_count": 0, "valued_position_count": 0, "valued_positions": [],
    }
    with pytest.raises(ValueError, match="does not match"):
        await store.record_paper_portfolio_valuation_snapshot(
            strategy_id="usd-valuation-storage-test", snapshot_key="wrong-currency",
            valuation=valuation,
        )
    await store.close()



def test_invalid_quorum_metadata_cannot_fall_back_to_representative_single_source():
    evidence = [
        {
            "source_id": "spot-venue-a", "source_version": 1,
            "upstream_ids": ["shared-upstream"],
            "event_time": (NOW - timedelta(seconds=1)).isoformat(),
            "price_btc": "0.0001",
        },
        {
            "source_id": "spot-venue-b", "source_version": 1,
            "upstream_ids": ["shared-upstream"],
            "event_time": (NOW - timedelta(seconds=1)).isoformat(),
            "price_btc": "0.0001",
        },
    ]
    quote = {
        **QUOTE,
        "quorum_evidence": evidence,
        "required_sources": 2,
        "max_deviation_bps": "0",
        "max_allowed_deviation_bps": "50",
    }
    result = value(
        quotes=[quote],
        approved_source_ids={"spot-venue-a", "spot-venue-b", "spot-venue-c"},
    )
    assert result["status"] == "unavailable"
    assert result["equity"] is None



def _valid_quorum_quote():
    prices = [Decimal("0.000099"), Decimal("0.0001"), Decimal("0.000101")]
    median = Decimal("0.0001")
    deviation = max(abs(item - median) / median * Decimal("10000") for item in prices)
    evidence = [
        {
            "source_id": f"spot-venue-{letter}",
            "source_version": 1,
            "provider_id": f"spot-venue-{letter}",
            "upstream_ids": [f"exchange:{letter}"],
            "declared_upstream_ids": [f"exchange:{letter}"],
            "canonical_root_registry_version": 1,
            "canonical_root_registry_sha256": _quorum_registry().sha256,
            "canonical_source_version_pin_sha256": "f" * 64,
            "event_time": (NOW - timedelta(seconds=10)).isoformat(),
            "price_btc": str(price),
        }
        for letter, price in zip(("a", "b", "c"), prices)
    ]
    return {
        **QUOTE,
        "price": str(median),
        "event_time": (NOW - timedelta(seconds=10)).isoformat(),
        "source_id": "spot-venue-a",
        "source_version": 1,
        "upstream_ids": ["exchange:a", "exchange:b", "exchange:c"],
        "quorum_evidence": evidence,
        "required_sources": 3,
        "max_deviation_bps": str(deviation),
        "max_allowed_deviation_bps": "150",
    }


def test_valid_quorum_requires_exact_median_and_recomputed_dispersion():
    result = value(
        quotes=[_valid_quorum_quote()],
        approved_source_ids={"spot-venue-a", "spot-venue-b", "spot-venue-c"},
    )
    assert result["status"] == "complete"
    assert result["valued_positions"][0]["price_btc"] == "0.0001"


def test_quorum_requires_one_consistent_canonical_registry_attestation():
    missing = _valid_quorum_quote()
    del missing["quorum_evidence"][0]["canonical_root_registry_sha256"]
    result = value(
        quotes=[missing],
        approved_source_ids={"spot-venue-a", "spot-venue-b", "spot-venue-c"},
    )
    assert result["status"] == "unavailable"
    assert result["equity"] is None

    mixed = _valid_quorum_quote()
    mixed["quorum_evidence"][1]["canonical_root_registry_sha256"] = "b" * 64
    result = value(
        quotes=[mixed],
        approved_source_ids={"spot-venue-a", "spot-venue-b", "spot-venue-c"},
    )
    assert result["status"] == "unavailable"
    assert result["equity"] is None


def test_quorum_is_rejected_when_supplied_registry_does_not_match_attestation():
    alternate = CanonicalRootRegistry(
        registry_version=1,
        canonical_roots=("exchange:other-a", "exchange:other-b", "exchange:other-c"),
        aliases=(),
        bindings=tuple(
            SourceVersionRootBinding(
                source, 1, source, f"exchange:other-{letter}", f"exchange:other-{letter}"
            )
            for source, letter in (
                ("spot-venue-a", "a"), ("spot-venue-b", "b"), ("spot-venue-c", "c")
            )
        ),
    )
    result = value(
        quotes=[_valid_quorum_quote()],
        canonical_root_registry=alternate,
        approved_source_ids={"spot-venue-a", "spot-venue-b", "spot-venue-c"},
    )
    assert result["status"] == "unavailable"
    assert result["equity"] is None


def test_quorum_cannot_underreport_dispersion():
    quote = _valid_quorum_quote()
    quote["max_deviation_bps"] = "0"
    result = value(
        quotes=[quote],
        approved_source_ids={"spot-venue-a", "spot-venue-b", "spot-venue-c"},
    )
    assert result["status"] == "unavailable"
    assert result["equity"] is None


def test_quorum_rejects_stale_constituent_even_if_aggregate_mark_is_fresh():
    quote = _valid_quorum_quote()
    quote["quorum_evidence"][0]["event_time"] = (NOW - timedelta(minutes=10)).isoformat()
    result = value(
        quotes=[quote],
        approved_source_ids={"spot-venue-a", "spot-venue-b", "spot-venue-c"},
    )
    assert result["status"] == "unavailable"
    assert result["equity"] is None


def test_btc_valuation_multiplies_high_precision_quantity_and_price_without_truncation():
    from decimal import localcontext

    from bot.paper_btc_valuation import value_paper_positions_in_btc

    quantity = Decimal("0.123456789012345678")
    price = Decimal("0.000000012345678901")
    average_cost = Decimal("0.000000011111111111")
    with localcontext() as context:
        context.prec = 80
        expected_value = quantity * price
        expected_cost = quantity * average_cost
    result = value_paper_positions_in_btc(
        cash_balance="0.135",
        positions=[{
            "asset": "RUNE",
            "quantity": str(quantity),
            "average_cost": str(average_cost),
        }],
        quotes=[{
            "base_asset": "RUNE",
            "quote_asset": "BTC",
            "price": str(price),
            "event_time": NOW.isoformat(),
            "market_type": "spot",
            "source_id": "thorchain_midgard",
            "source_version": 1,
            "upstream_ids": ["thorchain"],
        }],
        approved_source_ids={"thorchain_midgard"},
        observed_at=NOW,
    )
    assert Decimal(result["market_value"]) == expected_value
    assert Decimal(result["valued_positions"][0]["cost_basis_btc"]) == expected_cost


@pytest.mark.asyncio
async def test_btc_valuation_history_drawdown_uses_lifetime_peak_outside_requested_window():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy_id = "btc-lifetime-drawdown-test"
    await store.open_paper_portfolio(
        strategy_id=strategy_id,
        initial_cash="0.2",
        base_currency="USD",
        event_key="btc-lifetime-drawdown-opening",
    )
    snapshots = [
        ("btc-lifetime-peak", NOW, "0.2"),
        ("btc-lifetime-trough", NOW + timedelta(minutes=1), "0.1"),
        ("btc-lifetime-recovery", NOW + timedelta(minutes=2), "0.15"),
    ]
    for key, observed_at, equity in snapshots:
        valuation = {
            "status": "complete",
            "base_currency": "USD",
            "observed_at": observed_at.isoformat(),
            "equity": equity,
            "cash_balance": equity,
            "market_value": "0",
            "unrealized_pnl": "0",
            "live_execution_enabled": False,
            "position_count": 0,
            "valued_position_count": 0,
            "valued_positions": [],
        }
        await store.record_paper_portfolio_valuation_snapshot(
            strategy_id=strategy_id,
            snapshot_key=key,
            valuation=valuation,
        )

    history = await store.get_paper_portfolio_valuation_history(strategy_id, limit=2)
    assert history["snapshot_count"] == 2
    assert Decimal(history["max_drawdown_pct"]) == Decimal("50")
    assert len(history["points"]) == 2
    assert Decimal(history["points"][0]["peak_equity"]) == Decimal("0.2")
    assert Decimal(history["points"][0]["drawdown_pct"]) == Decimal("50")
    assert Decimal(history["points"][1]["peak_equity"]) == Decimal("0.2")
    await store.close()
