from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import yaml

import pytest

from bot.market_data_quality import MarketDataQualityReport
from market_data_fixtures import TestOnlyTrustedMarketDataReport, bind_test_market_observation
from bot.models import MarketObservation
from bot.paper_controller import (
    DeterministicMockPaperEngine,
    PaperExecutionController,
    PaperRiskContext,
)
from bot.paper_observer import (
    get_paper_run_status,
    run_paper_observer_loop,
    start_paper_run,
)
from bot.risk_policy import RiskProfile
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint

from bot.paper_observer_scheduler import (
    PaperObserverSettings,
    build_coingecko_mark_provider,
    validate_observer_portfolio,
)


class FakeStore:
    def __init__(self, *, status="ACTIVE", positions=None):
        self.status = status
        self.positions = positions if positions is not None else [
            {"asset": "BTC", "quantity": "0.01"}
        ]

    async def get_paper_portfolio(self, strategy_id, *, event_limit=1):
        assert strategy_id == "observer-adapter-test"
        return {"status": self.status, "positions": self.positions}


class FakeQuotes:
    def __init__(self, *, stale=False, symbol="BTC", updated_at=None):
        self.stale = stale
        self.symbol = symbol
        self.updated_at = updated_at or datetime.now(UTC).isoformat()

    async def get_assets_by_ids(self, asset_ids):
        assert asset_ids == ["bitcoin"]
        return {
            "status": "stale" if self.stale else "fresh",
            "stale": self.stale,
            "data": [{
                "id": "bitcoin",
                "symbol": self.symbol,
                "current_price": 65000,
                "last_updated": self.updated_at,
            }],
        }


@pytest.mark.asyncio
async def test_observer_preflight_requires_active_portfolio_and_exact_asset_mapping():
    store = FakeStore()
    assert await validate_observer_portfolio(
        store=store, strategy_id="observer-adapter-test", asset_ids={"BTC": "bitcoin"}
    ) == ("BTC",)
    with pytest.raises(ValueError, match="paper_portfolio_unavailable"):
        await validate_observer_portfolio(
            store=FakeStore(status="CLOSED"),
            strategy_id="observer-adapter-test",
            asset_ids={"BTC": "bitcoin"},
        )
    for mapping in ({}, {"BTC": "bitcoin", "ETH": "ethereum"}):
        with pytest.raises(ValueError, match="paper_asset_mapping_coverage_mismatch"):
            await validate_observer_portfolio(
                store=store, strategy_id="observer-adapter-test", asset_ids=mapping
            )


def test_observer_settings_are_disabled_by_default():
    assert PaperObserverSettings.from_env({}).enabled is False


def test_isolated_demo_compose_is_persistent_local_and_observer_disabled():
    root = Path(__file__).resolve().parents[1]
    config = yaml.safe_load((root / "docker-compose.demo.yml").read_text(encoding="utf-8"))
    assert set(config["services"]) == {"demo-db", "demo-migrate", "demo-api"}
    assert config["services"]["demo-api"]["ports"] == ["127.0.0.1:${DEMO_PORT:-8001}:8000"]
    assert config["volumes"]["demo-postgres"]["name"] == "thorchain-demo-postgres"
    api_env = config["services"]["demo-api"]["environment"]
    assert api_env["PAPER_OBSERVER_ENABLED"] == "${PAPER_OBSERVER_ENABLED:-false}"


def test_docker_compose_passes_all_paper_observer_settings_to_api():
    compose_path = Path(__file__).resolve().parents[1] / "docker-compose.yml"
    config = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    api_environment = config["services"]["api"]["environment"]

    expected = {
        "PAPER_OBSERVER_ENABLED": "${PAPER_OBSERVER_ENABLED:-false}",
        "PAPER_OBSERVER_STRATEGY_ID": "${PAPER_OBSERVER_STRATEGY_ID:-}",
        "PAPER_OBSERVER_RUN_ID": "${PAPER_OBSERVER_RUN_ID:-}",
        "PAPER_OBSERVER_ASSET_IDS": "${PAPER_OBSERVER_ASSET_IDS:-}",
        "PAPER_OBSERVER_INTERVAL_SECONDS": "${PAPER_OBSERVER_INTERVAL_SECONDS:-60}",
        "PAPER_OBSERVER_MAX_MARK_AGE_SECONDS": "${PAPER_OBSERVER_MAX_MARK_AGE_SECONDS:-180}",
    }
    for key, value in expected.items():
        assert api_environment[key] == value
    assert api_environment["PAPER_OBSERVER_ENABLED"] == "${PAPER_OBSERVER_ENABLED:-false}"


