from datetime import UTC, datetime, timedelta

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
