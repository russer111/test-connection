"""Original, dependency-free spot position-sizing reference prototype.

This module is intentionally isolated from the trading application. It does not
connect to a venue, create orders, read wallets, or execute transactions.

All values are Decimal quote/base units. The caller must supply validated,
fresh market data and instrument rules. This is a teaching/test prototype, not
a production risk engine.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN


@dataclass(frozen=True)
class SpotSizingInput:
    equity_quote: Decimal
    remaining_risk_quote: Decimal
    entry_price: Decimal
    stop_distance_fraction: Decimal
    round_trip_fee_fraction: Decimal
    slippage_fraction: Decimal
    max_notional_fraction: Decimal
    available_quote: Decimal
    quantity_step: Decimal


@dataclass(frozen=True)
class SpotSizingResult:
    quantity_base: Decimal
    notional_quote: Decimal
    modeled_loss_quote: Decimal
    risk_limited_quantity: Decimal
    notional_limited_quantity: Decimal
    available_balance_limited_quantity: Decimal


def _positive(name: str, value: Decimal) -> None:
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be Decimal")
    if not value.is_finite() or value <= 0:
        raise ValueError(f"{name} must be finite and > 0")


def _nonnegative(name: str, value: Decimal) -> None:
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be Decimal")
    if not value.is_finite() or value < 0:
        raise ValueError(f"{name} must be finite and >= 0")


def _floor_to_step(quantity: Decimal, step: Decimal) -> Decimal:
    units = (quantity / step).to_integral_value(rounding=ROUND_DOWN)
    return units * step


def size_spot_position(inputs: SpotSizingInput) -> SpotSizingResult:
    """Return a conservative, step-rounded long spot quantity.

    Modeled per-base-unit loss is entry * (stop distance + round-trip fee
    fraction + slippage fraction). This deliberately simple envelope excludes
    gap risk, nonlinear impact, gas, funding, pool fees and partial-fill effects.
    """
    _positive("equity_quote", inputs.equity_quote)
    _positive("remaining_risk_quote", inputs.remaining_risk_quote)
    _positive("entry_price", inputs.entry_price)
    _positive("quantity_step", inputs.quantity_step)
    _positive("available_quote", inputs.available_quote)
    _nonnegative("stop_distance_fraction", inputs.stop_distance_fraction)
    _nonnegative("round_trip_fee_fraction", inputs.round_trip_fee_fraction)
    _nonnegative("slippage_fraction", inputs.slippage_fraction)
    _nonnegative("max_notional_fraction", inputs.max_notional_fraction)

    if inputs.stop_distance_fraction + inputs.round_trip_fee_fraction + inputs.slippage_fraction <= 0:
        raise ValueError("modeled adverse move and costs must be > 0")
    if inputs.max_notional_fraction > 1:
        raise ValueError("max_notional_fraction must be <= 1")

    loss_fraction = (
        inputs.stop_distance_fraction
        + inputs.round_trip_fee_fraction
        + inputs.slippage_fraction
    )
    modeled_loss_per_base = inputs.entry_price * loss_fraction

    risk_qty = inputs.remaining_risk_quote / modeled_loss_per_base
    notional_cap = inputs.equity_quote * inputs.max_notional_fraction
    notional_qty = notional_cap / inputs.entry_price
    balance_qty = inputs.available_quote / inputs.entry_price

    raw_qty = min(risk_qty, notional_qty, balance_qty)
    qty = _floor_to_step(raw_qty, inputs.quantity_step)
    notional = qty * inputs.entry_price
    modeled_loss = qty * modeled_loss_per_base

    # Final defensive assertions protect against rounding/implementation errors.
    if notional > notional_cap or notional > inputs.available_quote:
        raise ArithmeticError("rounded quantity exceeds a notional/balance cap")
    if modeled_loss > inputs.remaining_risk_quote:
        raise ArithmeticError("rounded quantity exceeds remaining risk budget")

    return SpotSizingResult(
        quantity_base=qty,
        notional_quote=notional,
        modeled_loss_quote=modeled_loss,
        risk_limited_quantity=risk_qty,
        notional_limited_quantity=notional_qty,
        available_balance_limited_quantity=balance_qty,
    )
