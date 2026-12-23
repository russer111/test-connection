"""Conservative, read-only THORChain quote cost valuation.

All amounts are integer asset base units. FX rates are human quote-asset units per
human base-asset unit and must be fresh, timestamped and sourced. The THORChain
expected output is already net of its quoted output-side fees; those fees are
retained as evidence and are never deducted again here.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, ROUND_CEILING, localcontext
from typing import Iterable


@dataclass(frozen=True, slots=True)
class Asset:
    asset_id: str
    decimals: int

    def __post_init__(self) -> None:
        if not isinstance(self.asset_id, str) or not self.asset_id.strip():
            raise ValueError("asset_id is required")
        if type(self.decimals) is not int or not 0 <= self.decimals <= 30:
            raise ValueError("decimals must be an integer from 0 to 30")


@dataclass(frozen=True, slots=True)
class FeeAmount:
    asset_id: str
    amount_base_units: int
    label: str

    def __post_init__(self) -> None:
        if (not isinstance(self.asset_id, str) or not self.asset_id.strip()
                or not isinstance(self.label, str) or not self.label.strip()):
            raise ValueError("fee asset and label are required")
        if type(self.amount_base_units) is not int or self.amount_base_units < 0:
            raise ValueError("fee amount must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class FxRate:
    """quote_per_base is quote human units for one base human unit."""

    base_asset_id: str
    quote_asset_id: str
    quote_per_base: Decimal
    observed_at: datetime
    source_id: str

    def __post_init__(self) -> None:
        rate = Decimal(str(self.quote_per_base))
        object.__setattr__(self, "quote_per_base", rate)
        if (not isinstance(self.base_asset_id, str) or not self.base_asset_id.strip()
                or not isinstance(self.quote_asset_id, str) or not self.quote_asset_id.strip()
                or self.base_asset_id == self.quote_asset_id):
            raise ValueError("FX rate must identify two different assets")
        if not rate.is_finite() or rate <= 0:
            raise ValueError("FX rate must be a positive finite Decimal")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("FX observed_at must be timezone-aware")
        if not self.source_id.strip():
            raise ValueError("FX source_id is required")


@dataclass(frozen=True, slots=True)
class ThorchainCostValuation:
    status: str
    input_asset_id: str
    output_asset_id: str
    expected_output_base_units: int
    mandatory_costs_output_base_units: int | None
    net_output_base_units: int | None
    worst_case_net_output_base_units: int | None
    unknown_reasons: tuple[str, ...]
    conversions_used: tuple[str, ...]
    protocol_output_fees_retained_base_units: int

    @property
    def eligible_for_signal(self) -> bool:
        return self.status == "complete" and self.net_output_base_units is not None


def _utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _convert_fee_to_quote(
    fee: FeeAmount,
    assets: dict[str, Asset],
    output: Asset,
    rates: dict[tuple[str, str], FxRate],
    now: datetime,
    max_rate_age_seconds: int,
) -> tuple[int | None, str | None]:
    if fee.asset_id == output.asset_id:
        return fee.amount_base_units, None
    source_asset = assets.get(fee.asset_id)
    if source_asset is None:
        return None, f"asset_metadata_missing:{fee.asset_id}"
    rate = rates.get((fee.asset_id, output.asset_id))
    if rate is None:
        return None, f"fx_rate_missing:{fee.asset_id}->{output.asset_id}"
    age = (now - _utc(rate.observed_at, "FX observed_at")).total_seconds()
    if age < -2 or age > max_rate_age_seconds:
        return None, f"fx_rate_not_fresh:{fee.asset_id}->{output.asset_id}"
    with localcontext() as ctx:
        ctx.prec = 90
        source_human = Decimal(fee.amount_base_units) / (Decimal(10) ** source_asset.decimals)
        quote_human = source_human * rate.quote_per_base
        quote_base = quote_human * (Decimal(10) ** output.decimals)
        # Round costs upward: never understate a fee due to base-unit rounding.
        return int(quote_base.to_integral_value(rounding=ROUND_CEILING)), None


def value_thorchain_quote_costs(
    quote: object,
    *,
    input_asset: Asset,
    output_asset: Asset,
    additional_fees: Iterable[FeeAmount],
    asset_metadata: Iterable[Asset],
    fx_rates: Iterable[FxRate],
    now: datetime,
    max_rate_age_seconds: int = 30,
    conditional_refund_fee: FeeAmount | None = None,
    refund_probability: Decimal | None = None,
) -> ThorchainCostValuation:
    """Value additional costs in the quote output asset, failing closed on unknowns.

    conditional_refund_fee is a worst-case-only cost unless a defensible probability
    is explicitly supplied. It is not silently treated as a certain or zero fee.
    """
    from bot.thorchain_quote import ThorchainSwapQuote

    if not isinstance(quote, ThorchainSwapQuote):
        raise ValueError("quote must be a normalized ThorchainSwapQuote")
    if not isinstance(input_asset, Asset) or not isinstance(output_asset, Asset):
        raise ValueError("input_asset and output_asset must be Asset instances")
    current = _utc(now, "now")
    if type(max_rate_age_seconds) is not int or max_rate_age_seconds < 0:
        raise ValueError("max_rate_age_seconds must be a non-negative integer")
    if quote.from_asset != input_asset.asset_id or quote.to_asset != output_asset.asset_id:
        raise ValueError("asset metadata does not match normalized quote")
    if not quote.is_valid_at(current):
        raise ValueError("THORChain quote is expired")
    if refund_probability is not None and conditional_refund_fee is None:
        raise ValueError("refund_probability requires conditional_refund_fee")
    if refund_probability is not None:
        refund_probability = Decimal(str(refund_probability))
        if not refund_probability.is_finite() or not Decimal(0) <= refund_probability <= Decimal(1):
            raise ValueError("refund_probability must be between zero and one")

    assets: dict[str, Asset] = {}
    for asset in asset_metadata:
        if not isinstance(asset, Asset):
            raise ValueError("asset_metadata entries must be Asset instances")
        if asset.asset_id in assets:
            raise ValueError(f"duplicate asset metadata: {asset.asset_id}")
        assets[asset.asset_id] = asset
    for canonical_asset in (input_asset, output_asset):
        existing = assets.get(canonical_asset.asset_id)
        if existing is not None and existing != canonical_asset:
            raise ValueError(f"asset metadata conflicts with canonical asset: {canonical_asset.asset_id}")
        assets[canonical_asset.asset_id] = canonical_asset

    rates: dict[tuple[str, str], FxRate] = {}
    for rate in fx_rates:
        if not isinstance(rate, FxRate):
            raise ValueError("fx_rates entries must be FxRate instances")
        pair = (rate.base_asset_id, rate.quote_asset_id)
        if pair in rates:
            raise ValueError(f"duplicate FX rate: {pair[0]}->{pair[1]}")
        rates[pair] = rate
    costs = tuple(additional_fees)
    if any(not isinstance(fee, FeeAmount) for fee in costs):
        raise ValueError("additional_fees entries must be FeeAmount instances")
    if conditional_refund_fee is not None and not isinstance(conditional_refund_fee, FeeAmount):
        raise ValueError("conditional_refund_fee must be a FeeAmount")
    if not isinstance(input_asset, Asset) or not isinstance(output_asset, Asset):
        raise ValueError("input_asset and output_asset must be Asset instances")
    reasons: list[str] = []
    used: list[str] = []
    converted: list[int] = []

    for fee in costs:
        amount, reason = _convert_fee_to_quote(
            fee, assets, output_asset, rates, current, max_rate_age_seconds
        )
        if reason:
            reasons.append(reason)
        elif amount is not None:
            converted.append(amount)
            if fee.asset_id != output_asset.asset_id:
                used.append(f"{fee.asset_id}->{output_asset.asset_id}")

    mandatory = None if reasons else sum(converted)
    refund_worst: int | None = 0
    if conditional_refund_fee is not None:
        refund_worst, reason = _convert_fee_to_quote(
            conditional_refund_fee, assets, output_asset, rates, current, max_rate_age_seconds
        )
        if reason:
            reasons.append(reason)
            refund_worst = None
        elif conditional_refund_fee.asset_id != output_asset.asset_id:
            used.append(f"{conditional_refund_fee.asset_id}->{output_asset.asset_id}")

    expected_refund_cost = 0
    if conditional_refund_fee is not None and refund_probability is not None and refund_worst is not None:
        with localcontext() as ctx:
            ctx.prec = 90
            expected_refund_cost = int(
                (Decimal(refund_worst) * refund_probability).to_integral_value(rounding=ROUND_CEILING)
            )

    net = (
        None if mandatory is None
        else quote.expected_amount_out_base_units - mandatory - expected_refund_cost
    )
    worst = (
        None if mandatory is None or refund_worst is None
        else quote.expected_amount_out_base_units - mandatory - refund_worst
    )
    if net is not None and net <= 0:
        reasons.append("additional_costs_consume_expected_output")
    if conditional_refund_fee is not None and refund_probability is None:
        reasons.append("refund_probability_unknown")
        status = "unknown"
        net = None
    else:
        status = "complete" if not reasons else "unknown"
    if worst is not None and worst <= 0:
        reasons.append("worst_case_costs_consume_expected_output")
        status = "unknown"
        net = None

    return ThorchainCostValuation(
        status=status,
        input_asset_id=input_asset.asset_id,
        output_asset_id=output_asset.asset_id,
        expected_output_base_units=quote.expected_amount_out_base_units,
        mandatory_costs_output_base_units=mandatory,
        net_output_base_units=net,
        worst_case_net_output_base_units=worst,
        unknown_reasons=tuple(dict.fromkeys(reasons)),
        conversions_used=tuple(sorted(set(used))),
        # Evidence only. expected_amount_out already includes these fees.
        protocol_output_fees_retained_base_units=quote.fees.total,
    )
