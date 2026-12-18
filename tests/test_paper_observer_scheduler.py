from datetime import UTC, datetime, timedelta

import pytest

from bot.paper_observer_scheduler import (
    PaperObserverSettings,
    build_coingecko_mark_provider,
)


class FakeStore:
    async def get_paper_portfolio(self, strategy_id, *, event_limit=1):
        assert strategy_id == "observer-adapter-test"
        return {
            "status": "ACTIVE",
            "positions": [{"asset": "BTC", "quantity": "0.01"}],
        }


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


def test_observer_settings_are_disabled_by_default():
    assert PaperObserverSettings.from_env({}).enabled is False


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