def test_observer_settings_require_explicit_one_to_one_asset_mapping():
    settings = PaperObserverSettings.from_env({
        "PAPER_OBSERVER_ENABLED": "true",
        "PAPER_OBSERVER_STRATEGY_ID": "strategy-a",
        "PAPER_OBSERVER_RUN_ID": "run-a",
        "PAPER_OBSERVER_ASSET_IDS": '{"BTC":"bitcoin"}',
    })
    assert settings.enabled is True
    assert settings.asset_ids == {"BTC": "bitcoin"}
    assert settings.run_id == "run-a"


def test_observer_normalizes_provider_ids_to_lowercase():
    settings = PaperObserverSettings.from_env({
        "PAPER_OBSERVER_ENABLED": "true",
        "PAPER_OBSERVER_STRATEGY_ID": "strategy-a",
        "PAPER_OBSERVER_RUN_ID": "run-a",
        "PAPER_OBSERVER_ASSET_IDS": '{"BTC":"Bitcoin"}',
    })
    assert settings.asset_ids == {"BTC": "bitcoin"}


@pytest.mark.parametrize("mapping", [
    "{}",
    '{"BTC":"bitcoin","XBT":"bitcoin"}',
    '{"BTC":""}',
])
def test_observer_rejects_invalid_asset_mappings(mapping):
    with pytest.raises(ValueError):
        PaperObserverSettings.from_env({
            "PAPER_OBSERVER_ENABLED": "true",
            "PAPER_OBSERVER_STRATEGY_ID": "strategy-a",
            "PAPER_OBSERVER_RUN_ID": "run-a",
            "PAPER_OBSERVER_ASSET_IDS": mapping,
        })


@pytest.mark.asyncio
async def test_coingecko_adapter_emits_identity_pinned_fresh_mark():
    provider = build_coingecko_mark_provider(
        store=FakeStore(),
        quote_client=FakeQuotes(),
        asset_ids={"BTC": "bitcoin"},
        max_mark_age_seconds=180,
    )
    marks = await provider("observer-adapter-test")
    assert len(marks) == 1
    assert marks[0].asset == "BTC"
    assert marks[0].source == "coingecko_public_api"
    assert str(marks[0].mark_price) == "65000"


@pytest.mark.asyncio
async def test_coingecko_adapter_rejects_stale_cache_wrong_symbol_and_old_quote():
    for quotes in (
        FakeQuotes(stale=True),
        FakeQuotes(symbol="WBTC"),
        FakeQuotes(updated_at=(datetime.now(UTC) - timedelta(minutes=10)).isoformat()),
    ):
        provider = build_coingecko_mark_provider(
            store=FakeStore(),
            quote_client=quotes,
            asset_ids={"BTC": "bitcoin"},
            max_mark_age_seconds=180,
        )
        with pytest.raises(ValueError):
            await provider("observer-adapter-test")


@pytest.mark.asyncio
async def test_coingecko_adapter_never_guesses_missing_mapping():
    provider = build_coingecko_mark_provider(
        store=FakeStore(),
        quote_client=FakeQuotes(),
        asset_ids={},
        max_mark_age_seconds=180,
    )
    with pytest.raises(ValueError, match="mapping_missing"):
        await provider("observer-adapter-test")



