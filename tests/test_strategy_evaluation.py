import pytest

from bot.strategy_evaluation import (
    SCORE_MODEL_VERSION,
    evaluate_strategy,
    rank_eligible_strategies,
)

GATES = {
    "simulation_only": True,
    "data_quality": True,
    "cost_model": True,
    "risk_limits": True,
    "accounting": True,
    "research_integrity": True,
}
SCORES = {
    "risk": 80,
    "robustness": 70,
    "net_performance": 60,
    "liquidity": 90,
    "operations": 100,
}


def test_eligible_strategy_gets_weighted_capital_first_score():
    result = evaluate_strategy(
        strategy_id="low-volatility-btc",
        cohort_key="spot-btc-1d-v1",
        hard_gates=GATES,
        component_scores=SCORES,
    )
    assert result.eligible is True
    assert result.blocked_reasons == ()
    assert result.capital_first_score == pytest.approx(76.5)
    assert result.score_model_version == SCORE_MODEL_VERSION


def test_failed_hard_gate_blocks_score_even_with_high_returns():
    gates = {**GATES, "risk_limits": False}
    result = evaluate_strategy(
        strategy_id="aggressive-bot",
        cohort_key="spot-btc-1d-v1",
        hard_gates=gates,
        component_scores={**SCORES, "net_performance": 100},
    )
    assert result.eligible is False
    assert result.capital_first_score is None
    assert "gate_failed:risk_limits" in result.blocked_reasons


def test_missing_gate_fails_closed():
    gates = dict(GATES)
    del gates["simulation_only"]
    result = evaluate_strategy(
        strategy_id="candidate",
        cohort_key="spot-btc-1d-v1",
        hard_gates=gates,
        component_scores=SCORES,
    )
    assert result.eligible is False
    assert "gate_missing:simulation_only" in result.blocked_reasons


@pytest.mark.parametrize("value", [True, None, float("nan"), float("inf"), -1, 101, "80"])
def test_invalid_component_score_blocks_eligibility(value):
    scores = {**SCORES, "risk": value}
    result = evaluate_strategy(
        strategy_id="candidate",
        cohort_key="spot-btc-1d-v1",
        hard_gates=GATES,
        component_scores=scores,
    )
    assert result.eligible is False
    assert result.capital_first_score is None


def test_missing_component_score_blocks_eligibility():
    scores = dict(SCORES)
    del scores["robustness"]
    result = evaluate_strategy(
        strategy_id="candidate",
        cohort_key="spot-btc-1d-v1",
        hard_gates=GATES,
        component_scores=scores,
    )
    assert "score_missing:robustness" in result.blocked_reasons


def test_leaderboard_sorts_only_eligible_strategies_in_same_cohort():
    first = evaluate_strategy(
        strategy_id="a",
        cohort_key="spot-btc-1d-v1",
        hard_gates=GATES,
        component_scores=SCORES,
    )
    second = evaluate_strategy(
        strategy_id="b",
        cohort_key="spot-btc-1d-v1",
        hard_gates=GATES,
        component_scores={**SCORES, "risk": 95},
    )
    assert [row.strategy_id for row in rank_eligible_strategies([first, second])] == [
        "b", "a"
    ]


def test_leaderboard_rejects_mixed_strategy_cohorts():
    first = evaluate_strategy(
        strategy_id="a",
        cohort_key="spot-btc-1d-v1",
        hard_gates=GATES,
        component_scores=SCORES,
    )
    second = evaluate_strategy(
        strategy_id="b",
        cohort_key="dex-arbitrage-v1",
        hard_gates=GATES,
        component_scores=SCORES,
    )
    with pytest.raises(ValueError, match="different cohorts"):
        rank_eligible_strategies([first, second])


def test_leaderboard_rejects_ineligible_candidates():
    blocked = evaluate_strategy(
        strategy_id="blocked",
        cohort_key="spot-btc-1d-v1",
        hard_gates={**GATES, "accounting": False},
        component_scores=SCORES,
    )
    with pytest.raises(ValueError, match="ineligible"):
        rank_eligible_strategies([blocked])


def test_evaluator_rejects_non_boolean_gate_values():
    with pytest.raises(ValueError, match="boolean"):
        evaluate_strategy(
            strategy_id="candidate",
            cohort_key="spot-btc-1d-v1",
            hard_gates={**GATES, "simulation_only": 1},
            component_scores=SCORES,
        )
