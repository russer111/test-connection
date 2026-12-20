import asyncio
import json

import pytest

from bot.paper_btc_valuation_scheduler import (
    PaperBtcValuationSettings,
    run_paper_btc_valuation_scheduler,
)


def test_btc_valuation_scheduler_is_disabled_by_default():
    assert PaperBtcValuationSettings.from_env({}).enabled is False


def test_btc_valuation_scheduler_parses_explicit_configuration():
    settings = PaperBtcValuationSettings.from_env({
        "PAPER_BTC_VALUATION_ENABLED": "true",
        "PAPER_BTC_VALUATION_STRATEGY_ID": "btc-accumulator",
        "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS": json.dumps(["venue-a", "venue-b", "venue-c"]),
        "PAPER_BTC_VALUATION_INTERVAL_SECONDS": "300",
        "PAPER_BTC_VALUATION_MAX_QUOTE_AGE_SECONDS": "180",
        "PAPER_BTC_VALUATION_REQUIRED_SOURCES": "3",
        "PAPER_BTC_VALUATION_MAX_DEVIATION_BPS": "45",
    })
    assert settings.enabled is True
    assert settings.approved_source_ids == frozenset({"venue-a", "venue-b", "venue-c"})
    assert settings.required_sources == 3
    assert settings.max_deviation_bps == "45"


@pytest.mark.parametrize("env", [
    {"PAPER_BTC_VALUATION_ENABLED": "yes"},
    {"PAPER_BTC_VALUATION_ENABLED": "true"},
    {"PAPER_BTC_VALUATION_ENABLED": "true", "PAPER_BTC_VALUATION_STRATEGY_ID": "x"},
    {"PAPER_BTC_VALUATION_ENABLED": "true", "PAPER_BTC_VALUATION_STRATEGY_ID": "x", "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS": "{}"},
    {"PAPER_BTC_VALUATION_ENABLED": "true", "PAPER_BTC_VALUATION_STRATEGY_ID": "x", "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS": '["venue-a","venue-a"]'},
    {"PAPER_BTC_VALUATION_ENABLED": "true", "PAPER_BTC_VALUATION_STRATEGY_ID": "x", "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS": '["Bad ID","venue-b"]'},
    {"PAPER_BTC_VALUATION_ENABLED": "true", "PAPER_BTC_VALUATION_STRATEGY_ID": "x", "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS": '["venue-a","venue-b"]', "PAPER_BTC_VALUATION_REQUIRED_SOURCES": "3"},
    {"PAPER_BTC_VALUATION_ENABLED": "true", "PAPER_BTC_VALUATION_STRATEGY_ID": "x", "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS": '["venue-a","venue-b"]', "PAPER_BTC_VALUATION_INTERVAL_SECONDS": "10"},
    {"PAPER_BTC_VALUATION_ENABLED": "true", "PAPER_BTC_VALUATION_STRATEGY_ID": "x", "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS": '["venue-a","venue-b"]', "PAPER_BTC_VALUATION_MAX_QUOTE_AGE_SECONDS": "9999"},
    {"PAPER_BTC_VALUATION_ENABLED": "true", "PAPER_BTC_VALUATION_STRATEGY_ID": "x", "PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS": '["venue-a","venue-b"]', "PAPER_BTC_VALUATION_MAX_DEVIATION_BPS": "NaN"},
])
def test_invalid_enabled_btc_valuation_configuration_fails_closed(env):
    with pytest.raises(ValueError):
        PaperBtcValuationSettings.from_env(env)


def test_btc_valuation_scheduler_runs_one_cycle_then_propagates_cancellation():
    calls = []

    async def collector(**kwargs):
        calls.append(kwargs)
        return {"persisted": True}

    async def stop(_seconds):
        raise asyncio.CancelledError

    settings = PaperBtcValuationSettings(
        enabled=True,
        strategy_id="btc-test",
        approved_source_ids=frozenset({"venue-a", "venue-b", "venue-c"}),
    )
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run_paper_btc_valuation_scheduler(
            store=object(),
            research_store=object(),
            settings=settings,
            collector=collector,
            sleep=stop,
        ))
    assert len(calls) == 1
    assert calls[0]["strategy_id"] == "btc-test"
    assert calls[0]["approved_source_ids"] == {"venue-a", "venue-b", "venue-c"}
    assert calls[0]["required_sources"] == 3

@pytest.mark.parametrize("overrides", [
    {"strategy_id": ""},
    {"approved_source_ids": frozenset()},
    {"approved_source_ids": frozenset({"Venue A", "venue-b"})},
    {"interval_seconds": True},
    {"interval_seconds": 10},
    {"max_quote_age_seconds": 9999},
    {"required_sources": 1},
    {"required_sources": 4},
    {"max_deviation_bps": "NaN"},
    {"max_deviation_bps": "10000.1"},
])
def test_directly_constructed_enabled_settings_fail_closed(overrides):
    values = {
        "enabled": True,
        "strategy_id": "btc-test",
        "approved_source_ids": frozenset({"venue-a", "venue-b", "venue-c"}),
    }
    values.update(overrides)
    with pytest.raises(ValueError):
        PaperBtcValuationSettings(**values)
