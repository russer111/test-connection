"""Read-only, two-quote THORChain round-trip economics.

Both legs must be freshly quoted for the exact sequential amounts. This is an
indicative quote-based estimate, not an execution guarantee or a live order path.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from typing import Iterable

from bot.thorchain_costs import (
    Asset, FeeAmount, FxRate, ThorchainCostValuation,
    value_thorchain_quote_costs,
)
from bot.thorchain_quote import ThorchainSwapQuote


@dataclass(frozen=True, slots=True)
class ThorchainRoundTripValuation:
    status: str
    initial_asset_id: str
    intermediate_asset_id: str
    initial_amount_base_units: int
    intermediate_amount_base_units: int | None
    returned_amount_base_units: int | None
    net_profit_base_units: int | None
    net_return_bps: Decimal | None
    forward_costs: ThorchainCostValuation
    reverse_costs: ThorchainCostValuation | None
    unknown_reasons: tuple[str, ...]
    forward_quote_sha256: str
    reverse_quote_sha256: str
    forward_source_id: str
    reverse_source_id: str


def _utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _validate_quote_evidence(
    quote: ThorchainSwapQuote,
    observed_at: datetime,
    source_id: str,
    *,
    now: datetime,
    max_quote_age_seconds: int,
) -> datetime:
    if not isinstance(quote, ThorchainSwapQuote):
        raise ValueError("both legs must be normalized THORChain quotes")
    observed = _utc(observed_at, "quote observed_at")
    source = str(source_id or "").strip()
    if not source:
        raise ValueError("quote source_id is required")
    age = (now - observed).total_seconds()
    if age < -2 or age > max_quote_age_seconds:
        raise ValueError("quote observation is stale or future-dated")
    if not quote.is_valid_at(now):
        raise ValueError("THORChain quote is expired")
    if not quote.raw_response_sha256:
        raise ValueError("quote evidence hash is required")
    return observed


def value_thorchain_round_trip(
    forward_quote: ThorchainSwapQuote,
    reverse_quote: ThorchainSwapQuote,
    *,
    initial_asset: Asset,
    intermediate_asset: Asset,
    initial_asset_metadata: Iterable[Asset],
    intermediate_asset_metadata: Iterable[Asset],
    forward_additional_fees: Iterable[FeeAmount],
    reverse_additional_fees: Iterable[FeeAmount],
    forward_fx_rates: Iterable[FxRate],
    reverse_fx_rates: Iterable[FxRate],
    forward_observed_at: datetime,
    reverse_observed_at: datetime,
    forward_source_id: str,
    reverse_source_id: str,
    now: datetime,
    max_quote_age_seconds: int = 20,
    max_quote_gap_seconds: int = 10,
    forward_refund_fee: FeeAmount | None = None,
    forward_refund_probability: Decimal | None = None,
    reverse_refund_fee: FeeAmount | None = None,
    reverse_refund_probability: Decimal | None = None,
) -> ThorchainRoundTripValuation:
    """Calculate round-trip P&L in the original input asset, never a forced BTC unit.

    The reverse quote must be requested for the exact expected net intermediate
    amount from the forward leg. Unknown fees or stale evidence fail closed.
    """
    current = _utc(now, "now")
    if type(max_quote_age_seconds) is not int or max_quote_age_seconds < 0:
        raise ValueError("max_quote_age_seconds must be a non-negative integer")
    if type(max_quote_gap_seconds) is not int or max_quote_gap_seconds < 0:
        raise ValueError("max_quote_gap_seconds must be a non-negative integer")
    if not isinstance(initial_asset, Asset) or not isinstance(intermediate_asset, Asset):
        raise ValueError("initial_asset and intermediate_asset must be Asset instances")
    if initial_asset.asset_id == intermediate_asset.asset_id:
        raise ValueError("round-trip assets must be different")
    if (
        forward_quote.from_asset != initial_asset.asset_id
        or forward_quote.to_asset != intermediate_asset.asset_id
        or reverse_quote.from_asset != intermediate_asset.asset_id
        or reverse_quote.to_asset != initial_asset.asset_id
    ):
        raise ValueError("quote asset directions do not form the requested round trip")

    forward_time = _validate_quote_evidence(
        forward_quote, forward_observed_at, forward_source_id,
        now=current, max_quote_age_seconds=max_quote_age_seconds,
    )
    reverse_time = _validate_quote_evidence(
        reverse_quote, reverse_observed_at, reverse_source_id,
        now=current, max_quote_age_seconds=max_quote_age_seconds,
    )
    quote_gap = (reverse_time - forward_time).total_seconds()
    if quote_gap < 0:
        raise ValueError("reverse quote must be observed after the forward quote")
    if quote_gap > max_quote_gap_seconds:
        raise ValueError("forward and reverse quote observations are too far apart")

    forward_costs = value_thorchain_quote_costs(
        forward_quote,
        input_asset=initial_asset,
        output_asset=intermediate_asset,
        additional_fees=forward_additional_fees,
        asset_metadata=initial_asset_metadata,
        fx_rates=forward_fx_rates,
        now=current,
        conditional_refund_fee=forward_refund_fee,
        refund_probability=forward_refund_probability,
    )
    reasons = list(forward_costs.unknown_reasons)
    if not forward_costs.eligible_for_signal:
        return ThorchainRoundTripValuation(
            status="unknown",
            initial_asset_id=initial_asset.asset_id,
            intermediate_asset_id=intermediate_asset.asset_id,
            initial_amount_base_units=forward_quote.amount_in_base_units,
            intermediate_amount_base_units=None,
            returned_amount_base_units=None,
            net_profit_base_units=None,
            net_return_bps=None,
            forward_costs=forward_costs,
            reverse_costs=None,
            unknown_reasons=tuple(reasons or ["forward_leg_costs_unknown"]),
            forward_quote_sha256=forward_quote.raw_response_sha256,
            reverse_quote_sha256=reverse_quote.raw_response_sha256,
            forward_source_id=forward_source_id,
            reverse_source_id=reverse_source_id,
        )

    intermediate_amount = forward_costs.net_output_base_units
    assert intermediate_amount is not None
    if reverse_quote.amount_in_base_units != intermediate_amount:
        raise ValueError(
            "reverse quote must be freshly requested for the exact forward net output amount"
        )

    reverse_costs = value_thorchain_quote_costs(
        reverse_quote,
        input_asset=intermediate_asset,
        output_asset=initial_asset,
        additional_fees=reverse_additional_fees,
        asset_metadata=intermediate_asset_metadata,
        fx_rates=reverse_fx_rates,
        now=current,
        conditional_refund_fee=reverse_refund_fee,
        refund_probability=reverse_refund_probability,
    )
    reasons.extend(reverse_costs.unknown_reasons)
    if not reverse_costs.eligible_for_signal:
        return ThorchainRoundTripValuation(
            status="unknown",
            initial_asset_id=initial_asset.asset_id,
            intermediate_asset_id=intermediate_asset.asset_id,
            initial_amount_base_units=forward_quote.amount_in_base_units,
            intermediate_amount_base_units=intermediate_amount,
            returned_amount_base_units=None,
            net_profit_base_units=None,
            net_return_bps=None,
            forward_costs=forward_costs,
            reverse_costs=reverse_costs,
            unknown_reasons=tuple(reasons or ["reverse_leg_costs_unknown"]),
            forward_quote_sha256=forward_quote.raw_response_sha256,
            reverse_quote_sha256=reverse_quote.raw_response_sha256,
            forward_source_id=forward_source_id,
            reverse_source_id=reverse_source_id,
        )

    returned = reverse_costs.net_output_base_units
    assert returned is not None
    profit = returned - forward_quote.amount_in_base_units
    with localcontext() as context:
        context.prec = 90
        return_bps = Decimal(profit) * Decimal(10_000) / Decimal(forward_quote.amount_in_base_units)

    return ThorchainRoundTripValuation(
        status="complete",
        initial_asset_id=initial_asset.asset_id,
        intermediate_asset_id=intermediate_asset.asset_id,
        initial_amount_base_units=forward_quote.amount_in_base_units,
        intermediate_amount_base_units=intermediate_amount,
        returned_amount_base_units=returned,
        net_profit_base_units=profit,
        net_return_bps=return_bps,
        forward_costs=forward_costs,
        reverse_costs=reverse_costs,
        unknown_reasons=(),
        forward_quote_sha256=forward_quote.raw_response_sha256,
        reverse_quote_sha256=reverse_quote.raw_response_sha256,
        forward_source_id=forward_source_id,
        reverse_source_id=reverse_source_id,
    )
