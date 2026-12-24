"""Adapter-neutral order-book sequence/freshness guard.

This is an original reference prototype. Venue adapters must normalize their
native sequence semantics before calling it. It does not connect to a venue.
"""
from dataclasses import dataclass
from enum import Enum


class Decision(str, Enum):
    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    RESYNC_REQUIRED = "resync_required"


@dataclass(frozen=True)
class BookState:
    last_update_id: int | None = None
    last_event_monotonic_ms: int | None = None
    healthy: bool = False


@dataclass(frozen=True)
class GuardResult:
    decision: Decision
    state: BookState
    reason: str


def _validate_clock(received_ms: int, now_ms: int, max_age_ms: int) -> None:
    for name, value in (("received_ms", received_ms), ("now_ms", now_ms), ("max_age_ms", max_age_ms)):
        if not isinstance(value, int) or isinstance(value, bool):
            raise TypeError(f"{name} must be int monotonic milliseconds")
    if received_ms < 0 or now_ms < 0 or max_age_ms <= 0:
        raise ValueError("clock values must be non-negative and max_age_ms > 0")
    if received_ms > now_ms:
        raise ValueError("received timestamp cannot be in the future")
    if now_ms - received_ms > max_age_ms:
        raise ValueError("market-data event is stale")


def accept_snapshot(update_id: int, received_ms: int, now_ms: int, max_age_ms: int) -> BookState:
    if not isinstance(update_id, int) or isinstance(update_id, bool) or update_id < 0:
        raise ValueError("snapshot update_id must be a non-negative integer")
    _validate_clock(received_ms, now_ms, max_age_ms)
    return BookState(update_id, received_ms, True)


def apply_diff(
    state: BookState,
    first_update_id: int,
    final_update_id: int,
    received_ms: int,
    now_ms: int,
    max_age_ms: int,
) -> GuardResult:
    if not state.healthy or state.last_update_id is None:
        return GuardResult(Decision.RESYNC_REQUIRED, BookState(), "no healthy snapshot")
    if (
        not isinstance(first_update_id, int)
        or isinstance(first_update_id, bool)
        or not isinstance(final_update_id, int)
        or isinstance(final_update_id, bool)
        or first_update_id < 0
        or final_update_id < first_update_id
    ):
        return GuardResult(Decision.RESYNC_REQUIRED, BookState(), "invalid sequence range")
    try:
        _validate_clock(received_ms, now_ms, max_age_ms)
    except (TypeError, ValueError) as exc:
        return GuardResult(Decision.RESYNC_REQUIRED, BookState(), str(exc))

    expected = state.last_update_id + 1
    if final_update_id < expected:
        return GuardResult(Decision.DUPLICATE, state, "already applied")
    if first_update_id > expected:
        return GuardResult(Decision.RESYNC_REQUIRED, BookState(), "sequence gap")
    return GuardResult(
        Decision.ACCEPTED,
        BookState(final_update_id, received_ms, True),
        "sequence continuous",
    )


def signal_eligible(state: BookState, now_ms: int, max_age_ms: int) -> bool:
    if not state.healthy or state.last_event_monotonic_ms is None:
        return False
    try:
        _validate_clock(state.last_event_monotonic_ms, now_ms, max_age_ms)
    except (TypeError, ValueError):
        return False
    return True
