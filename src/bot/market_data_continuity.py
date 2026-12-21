"""Provider-specific trade identity and continuity tracking.

The tracker does not assume every provider identifier is globally unique or gap-free.
A caller must select the documented identity model for one source.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from bot.market_data_evidence import AggregateTradeObservation

TradeIdentityMode = Literal["single_id", "inclusive_range"]


@dataclass(frozen=True, slots=True)
class TradeContinuityResult:
    """One observation's continuity result; never an execution authorization."""

    outcome: Literal[
        "baseline", "contiguous", "gap", "duplicate", "overlap",
        "out_of_order", "identity_conflict",
    ]
    coverage: Literal["warming_up", "observed_contiguous", "incomplete"]
    expected_start_id: str | None
    observed_start_id: str
    observed_end_id: str

    @property
    def continuity_proven(self) -> bool:
        return self.outcome == "contiguous" and self.coverage == "observed_contiguous"


class ProviderTradeContinuityTracker:
    """Track one source using an explicitly selected provider identity contract.

    single_id is for feeds whose documented IDs advance by one per message.
    inclusive_range is for messages whose ID is the inclusive final underlying
    match ID and whose aggregation count defines the represented inclusive range.

    A tracker is scoped to one source and instrument. Do not share it across
    providers, instruments, or reconnect epochs. Reset after a discontinuity.
    """

    def __init__(
        self, *, source_id: str, instrument: str, identity_mode: TradeIdentityMode
    ) -> None:
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source_id must be non-empty")
        if not isinstance(instrument, str) or not instrument.strip():
            raise ValueError("instrument must be non-empty")
        if identity_mode not in {"single_id", "inclusive_range"}:
            raise ValueError("unsupported provider trade identity mode")
        self.source_id = source_id
        self.instrument = instrument
        self.identity_mode = identity_mode
        self.reset()

    def reset(self) -> None:
        """Forget the current continuity epoch; next event is only a baseline."""
        self._last_start: int | None = None
        self._last_end: int | None = None
        self._last_payload_hash: str | None = None
        self._last_event_time: datetime | None = None
        self._has_gap = False
        self._has_ordering_anomaly = False
        self._accepted_count = 0

    @property
    def coverage(self) -> str:
        if self._has_gap or self._has_ordering_anomaly:
            return "incomplete"
        if self._accepted_count < 2:
            return "warming_up"
        return "observed_contiguous"

    @staticmethod
    def _decimal_id(value: str) -> int:
        if (
            not isinstance(value, str) or not value or len(value) > 40
            or not value.isascii() or not value.isdigit()
        ):
            raise ValueError("trade_id must be a non-negative ASCII decimal string of at most 40 digits")
        return int(value)

    def observe(self, observation: AggregateTradeObservation) -> TradeContinuityResult:
        """Classify a normalized provider message without fabricating missing fills."""
        if not isinstance(observation, AggregateTradeObservation):
            raise ValueError("observation must be AggregateTradeObservation")
        if observation.source_id != self.source_id:
            raise ValueError("observation source_id does not match tracker")
        if observation.instrument != self.instrument:
            raise ValueError("observation instrument does not match tracker")

        end_id = self._decimal_id(observation.trade_id)
        if self.identity_mode == "single_id":
            if observation.aggregation_count != 1:
                raise ValueError("single_id mode requires aggregation_count=1")
            start_id = end_id
        else:
            start_id = end_id - observation.aggregation_count + 1
            if start_id < 0:
                raise ValueError("inclusive trade range cannot start below zero")

        if self._last_end is None:
            self._accept(start_id, end_id, observation)
            return self._result("baseline", None, start_id, end_id)

        assert self._last_start is not None
        assert self._last_payload_hash is not None
        expected = self._last_end + 1

        if start_id == self._last_start and end_id == self._last_end:
            if observation.raw_payload_sha256 == self._last_payload_hash:
                return self._result("duplicate", str(expected), start_id, end_id)
            self._has_ordering_anomaly = True
            return self._result("identity_conflict", str(expected), start_id, end_id)

        if observation.event_time < self._last_event_time:
            self._has_ordering_anomaly = True
            return self._result("out_of_order", str(expected), start_id, end_id)

        if start_id < expected:
            self._has_ordering_anomaly = True
            return self._result("overlap", str(expected), start_id, end_id)

        if start_id > expected:
            self._has_gap = True
            self._accept(start_id, end_id, observation)
            return self._result("gap", str(expected), start_id, end_id)

        self._accept(start_id, end_id, observation)
        return self._result("contiguous", str(expected), start_id, end_id)

    def _accept(
        self, start_id: int, end_id: int, observation: AggregateTradeObservation
    ) -> None:
        self._last_start = start_id
        self._last_end = end_id
        self._last_payload_hash = observation.raw_payload_sha256
        self._last_event_time = observation.event_time
        self._accepted_count += 1

    def _result(
        self, outcome: str, expected: str | None, start_id: int, end_id: int
    ) -> TradeContinuityResult:
        return TradeContinuityResult(
            outcome=outcome,
            coverage=self.coverage,
            expected_start_id=expected,
            observed_start_id=str(start_id),
            observed_end_id=str(end_id),
        )
