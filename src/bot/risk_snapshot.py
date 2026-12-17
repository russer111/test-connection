"""Versioned, fail-closed snapshot of capital-protection input coverage."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def build_risk_snapshot(
    *,
    inputs: dict[str, dict[str, Any]],
    missing_inputs: list[str],
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Build a transparent snapshot; incomplete inputs can never green-light risk."""
    timestamp = generated_at or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    unhealthy = sorted(
        name for name, value in inputs.items() if value.get("status") != "healthy"
    )
    missing = sorted(set(missing_inputs))
    if unhealthy:
        state = "blocked_unhealthy_inputs"
    elif missing:
        state = "blocked_incomplete_inputs"
    else:
        state = "ready_for_manual_review"
    return {
        "schema_version": "1.0",
        "generated_at": timestamp.isoformat(),
        "state": state,
        "inputs": inputs,
        "unhealthy_inputs": unhealthy,
        "missing_inputs": missing,
        "coverage_complete": not missing and not unhealthy,
        "new_risk_allowed": False,
        "execution_authorized": False,
        "note": (
            "Observability snapshot only; not a trading signal or proof of capital safety. "
            "Risk remains blocked until all required inputs are integrated and reviewed."
        ),
    }
