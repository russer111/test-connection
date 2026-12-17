from datetime import UTC, datetime, timedelta, timezone

import pytest

from bot.copy_trader_metrics import EquityObservation, calculate_trader_metrics


def curve(days=181):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        EquityObservation(start + timedelta(days=index), 1000 + index * 2)
        for index in range(days)
    ]


def test_metrics_calculate_drawdown_and_returns_without_claiming_unreconciled_data():
    rows = [
        EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 100),
        EquityObservation(datetime(2026, 1, 2, tzinfo=UTC), 120),
        EquityObservation(datetime(2026, 1, 3, tzinfo=UTC), 90),
        EquityObservation(datetime(2026, 1, 4, tzinfo=UTC), 110),
    ]
    result = calculate_trader_metrics(
        rows,
        source_tier="B",
        transfers_reconciled=False,
        fees_and_funding_reconciled=False,
        minimum_history_days=2,
        minimum_returns=2,
    )
    assert result.cumulative_return == pytest.approx(0.1)
    assert result.max_drawdown == pytest.approx(0.25)
    assert result.ranking_eligible is False
    assert result.data_quality == "incomplete_reconciliation_or_gaps_or_sampling"


def test_only_complete_tier_a_long_history_can_become_ranking_candidate():
    result = calculate_trader_metrics(
        curve(),
        source_tier="A",
        transfers_reconciled=True,
        fees_and_funding_reconciled=True,
    )
    assert result.history_days == 180
    assert result.return_observation_count == 180
    assert result.ranking_eligible is True
    assert result.data_quality == "ranking_candidate"


def test_missing_reconciliation_blocks_ranking():
    result = calculate_trader_metrics(
        curve(),
        source_tier="A",
        transfers_reconciled=False,
        fees_and_funding_reconciled=True,
    )
    assert result.ranking_eligible is False
    assert result.data_quality == "incomplete_reconciliation_or_gaps_or_sampling"


def test_long_data_gap_blocks_ranking():
    rows = curve()
    rows.pop(90)
    result = calculate_trader_metrics(
        rows,
        source_tier="A",
        transfers_reconciled=True,
        fees_and_funding_reconciled=True,
    )
    assert result.max_gap_hours > 36
    assert result.ranking_eligible is False


def test_single_valid_observation_is_insufficient_for_ranking():
    result = calculate_trader_metrics(
        [EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 100)],
        source_tier="A",
        transfers_reconciled=True,
        fees_and_funding_reconciled=True,
    )
    assert result.ranking_eligible is False
    assert result.data_quality == "insufficient_history"


@pytest.mark.parametrize(
    "rows",
    [
        [EquityObservation(datetime(2026, 1, 1), 100)],
        [
            EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 100),
            EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 101),
        ],
        [
            EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 100),
            EquityObservation(datetime(2026, 1, 2, tzinfo=UTC), 0),
        ],
    ],
)
def test_malformed_equity_data_is_rejected(rows):
    with pytest.raises(ValueError):
        calculate_trader_metrics(
            rows,
            source_tier="A",
            transfers_reconciled=True,
            fees_and_funding_reconciled=True,
        )

def test_irregular_sampling_does_not_publish_daily_annualized_metrics():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        EquityObservation(start, 100),
        EquityObservation(start + timedelta(hours=12), 101),
        EquityObservation(start + timedelta(days=1), 102),
        EquityObservation(start + timedelta(days=2), 103),
    ]
    result = calculate_trader_metrics(
        rows,
        source_tier="A",
        transfers_reconciled=True,
        fees_and_funding_reconciled=True,
        minimum_history_days=1,
        minimum_returns=2,
    )
    assert result.annualized_volatility is None
    assert result.sharpe_ratio is None
    assert result.ranking_eligible is False
    assert result.data_quality == "incomplete_reconciliation_or_gaps_or_sampling"

def test_mixed_naive_and_aware_timestamps_fail_with_validation_error():
    rows = [
        EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 100),
        EquityObservation(datetime(2026, 1, 2), 101),
    ]
    with pytest.raises(ValueError, match="timezone-aware"):
        calculate_trader_metrics(
            rows,
            source_tier="A",
            transfers_reconciled=True,
            fees_and_funding_reconciled=True,
        )


