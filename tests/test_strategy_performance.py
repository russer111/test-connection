from datetime import UTC, datetime, timedelta

import pytest

from bot.strategy_performance import EquityPoint, calculate_equity_risk_report


def curve(values):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        EquityPoint(start + timedelta(hours=index * 24), value)
        for index, value in enumerate(values)
    ]


def test_reports_recovered_drawdown_depth_duration_and_recovery_time():
    result = calculate_equity_risk_report(curve([100, 120, 90, 110, 120, 126]))
    assert result.cumulative_return_pct == pytest.approx(26.0)
    assert result.current_drawdown_pct == pytest.approx(0.0)
    assert result.max_drawdown_pct == pytest.approx(25.0)
    assert result.max_drawdown_duration_hours == pytest.approx(72.0)
    assert result.longest_recovery_hours == pytest.approx(48.0)
    assert len(result.drawdown_episodes) == 1
    episode = result.drawdown_episodes[0]
    assert episode.trough_at == datetime(2026, 1, 3, tzinfo=UTC)
    assert episode.recovered_at == datetime(2026, 1, 5, tzinfo=UTC)


def test_unrecovered_drawdown_is_explicit_and_runs_to_last_observation():
    result = calculate_equity_risk_report(curve([100, 95, 80, 85]))
    episode = result.drawdown_episodes[0]
    assert episode.recovered_at is None
    assert episode.recovery_hours is None
    assert episode.depth_pct == pytest.approx(20.0)
    assert result.current_drawdown_pct == pytest.approx(15.0)
    assert episode.duration_hours == pytest.approx(72.0)
    assert result.longest_recovery_hours is None


def test_new_peak_closes_episode_and_later_drawdown_is_separate():
    result = calculate_equity_risk_report(curve([100, 90, 100, 95, 100]))
    assert len(result.drawdown_episodes) == 2
    assert [item.depth_pct for item in result.drawdown_episodes] == pytest.approx(
        [10.0, 5.0]
    )


def test_small_drawdown_and_worst_return_are_reported():
    result = calculate_equity_risk_report(curve([100, 101, 103, 102, 105]))
    assert result.max_drawdown_pct == pytest.approx((1 - 102 / 103) * 100)
    assert result.max_drawdown_duration_hours == 48
    assert result.worst_observation_return_pct == pytest.approx((102 / 103 - 1) * 100)


@pytest.mark.parametrize(
    "rows",
    [
        [EquityPoint(datetime(2026, 1, 1, tzinfo=UTC), 100)],
        [
            EquityPoint(datetime(2026, 1, 1, tzinfo=UTC), 100),
            EquityPoint(datetime(2026, 1, 1), 101),
        ],
        [
            EquityPoint(datetime(2026, 1, 2, tzinfo=UTC), 100),
            EquityPoint(datetime(2026, 1, 1, tzinfo=UTC), 101),
        ],
        [
            EquityPoint(datetime(2026, 1, 1, tzinfo=UTC), 100),
            EquityPoint(datetime(2026, 1, 2, tzinfo=UTC), float("nan")),
        ],
        [
            EquityPoint(datetime(2026, 1, 1, tzinfo=UTC), 100),
            EquityPoint(datetime(2026, 1, 2, tzinfo=UTC), True),
        ],
    ],
)
def test_invalid_or_insufficient_equity_curve_is_rejected(rows):
    with pytest.raises(ValueError):
        calculate_equity_risk_report(rows)


def test_non_finite_return_from_finite_equity_values_is_rejected():
    rows = [
        EquityPoint(datetime(2026, 1, 1, tzinfo=UTC), 1e-308),
        EquityPoint(datetime(2026, 1, 2, tzinfo=UTC), 1e308),
    ]
    with pytest.raises(ValueError, match="non-finite"):
        calculate_equity_risk_report(rows)


def test_non_finite_cumulative_return_is_rejected_even_when_period_returns_are_finite():
    rows = [
        EquityPoint(datetime(2026, 1, 1, tzinfo=UTC), 1e-200),
        EquityPoint(datetime(2026, 1, 2, tzinfo=UTC), 1.0),
        EquityPoint(datetime(2026, 1, 3, tzinfo=UTC), 1e200),
    ]
    with pytest.raises(ValueError, match="cumulative return"):
        calculate_equity_risk_report(rows)


def test_equity_integer_that_cannot_be_converted_to_float_is_rejected():
    rows = [
        EquityPoint(datetime(2026, 1, 1, tzinfo=UTC), 100),
        EquityPoint(datetime(2026, 1, 2, tzinfo=UTC), 10**1000),
    ]
    with pytest.raises(ValueError, match="finite"):
        calculate_equity_risk_report(rows)
