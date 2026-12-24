"""Fail-closed policy wrapper for independent market-data quorum results.

Research-only. This consumes the existing canonical QuorumAssessment shape;
it does not fetch providers or claim independent lineage is cryptographic proof.
"""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class QuorumGateResult:
    allowed: bool
    reasons: tuple[str, ...]
    selected_source_ids: tuple[str, ...]
    independent_source_count: int
    median_price: Decimal | None
    max_deviation_bps: Decimal | None


def evaluate_quorum_gate(
    assessment,
    *,
    required_sources: int = 3,
    max_deviation_bps: Decimal = Decimal("25"),
) -> QuorumGateResult:
    if type(required_sources) is not int or required_sources < 1:
        raise ValueError("required_sources must be a positive integer")
    if isinstance(max_deviation_bps, (bool, float)):
        raise ValueError("max_deviation_bps must be Decimal-compatible, not float/bool")
    threshold = max_deviation_bps if isinstance(max_deviation_bps, Decimal) else Decimal(str(max_deviation_bps))
    if not threshold.is_finite() or threshold < 0:
        raise ValueError("max_deviation_bps must be finite and non-negative")
    count = getattr(assessment, "independent_source_count", None)
    selected = getattr(assessment, "selected_source_ids", ())
    median = getattr(assessment, "median_price", None)
    deviation = getattr(assessment, "max_deviation_bps", None)
    reasons = []
    if getattr(assessment, "status", None) != "eligible" or type(count) is not int or count < required_sources:
        reasons.append("independent_source_quorum_insufficient")
    if not isinstance(median, Decimal) or not median.is_finite() or median <= 0:
        reasons.append("quorum_median_price_missing_or_invalid")
    if not isinstance(deviation, Decimal) or not deviation.is_finite() or deviation < 0:
        reasons.append("quorum_dispersion_missing_or_invalid")
    elif deviation > threshold:
        reasons.append("independent_source_price_dispersion_exceeded")
    return QuorumGateResult(
        allowed=not reasons,
        reasons=tuple(reasons),
        selected_source_ids=tuple(selected) if isinstance(selected, (tuple, list)) else (),
        independent_source_count=count if type(count) is int else 0,
        median_price=median if isinstance(median, Decimal) else None,
        max_deviation_bps=deviation if isinstance(deviation, Decimal) else None,
    )
