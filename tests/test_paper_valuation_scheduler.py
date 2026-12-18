import asyncio
import json

import pytest

from bot.paper_valuation_scheduler import PaperValuationSettings, run_paper_valuation_scheduler


def test_scheduler_is_disabled_by_default():
    settings = PaperValuationSettings.from_env({})
    assert settings.enabled is False


def test_scheduler_parses_explicit_valid_configuration():
    settings = PaperValuationSettings.from_env({
        "PAPER_VALUATION_ENABLED": "true",
        "PAPER_VALUATION_STRATEGY_ID": "thorchain-btc",
        "PAPER_ASSET_IDS": json.dumps({"BTC": "bitcoin", "RUNE": "thorchain"}),
        "PAPER_VALUATION_INTERVAL_SECONDS": "300",
        "PAPER_QUOTE_MAX_AGE_SECONDS": "180",
    })
    assert settings.enabled is True
    assert settings.asset_ids == {"BTC": "bitcoin", "RUNE": "thorchain"}


@pytest.mark.parametrize("env", [
    {"PAPER_VALUATION_ENABLED": "yes"},
    {"PAPER_VALUATION_ENABLED": "true"},
    {"PAPER_VALUATION_ENABLED": "true", "PAPER_VALUATION_STRATEGY_ID": "x", "PAPER_ASSET_IDS": "[]"},
    {"PAPER_VALUATION_ENABLED": "true", "PAPER_VALUATION_STRATEGY_ID": "x", "PAPER_ASSET_IDS": "{bad"},
    {"PAPER_VALUATION_ENABLED": "true", "PAPER_VALUATION_STRATEGY_ID": "x", "PAPER_ASSET_IDS": '{"BTC":"bitcoin","XBT":"bitcoin"}'},
    {"PAPER_VALUATION_ENABLED": "true", "PAPER_VALUATION_STRATEGY_ID": "x", "PAPER_ASSET_IDS": '{"BTC":"Bitcoin"}'},
    {"PAPER_VALUATION_ENABLED": "true", "PAPER_VALUATION_STRATEGY_ID": "x", "PAPER_ASSET_IDS": '{"BTC":"bitcoin"}', "PAPER_VALUATION_INTERVAL_SECONDS": "10"},
    {"PAPER_VALUATION_ENABLED": "true", "PAPER_VALUATION_STRATEGY_ID": "x", "PAPER_ASSET_IDS": '{"BTC":"bitcoin"}', "PAPER_QUOTE_MAX_AGE_SECONDS": "9999"},
])
def test_invalid_enabled_configuration_fails_closed(env):
    with pytest.raises(ValueError):
        PaperValuationSettings.from_env(env)


def test_scheduler_runs_one_cycle_then_propagates_cancellation():
    calls = []

    async def collector(**kwargs):
        calls.append(kwargs)
        return {"persisted": True}

    async def stop(_seconds):
        raise asyncio.CancelledError

    settings = PaperValuationSettings(enabled=True, strategy_id="test", asset_ids={"BTC": "bitcoin"})
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run_paper_valuation_scheduler(
            store=object(), quote_client=object(), settings=settings,
            collector=collector, sleep=stop,
        ))
    assert len(calls) == 1
    assert calls[0]["strategy_id"] == "test"
