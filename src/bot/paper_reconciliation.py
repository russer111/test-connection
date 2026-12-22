"""Independent, read-only reconciliation of the paper ledger and account state."""
from __future__ import annotations

import hashlib
import contextlib
import json
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext

from sqlalchemy import select, text

from bot.paper_intent import fingerprint_paper_intent, paper_intent_fill_mismatches
from bot.storage import (
    PaperLedgerEvent,
    PaperPortfolio,
    PaperPosition,
    RiskAuditEvent,
)


ZERO = Decimal("0")
CASH_QUANTUM = Decimal("0.0000000001")
UNIT_QUANTUM = Decimal("0.000000000000000001")


def _amount(value: object) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("invalid_decimal") from exc
    if not result.is_finite():
        raise ValueError("non_finite_decimal")
    return result


def _decimal_text(value: Decimal) -> str:
    text_value = format(value, "f")
    if "." in text_value:
        text_value = text_value.rstrip("0").rstrip(".")
    return text_value or "0"


def _rounded_cash(value: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 80
        return value.quantize(CASH_QUANTUM, rounding=ROUND_HALF_EVEN)


def _rounded_unit(value: Decimal, *, legacy: bool = False) -> Decimal:
    quantum = CASH_QUANTUM if legacy else UNIT_QUANTUM
    with localcontext() as context:
        context.prec = 80
        return value.quantize(quantum, rounding=ROUND_HALF_EVEN)


def _payload_hash(payload: dict) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


@contextlib.asynccontextmanager
async def _reconciliation_session(store, session):
    if session is not None:
        yield session
        return
    async with store.sessions() as owned_session:
        async with owned_session.begin():
            dialect = store.engine.dialect.name
            if dialect == "sqlite":
                # SQLite's legacy driver does not start a DB transaction for SELECT.
                # Pin one read snapshot before loading portfolio, journal and positions.
                await owned_session.execute(text("BEGIN"))
            elif dialect != "postgresql":
                raise RuntimeError(
                    f"Paper portfolio reconciliation is unsupported for {dialect!r}"
                )
            yield owned_session


async def reconcile_paper_portfolio(store, strategy_id: str, *, session=None) -> dict:
    """Rebuild cash, positions and realized PnL from the complete immutable journal.

    This routine is read-only. It deliberately does not infer unrealized PnL:
    that requires independently sourced, timestamped market marks.
    """
    strategy = str(strategy_id or "").strip()
    issues: list[str] = []
    async with _reconciliation_session(store, session) as session:
        # On PostgreSQL this row lock serializes reconciliation with every fill,
        # which takes the same portfolio lock before changing cash or positions.
        portfolio = await session.scalar(
            select(PaperPortfolio)
            .where(PaperPortfolio.strategy_id == strategy)
            .with_for_update()
        )
        if portfolio is None:
            return {
                "status": "BLOCKED",
                "strategy_id": strategy,
                "issues": ["portfolio_missing"],
                "live_execution_enabled": False,
            }
        events = list((await session.scalars(
            select(PaperLedgerEvent)
            .where(PaperLedgerEvent.strategy_id == strategy)
            .order_by(PaperLedgerEvent.id.asc())
        )).all())
        stored_positions = list((await session.scalars(
            select(PaperPosition)
            .where(PaperPosition.strategy_id == strategy)
            .order_by(PaperPosition.asset.asc())
        )).all())

        expected_cash = ZERO
        initial_cash = _amount(portfolio.initial_cash)
        positions: dict[str, dict[str, Decimal]] = {}
        realized_total = ZERO
        deposits = 0

        base_currency = str(portfolio.base_currency or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{3,5}", base_currency):
            issues.append("invalid_base_currency")
        if not events:
            issues.append("ledger_empty")

        seen_keys: set[str] = set()
        for index, event in enumerate(events):
            if event.event_key in seen_keys:
                issues.append(f"duplicate_event_key:{event.id}")
            seen_keys.add(event.event_key)
            if event.payload_hash != _payload_hash(event.payload):
                issues.append(f"payload_hash_mismatch:{event.id}")

            try:
                quantity = _amount(event.quantity) if event.quantity is not None else None
                price = _amount(event.price) if event.price is not None else None
                fee = _amount(event.fee)
                cash_delta = _amount(event.cash_delta)
                event_realized = _amount(event.realized_pnl)
            except ValueError as exc:
                issues.append(f"invalid_event_amount:{event.id}:{exc}")
                continue

            if event.event_type == "INITIAL_DEPOSIT":
                deposits += 1
                expected_payload = {
                    "event_type": "INITIAL_DEPOSIT",
                    "strategy_id": strategy,
                    "base_currency": base_currency,
                    "initial_cash": _decimal_text(initial_cash),
                }
                if index != 0 or deposits != 1:
                    issues.append(f"unexpected_deposit_position_or_count:{event.id}")
                if event.asset != base_currency or event.side != "DEPOSIT":
                    issues.append(f"invalid_deposit_identity:{event.id}")
                if quantity != initial_cash or price != Decimal("1") or fee != ZERO:
                    issues.append(f"invalid_deposit_amounts:{event.id}")
                if cash_delta != initial_cash or event_realized != ZERO:
                    issues.append(f"invalid_deposit_accounting:{event.id}")
                if event.payload != expected_payload:
                    issues.append(f"deposit_payload_mismatch:{event.id}")
                expected_cash += initial_cash
                continue

            if event.event_type != "FILL":
                issues.append(f"unknown_event_type:{event.id}")
                continue
            if deposits != 1:
                issues.append(f"fill_without_single_opening_deposit:{event.id}")
            if not event.asset or event.side not in {"BUY", "SELL"}:
                issues.append(f"invalid_fill_identity:{event.id}")
                continue
            if quantity is None or price is None or quantity <= ZERO or price <= ZERO or fee < ZERO:
                issues.append(f"invalid_fill_amounts:{event.id}")
                continue

            quote_currency = str(event.payload.get("quote_currency") or "USD").strip().upper()
            if quote_currency != base_currency:
                issues.append(f"fill_quote_currency_mismatch:{event.id}")
            accounting_version = event.payload.get("accounting_version", 1)
            expected_payload = {
                "event_type": "FILL",
                "strategy_id": strategy,
                "asset": event.asset,
                "side": event.side,
                "quantity": _decimal_text(quantity),
                "price": _decimal_text(price),
                "fee": _decimal_text(fee),
                "risk_event_key": event.risk_event_key,
                "risk_event_id": event.risk_event_id,
            }
            # Preserve compatibility with pre-currency-tag USD ledger events.
            if "quote_currency" in event.payload:
                expected_payload["quote_currency"] = quote_currency
            if "accounting_version" in event.payload:
                expected_payload["accounting_version"] = accounting_version
            if "intent_fingerprint" in event.payload:
                expected_payload["intent_fingerprint"] = event.payload["intent_fingerprint"]
            if event.payload != expected_payload:
                issues.append(f"fill_payload_mismatch:{event.id}")
            if not event.risk_event_key or not event.risk_event_id:
                issues.append(f"risk_reference_missing:{event.id}")
            else:
                risk = await session.scalar(select(RiskAuditEvent).where(
                    RiskAuditEvent.id == event.risk_event_id,
                    RiskAuditEvent.event_key == event.risk_event_key,
                ))
                if (
                    risk is None
                    or risk.state != "NORMAL"
                    or risk.payload.get("strategy_id") != strategy
                    or risk.payload.get("decision", {}).get("allow_new_simulated_entries") is not True
                ):
                    issues.append(f"risk_authorization_invalid:{event.id}")
                elif "intent_fingerprint" in event.payload:
                    authorized_intent = risk.payload.get("intent_payload")
                    authorized_fingerprint = risk.payload.get("intent_fingerprint")
                    intent_fingerprint = event.payload.get("intent_fingerprint")
                    if (
                        not isinstance(authorized_intent, dict)
                        or authorized_fingerprint != intent_fingerprint
                        or fingerprint_paper_intent(authorized_intent) != intent_fingerprint
                    ):
                        issues.append(f"risk_intent_fingerprint_invalid:{event.id}")
                    else:
                        mismatches = paper_intent_fill_mismatches(
                            authorized_intent,
                            strategy_id=strategy,
                            event_key=event.event_key,
                            risk_event_key=event.risk_event_key,
                            asset=str(event.asset or "").strip().upper(),
                            quote_currency=quote_currency,
                            side=str(event.side or "").strip().upper(),
                            quantity=quantity,
                            price=price,
                            fee=fee,
                        )
                        if mismatches:
                            issues.append(
                                f"risk_intent_fill_mismatch:{event.id}:{','.join(mismatches)}"
                            )

            if type(accounting_version) is not int or accounting_version not in {1, 2}:
                issues.append(f"unsupported_accounting_version:{event.id}")
                continue
            position = positions.setdefault(
                event.asset,
                {"quantity": ZERO, "average_cost": ZERO, "has_v2": False},
            )
            with localcontext() as context:
                context.prec = 80
                raw_notional = quantity * price
                notional = _rounded_cash(raw_notional) if accounting_version == 2 else raw_notional
                if event.side == "BUY":
                    total_cost = notional + fee
                    if expected_cash < total_cost:
                        issues.append(f"negative_rebuilt_cash:{event.id}")
                    new_quantity = position["quantity"] + quantity
                    if new_quantity <= ZERO:
                        issues.append(f"invalid_rebuilt_position:{event.id}")
                        continue
                    average_cost = (
                        (position["quantity"] * position["average_cost"] + total_cost)
                        / new_quantity
                    )
                    position["average_cost"] = _rounded_unit(
                        average_cost, legacy=accounting_version == 1
                    )
                    position["quantity"] = new_quantity
                    position["has_v2"] = position["has_v2"] or accounting_version == 2
                    expected_cash -= total_cost
                    expected_event_realized = ZERO
                else:
                    if position["quantity"] < quantity:
                        issues.append(f"sell_exceeds_rebuilt_position:{event.id}")
                        continue
                    if fee > notional:
                        issues.append(f"sell_fee_exceeds_proceeds:{event.id}")
                        continue
                    expected_event_realized = _rounded_cash(
                        notional - position["average_cost"] * quantity - fee
                    )
                    position["quantity"] -= quantity
                    expected_cash += notional - fee
                    if position["quantity"] == ZERO:
                        positions.pop(event.asset, None)
            if cash_delta != (-(notional + fee) if event.side == "BUY" else notional - fee):
                issues.append(f"cash_delta_mismatch:{event.id}")
            if event_realized != expected_event_realized:
                issues.append(f"realized_pnl_mismatch:{event.id}")
            realized_total += expected_event_realized

        if deposits != 1:
            issues.append("opening_deposit_count_not_one")
        if initial_cash < ZERO:
            issues.append("negative_initial_cash")

        stored_cash = _amount(portfolio.cash_balance)
        if abs(stored_cash - expected_cash) > CASH_QUANTUM:
            issues.append("cash_balance_mismatch")

        stored = {
            item.asset: (_amount(item.quantity), _amount(item.average_cost))
            for item in stored_positions
        }
        rebuilt = {
            asset: (values["quantity"], values["average_cost"])
            for asset, values in positions.items()
            if values["quantity"] != ZERO
        }
        for asset in sorted(set(stored) | set(rebuilt)):
            actual = stored.get(asset)
            expected = rebuilt.get(asset)
            if actual is None or expected is None:
                issues.append(f"position_presence_mismatch:{asset}")
            else:
                precision = (
                    UNIT_QUANTUM if positions.get(asset, {}).get("has_v2")
                    else CASH_QUANTUM
                )
                if (
                    abs(actual[0] - expected[0]) > precision
                    or abs(actual[1] - expected[1]) > precision
                ):
                    issues.append(f"position_value_mismatch:{asset}")


        return {
            "status": "RECONCILED" if not issues else "BLOCKED",
            "strategy_id": strategy,
            "events_checked": len(events),
            "expected_cash": str(expected_cash),
            "stored_cash": str(stored_cash),
            "expected_positions": {
                asset: {
                    "quantity": str(values["quantity"]),
                    "average_cost": str(values["average_cost"]),
                }
                for asset, values in sorted(positions.items())
            },
            "stored_positions": {
                asset: {"quantity": str(values[0]), "average_cost": str(values[1])}
                for asset, values in sorted(stored.items())
            },
            "realized_pnl_from_fills": str(realized_total),
            "unrealized_pnl": None,
            "unrealized_pnl_note": "requires independent timestamped market marks",
            "issues": issues,
            "live_execution_enabled": False,
        }
