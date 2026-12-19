"""Bounded, explicit repair of one locally detected Binance aggregate-trade ID gap."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from bot.trade_flow import normalize_rest_aggregate_trade


class AggregateTradeRecoveryStore(Protocol):
    async def get_aggregate_trade_ids(
        self, symbol: str, *, after_id: int | None = None,
        through_id: int | None = None, limit: int = 5000,
    ) -> list[int]: ...
    async def save_aggregate_trades(self, trades: list[Any]) -> int: ...


class AggregateTradeHistoryClient(Protocol):
    async def get_aggregate_trades(
        self, symbol: str = "BTCUSDT", from_id: int = 0, limit: int = 1000,
    ) -> list[dict[str, Any]]: ...


@dataclass(frozen=True, slots=True)
class AggregateTradeGapRecovery:
    symbol: str
    first_missing_id: int
    last_missing_id: int
    status: str
    fetched_count: int
    inserted_count: int
    applied: bool
    reason: str | None = None

    def to_payload(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "first_missing_id": self.first_missing_id,
            "last_missing_id": self.last_missing_id,
            "status": self.status,
            "fetched_count": self.fetched_count,
            "inserted_count": self.inserted_count,
            "applied": self.applied,
            "reason": self.reason,
            "read_only": not self.applied,
            "execution_authorized": False,
        }


async def recover_aggregate_trade_gap(
    store: AggregateTradeRecoveryStore,
    client: AggregateTradeHistoryClient,
    *,
    symbol: str,
    first_missing_id: int,
    last_missing_id: int,
    apply: bool = False,
    max_trade_ids: int = 20_000,
) -> AggregateTradeGapRecovery:
    """Validate a complete bounded REST range before optionally writing it once.

    No partial page is persisted. Existing rows inside the requested gap cause a
    fail-closed conflict; save_aggregate_trades remains the final idempotency guard.
    """
    market = str(symbol).strip().upper()
    if not market.isalnum() or not 5 <= len(market) <= 20:
        raise ValueError("Invalid normalized market symbol")
    if type(first_missing_id) is not int or first_missing_id < 0:
        raise ValueError("first_missing_id must be a non-negative integer")
    if type(last_missing_id) is not int or last_missing_id < first_missing_id:
        raise ValueError("last_missing_id must be >= first_missing_id")
    if type(apply) is not bool:
        raise ValueError("apply must be a boolean")
    if type(max_trade_ids) is not int or not 1 <= max_trade_ids <= 20_000:
        raise ValueError("max_trade_ids must be between 1 and 20000")

    expected_count = last_missing_id - first_missing_id + 1
    if expected_count > max_trade_ids:
        raise ValueError("requested gap exceeds the bounded recovery limit")

    existing = await store.get_aggregate_trade_ids(
        market,
        after_id=first_missing_id - 1 if first_missing_id > 0 else None,
        through_id=last_missing_id,
        limit=expected_count + 1,
    )
    if existing:
        return AggregateTradeGapRecovery(
            market, first_missing_id, last_missing_id, "conflict",
            0, 0, False, "one or more IDs in the requested gap are already persisted",
        )

    recovered = []
    next_id = first_missing_id
    while next_id <= last_missing_id:
        page_limit = min(1000, last_missing_id - next_id + 1)
        try:
            rows = await client.get_aggregate_trades(
                symbol=market, from_id=next_id, limit=page_limit
            )
        except ValueError as exc:
            return AggregateTradeGapRecovery(
                market, first_missing_id, last_missing_id, "invalid_source",
                len(recovered), 0, False, str(exc),
            )
        if not isinstance(rows, list) or len(rows) != page_limit:
            return AggregateTradeGapRecovery(
                market, first_missing_id, last_missing_id, "incomplete_source",
                len(recovered), 0, False,
                "REST source returned fewer rows than the requested ID range",
            )
        page = []
        for row in rows:
            trade = normalize_rest_aggregate_trade(row, expected_symbol=market)
            if trade.aggregate_trade_id != next_id:
                return AggregateTradeGapRecovery(
                    market, first_missing_id, last_missing_id, "sequence_mismatch",
                    len(recovered), 0, False,
                    f"expected aggregate trade ID {next_id}, received {trade.aggregate_trade_id}",
                )
            page.append(trade)
            next_id += 1
        recovered.extend(page)

    inserted = 0
    if apply:
        inserted = await store.save_aggregate_trades(recovered)
    return AggregateTradeGapRecovery(
        market, first_missing_id, last_missing_id,
        "applied" if apply else "validated_not_applied",
        len(recovered), inserted, apply,
    )
