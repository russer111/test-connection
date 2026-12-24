"""Read-only validator for THORChain swap quote economics.

Research-only pure Python reference. It never signs, builds, or broadcasts a transaction.
It deliberately does not retain or return the ephemeral inbound address.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
from typing import Any


class QuoteValidationError(ValueError):
    pass


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise QuoteValidationError(f"{field} must be a non-empty trimmed string")
    return value


def _integer(value: Any, field: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool):
        raise QuoteValidationError(f"{field} must be an integer, not bool")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        parsed = int(value)
    else:
        raise QuoteValidationError(f"{field} must be an unsigned integer or digit string")
    if parsed < minimum:
        raise QuoteValidationError(f"{field} must be >= {minimum}")
    return parsed


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, (bool, float)):
        raise QuoteValidationError(f"{field} must not be bool or binary float")
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise QuoteValidationError(f"{field} is not a valid decimal") from None
    if not amount.is_finite() or amount < 0:
        raise QuoteValidationError(f"{field} must be finite and non-negative")
    return amount


@dataclass(frozen=True)
class QuoteRequest:
    from_asset: str
    to_asset: str
    amount_base_units: int
    destination: str
    fetched_at_epoch: int
    liquidity_tolerance_bps: int | None = None

    def __post_init__(self):
        _text(self.from_asset, "from_asset")
        _text(self.to_asset, "to_asset")
        _text(self.destination, "destination")
        _integer(self.amount_base_units, "amount_base_units", minimum=1)
        _integer(self.fetched_at_epoch, "fetched_at_epoch", minimum=1)
        if self.from_asset == self.to_asset:
            raise QuoteValidationError("from_asset and to_asset must differ")
        if self.liquidity_tolerance_bps is not None:
            _integer(self.liquidity_tolerance_bps, "liquidity_tolerance_bps", minimum=1)
            if self.liquidity_tolerance_bps >= 10_000:
                raise QuoteValidationError("liquidity_tolerance_bps must be below 10000")


@dataclass(frozen=True)
class ValidatedQuote:
    from_asset: str
    to_asset: str
    amount_base_units: int
    expected_amount_out_base_units: int
    recommended_min_amount_in_base_units: int
    dust_threshold_base_units: int
    expiry_epoch: int
    fee_asset: str
    fee_total_base_units: int
    quoted_slippage_bps: int
    fees_slippage_bps: int
    streaming_slippage_bps: int | None
    total_fee_bps: int
    streaming_expected_amount_out_base_units: int | None
    streaming_swap_seconds: int | None
    total_swap_seconds: int | None


def validate_quote(request: QuoteRequest, payload: dict[str, Any], *, now_epoch: int) -> ValidatedQuote:
    """Validate quote freshness and economic fields without retaining inbound address."""
    if not isinstance(request, QuoteRequest) or not isinstance(payload, dict):
        raise QuoteValidationError("typed request and object quote payload are required")
    now = _integer(now_epoch, "now_epoch", minimum=1)
    if now < request.fetched_at_epoch:
        raise QuoteValidationError("current time precedes quote fetch time")
    if now - request.fetched_at_epoch > 600:
        raise QuoteValidationError("quote is older than the documented 10-minute validity window")

    expiry = _integer(payload.get("expiry"), "expiry", minimum=1)
    if expiry <= now:
        raise QuoteValidationError("quote has expired")
    if expiry <= request.fetched_at_epoch or expiry - request.fetched_at_epoch > 600:
        raise QuoteValidationError("quote expiry is outside the documented 10-minute window")

    expected = _integer(payload.get("expected_amount_out"), "expected_amount_out", minimum=1)
    recommended_min = _integer(payload.get("recommended_min_amount_in"), "recommended_min_amount_in", minimum=1)
    dust = _integer(payload.get("dust_threshold"), "dust_threshold", minimum=1)
    if request.amount_base_units < recommended_min:
        raise QuoteValidationError("input amount is below THORChain recommended minimum")
    if request.amount_base_units < dust:
        raise QuoteValidationError("input amount is below source-chain dust threshold")

    fees = payload.get("fees")
    if not isinstance(fees, dict):
        raise QuoteValidationError("fees object is required")
    fee_asset = _text(fees.get("asset"), "fees.asset")
    fee_total = _integer(fees.get("total"), "fees.total", minimum=0)
    quoted_slippage = _integer(payload.get("slippage_bps"), "slippage_bps", minimum=0)
    fees_slippage = _integer(fees.get("slippage_bps"), "fees.slippage_bps", minimum=0)
    streaming_slippage_raw = payload.get("streaming_slippage_bps")
    streaming_slippage = None if streaming_slippage_raw in (None, "") else _integer(
        streaming_slippage_raw, "streaming_slippage_bps", minimum=0
    )
    total_bps = _integer(fees.get("total_bps", 0), "fees.total_bps", minimum=0)
    if any(value >= 10_000 for value in (quoted_slippage, fees_slippage, total_bps)) or (
        streaming_slippage is not None and streaming_slippage >= 10_000
    ):
        raise QuoteValidationError("slippage/fee basis points must be below 10000")
    components = {}
    for component in ("affiliate", "outbound", "liquidity"):
        if component in fees:
            components[component] = _integer(fees[component], f"fees.{component}", minimum=0)
    if len(components) == 3 and sum(components.values()) != fee_total:
        raise QuoteValidationError("fee components do not sum to fees.total")

    streaming_out = payload.get("expected_amount_out_streaming")
    if streaming_out in (None, ""):
        streaming_out_value = None
    else:
        streaming_out_value = _integer(streaming_out, "expected_amount_out_streaming", minimum=1)
    streaming_seconds_raw = payload.get("streaming_swap_seconds")
    streaming_seconds = None if streaming_seconds_raw in (None, "") else _integer(streaming_seconds_raw, "streaming_swap_seconds")
    total_seconds_raw = payload.get("total_swap_seconds")
    total_seconds = None if total_seconds_raw in (None, "") else _integer(total_seconds_raw, "total_swap_seconds")

    return ValidatedQuote(
        from_asset=request.from_asset,
        to_asset=request.to_asset,
        amount_base_units=request.amount_base_units,
        expected_amount_out_base_units=expected,
        recommended_min_amount_in_base_units=recommended_min,
        dust_threshold_base_units=dust,
        expiry_epoch=expiry,
        fee_asset=fee_asset,
        fee_total_base_units=fee_total,
        quoted_slippage_bps=quoted_slippage,
        fees_slippage_bps=fees_slippage,
        streaming_slippage_bps=streaming_slippage,
        total_fee_bps=total_bps,
        streaming_expected_amount_out_base_units=streaming_out_value,
        streaming_swap_seconds=streaming_seconds,
        total_swap_seconds=total_seconds,
    )