def healthy_market_data_report(at, market):
    report = TestOnlyTrustedMarketDataReport(
        symbol="BTCUSDT",
        checked_at=at,
        status="healthy",
        reasons=(),
        candle_status="healthy",
        candle_history_status="healthy",
        candle_history_count=5,
        candle_history_gap_count=0,
        candle_history_future_dated=False,
        aggregate_trade_stream_status="healthy",
        orderbook_stream_status="healthy",
        flow_trade_status="fresh",
        flow_orderbook_status="healthy",
        trade_coverage="contiguous_in_sample",
        trade_age_seconds=1.0,
        trade_heartbeat_age_seconds=1.0,
        book_sample_age_seconds=1.0,
        book_heartbeat_age_seconds=1.0,
        book_sample_observed_at=market.observed_at,
        book_best_bid=str(market.bid),
        book_best_ask=str(market.ask),
        book_sample_update_id=12345,
        book_sample_symbol=market.metadata["source_symbol"],
        book_sample_venue=market.metadata["source_venue"],
        book_sample_source=market.metadata["source"],
        book_exchange_event_time=datetime.fromisoformat(market.metadata["exchange_event_time"]),
    )
    return bind_test_market_observation(report, market)


@pytest.mark.asyncio
async def test_coingecko_paper_observer_cycle_persists_and_recovers_from_database_restart(tmp_path):
    database_url = f"sqlite+aiosqlite:///{tmp_path / 'coingecko-observer.sqlite3'}"
    strategy_id = "coingecko-observer-e2e"
    run_id = "coingecko-observer-e2e-run"
    store = MarketStore(database_url)
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=strategy_id,
        initial_cash="1000",
        event_key="coingecko-observer-e2e-deposit",
    )

    at = datetime.now(UTC)
    market = MarketObservation(
        venue="paper",
        symbol="BTC/USD",
        observed_at=at,
        bid=Decimal("64999"),
        ask=Decimal("65001"),
        metadata={
            "source": "test_usd_spot_depth",
            "source_venue": "test-usd-venue",
            "source_symbol": "BTCUSD",
            "quote_currency": "USD",
            "source_update_id": "12345",
            "exchange_event_time": at.isoformat(),
        },
    )
    risk_context = PaperRiskContext(
        profile=RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0),
        profile_version="coingecko-observer-e2e-v1",
        equity_observations=(
            EquityPoint(at - timedelta(hours=1), 1000.0),
            EquityPoint(at, 1000.0),
        ),
        daily_loss_pct=0.0,
        max_asset_exposure_pct=10.0,
        market_data_quality=healthy_market_data_report(at, market),
        risk_gateway_healthy=True,
        accounting_reconciled=True,
    )
    execution = await PaperExecutionController(store).execute_once(
        adapter=DeterministicMockPaperEngine(
            strategy_id=strategy_id,
            quantity=Decimal("0.001"),
            estimated_fee=Decimal("0.06"),
        ),
        market=market,
        risk_context=risk_context,
        intent_key="coingecko-observer-e2e-risk",
        fill_event_key="coingecko-observer-e2e-fill",
    )
    assert execution.status == "filled"

    quotes = FakeQuotes(
        updated_at=(datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    )
    provider = build_coingecko_mark_provider(
        store=store,
        quote_client=quotes,
        asset_ids={"BTC": "bitcoin"},
        max_mark_age_seconds=180,
    )
    await start_paper_run(
        store,
        run_id=run_id,
        strategy_id=strategy_id,
        config={
            "provider": "coingecko_public_api",
            "asset_ids": {"BTC": "bitcoin"},
            "live_execution_enabled": False,
        },
    )
    loop_result = await run_paper_observer_loop(
        store,
        run_id=run_id,
        mark_provider=provider,
        interval_seconds=15,
        max_mark_age_seconds=30,
        max_cycles=1,
    )
    assert loop_result["cycles_this_process"] == 1
    assert loop_result["run"]["complete_count"] == 1
    history = await store.get_paper_equity_history(strategy_id)
    assert history["snapshot_count"] == 1
    assert Decimal(history["points"][0]["equity_usd"]) > Decimal("0")
    await store.close()

    recovered = MarketStore(database_url)
    await recovered.initialize()
    status = await get_paper_run_status(recovered, run_id=run_id)
    assert status["status"] == "RUNNING"
    assert status["observations_count"] == 1
    assert status["complete_count"] == 1
    recovered_history = await recovered.get_paper_equity_history(strategy_id)
    assert recovered_history["snapshot_count"] == 1
    await recovered.close()