def test_finite_equity_values_that_overflow_return_are_rejected():
    rows = [
        EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 1e-308),
        EquityObservation(datetime(2026, 1, 2, tzinfo=UTC), 1e308),
    ]
    with pytest.raises(ValueError, match="non-finite return"):
        calculate_trader_metrics(
            rows,
            source_tier="A",
            transfers_reconciled=True,
            fees_and_funding_reconciled=True,
        )


def test_annualization_uses_actual_regular_observation_frequency():
    from statistics import stdev

    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        EquityObservation(start + timedelta(hours=28 * index), 1000 + index * 10 + (index % 2))
        for index in range(5)
    ]
    result = calculate_trader_metrics(
        rows,
        source_tier="B",
        transfers_reconciled=True,
        fees_and_funding_reconciled=True,
        minimum_history_days=1,
        minimum_returns=2,
    )
    returns = [
        rows[index + 1].equity / rows[index].equity - 1
        for index in range(len(rows) - 1)
    ]
    expected = stdev(returns) * (365 * 24 / 28) ** 0.5
    assert result.annualized_volatility == pytest.approx(expected)


def test_constant_returns_have_defined_volatility_and_no_infinite_sharpe():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        EquityObservation(start + timedelta(days=index), 100 * (1.01 ** index))
        for index in range(5)
    ]
    result = calculate_trader_metrics(
        rows,
        source_tier="B",
        transfers_reconciled=True,
        fees_and_funding_reconciled=True,
        minimum_history_days=1,
        minimum_returns=2,
    )
    assert result.annualized_volatility == pytest.approx(0, abs=1e-12)
    assert result.sharpe_ratio is None


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"transfers_reconciled": 1}, "boolean"),
        ({"fees_and_funding_reconciled": None}, "boolean"),
        ({"minimum_history_days": True}, "thresholds"),
        ({"minimum_returns": 2.0}, "thresholds"),
    ],
)
def test_metrics_rejects_invalid_configuration_types(kwargs, match):
    config = {
        "source_tier": "A",
        "transfers_reconciled": True,
        "fees_and_funding_reconciled": True,
        "minimum_history_days": 180,
        "minimum_returns": 120,
    }
    config.update(kwargs)
    with pytest.raises(ValueError, match=match):
        calculate_trader_metrics(curve(), **config)


@pytest.mark.parametrize("equity", [True, False, "100", None, float("inf"), float("nan")])
def test_metrics_rejects_non_numeric_boolean_or_non_finite_equity(equity):
    rows = [
        EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 100),
        EquityObservation(datetime(2026, 1, 2, tzinfo=UTC), equity),
    ]
    with pytest.raises(ValueError, match="equity"):
        calculate_trader_metrics(
            rows,
            source_tier="A",
            transfers_reconciled=True,
            fees_and_funding_reconciled=True,
        )


def test_equivalent_instants_with_different_timezones_are_duplicate_observations():
    rows = [
        EquityObservation(datetime(2026, 1, 1, tzinfo=UTC), 100),
        EquityObservation(
            datetime(2026, 1, 1, 2, tzinfo=timezone(timedelta(hours=2))),
            101,
        ),
    ]
    with pytest.raises(ValueError, match="duplicate"):
        calculate_trader_metrics(
            rows,
            source_tier="A",
            transfers_reconciled=True,
            fees_and_funding_reconciled=True,
        )


def test_constant_but_irregular_sampling_does_not_publish_annualized_metrics():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        EquityObservation(start, 100),
        EquityObservation(start + timedelta(hours=12), 101),
        EquityObservation(start + timedelta(hours=36), 102),
        EquityObservation(start + timedelta(hours=48), 103),
    ]
    result = calculate_trader_metrics(
        rows,
        source_tier="B",
        transfers_reconciled=True,
        fees_and_funding_reconciled=True,
        minimum_history_days=1,
        minimum_returns=2,
    )
    assert result.annualized_volatility is None
    assert result.sharpe_ratio is None
