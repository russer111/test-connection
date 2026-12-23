"""Strict read-only validation for THORChain swap quotes.

The quote response is treated as short-lived evidence, never as an execution
instruction. Inbound addresses and memos are deliberately not exposed by the
normalized object and must be fetched again immediately before any separately
approved manual action.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Mapping


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a positive integer")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.isdigit():
        parsed = int(value)
    else:
        raise ValueError(f"{field} must be a positive integer")
    if parsed <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return parsed


def _nonnegative_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a non-negative integer")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.isdigit():
        parsed = int(value)
    else:
        raise ValueError(f"{field} must be a non-negative integer")
    if parsed < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return parsed


def _asset(value: str, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{field} must be a non-empty canonical asset identifier")
    return value.upper()


def _aware_utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return value.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class ThorchainQuoteFees:
    asset: str
    affiliate: int
    outbound: int
    liquidity: int
    total: int
    slippage_bps: int
    total_bps: int


@dataclass(frozen=True, slots=True)
class ThorchainSwapQuote:
    """Normalized quote metadata; intentionally excludes inbound address and memo."""

    from_asset: str
    to_asset: str
    amount_in_base_units: int
    expected_amount_out_base_units: int
    recommended_min_amount_in_base_units: int
    expiry_epoch_seconds: int
    fees: ThorchainQuoteFees
    slippage_bps: int
    streaming_slippage_bps: int | None
    streaming_swap_blocks: int
    total_swap_seconds: int
    raw_response_sha256: str

    def is_valid_at(self, now: datetime) -> bool:
        """A quote expires at the endpoint's expiry instant; equality is expired."""
        return int(_aware_utc(now).timestamp()) < self.expiry_epoch_seconds


def normalize_thorchain_swap_quote(
    response: Mapping[str, Any],
    *,
    from_asset: str,
    to_asset: str,
    amount_in_base_units: int,
    now: datetime,
) -> ThorchainSwapQuote:
    """Validate a fresh THORNode quote without preparing or executing a swap.

    THORChain amounts are expressed in 1e8 base units. expected_amount_out is
    already net of the protocol's quoted output-side fees; this function never
    subtracts the fee breakdown a second time.
    """
    if not isinstance(response, Mapping):
        raise ValueError("quote response must be an object")
    source = _asset(from_asset, "from_asset")
    target = _asset(to_asset, "to_asset")
    amount = _positive_int(amount_in_base_units, "amount_in_base_units")
    current = _aware_utc(now)

    fees_raw = response.get("fees")
    if not isinstance(fees_raw, Mapping):
        raise ValueError("quote fees object is required")
    fee_asset = _asset(fees_raw.get("asset"), "fees.asset")
    if fee_asset != target:
        raise ValueError("quote fee asset does not match requested output asset")

    affiliate = _nonnegative_int(fees_raw.get("affiliate"), "fees.affiliate")
    outbound = _nonnegative_int(fees_raw.get("outbound"), "fees.outbound")
    liquidity = _nonnegative_int(fees_raw.get("liquidity"), "fees.liquidity")
    total = _nonnegative_int(fees_raw.get("total"), "fees.total")
    if affiliate + outbound + liquidity != total:
        raise ValueError("quote fee components do not reconcile to fees.total")

    fee_slippage = _nonnegative_int(fees_raw.get("slippage_bps"), "fees.slippage_bps")
    total_bps = _nonnegative_int(fees_raw.get("total_bps"), "fees.total_bps")
    slippage = _nonnegative_int(response.get("slippage_bps"), "slippage_bps")
    if any(value > 10_000 for value in (fee_slippage, total_bps, slippage)):
        raise ValueError("quote basis-point fields exceed 10000")

    expiry = _positive_int(response.get("expiry"), "expiry")
    if expiry <= int(current.timestamp()):
        raise ValueError("THORChain quote is expired")
    minimum = _positive_int(
        response.get("recommended_min_amount_in"), "recommended_min_amount_in"
    )
    if amount < minimum:
        raise ValueError("requested amount is below THORChain recommended minimum")

    expected = _positive_int(response.get("expected_amount_out"), "expected_amount_out")
    streaming_raw = response.get("streaming_slippage_bps")
    streaming_slippage = (
        None if streaming_raw in (None, "") else
        _nonnegative_int(streaming_raw, "streaming_slippage_bps")
    )
    if streaming_slippage is not None and streaming_slippage > 10_000:
        raise ValueError("streaming_slippage_bps exceeds 10000")

    streaming_blocks = _nonnegative_int(
        response.get("streaming_swap_blocks", 0), "streaming_swap_blocks"
    )
    total_seconds = _nonnegative_int(
        response.get("total_swap_seconds", 0), "total_swap_seconds"
    )

    try:
        canonical = json.dumps(
            dict(response), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("quote response must be finite JSON-compatible data") from exc
    digest = hashlib.sha256(canonical).hexdigest()

    return ThorchainSwapQuote(
        from_asset=source,
        to_asset=target,
        amount_in_base_units=amount,
        expected_amount_out_base_units=expected,
        recommended_min_amount_in_base_units=minimum,
        expiry_epoch_seconds=expiry,
        fees=ThorchainQuoteFees(
            asset=fee_asset,
            affiliate=affiliate,
            outbound=outbound,
            liquidity=liquidity,
            total=total,
            slippage_bps=fee_slippage,
            total_bps=total_bps,
        ),
        slippage_bps=slippage,
        streaming_slippage_bps=streaming_slippage,
        streaming_swap_blocks=streaming_blocks,
        total_swap_seconds=total_seconds,
        raw_response_sha256=digest,
    )
