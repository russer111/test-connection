"""Isolated reference model binding a risk approval to an exact order intent.

This is research-only code. It has no database, venue, wallet, or execution adapter.
It models authorization/fill validation; it is not a production security boundary.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re


class FingerprintError(ValueError):
    """Raised when an authorization or fill does not match its approved intent."""


def _decimal(value, name, *, positive=False, non_negative=False):
    if isinstance(value, bool):
        raise FingerprintError(f"{name} must be a Decimal-compatible number, not bool")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise FingerprintError(f"{name} is not a valid decimal") from None
    if not result.is_finite():
        raise FingerprintError(f"{name} must be finite")
    if positive and result <= 0:
        raise FingerprintError(f"{name} must be positive")
    if non_negative and result < 0:
        raise FingerprintError(f"{name} must be non-negative")
    return result


def _decimal_text(value):
    # Normalize equivalent decimal spellings without converting through float.
    value = _decimal(value, "decimal")
    if value == 0:
        return "0"
    return format(value.normalize(), "f")


def _required_text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise FingerprintError(f"{name} is required")
    if value != value.strip():
        raise FingerprintError(f"{name} must not contain surrounding whitespace")
    return value


@dataclass(frozen=True)
class OrderIntent:
    intent_id: str
    portfolio_id: str
    strategy_id: str
    venue: str
    market: str
    side: str
    base_asset: str
    quote_asset: str
    quantity: Decimal
    limit_price: Decimal
    max_fee: Decimal
    fee_asset: str
    quote_version: str

    def __post_init__(self):
        for name in ("intent_id", "portfolio_id", "strategy_id", "venue", "market",
                     "base_asset", "quote_asset", "fee_asset", "quote_version"):
            _required_text(getattr(self, name), name)
        if self.side not in ("BUY", "SELL"):
            raise FingerprintError("side must be BUY or SELL")
        _decimal(self.quantity, "quantity", positive=True)
        _decimal(self.limit_price, "limit_price", positive=True)
        _decimal(self.max_fee, "max_fee", non_negative=True)
        if self.base_asset == self.quote_asset:
            raise FingerprintError("base_asset and quote_asset must differ")

    def canonical_payload(self):
        return {
            "schema": "risk-intent-v1",
            "intent_id": self.intent_id,
            "portfolio_id": self.portfolio_id,
            "strategy_id": self.strategy_id,
            "venue": self.venue,
            "market": self.market,
            "side": self.side,
            "base_asset": self.base_asset,
            "quote_asset": self.quote_asset,
            "quantity": _decimal_text(self.quantity),
            "limit_price": _decimal_text(self.limit_price),
            "max_fee": _decimal_text(self.max_fee),
            "fee_asset": self.fee_asset,
            "quote_version": self.quote_version,
        }


def intent_fingerprint(intent):
    if not isinstance(intent, OrderIntent):
        raise FingerprintError("intent must be an OrderIntent")
    canonical = json.dumps(intent.canonical_payload(), sort_keys=True,
                           separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RiskAuthorization:
    intent_id: str
    fingerprint: str
    risk_event_id: str
    allowed: bool = True

    def __post_init__(self):
        _required_text(self.intent_id, "intent_id")
        _required_text(self.risk_event_id, "risk_event_id")
        if not isinstance(self.allowed, bool) or not self.allowed:
            raise FingerprintError("authorization is not allowed")
        if not isinstance(self.fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", self.fingerprint):
            raise FingerprintError("missing or malformed SHA-256 fingerprint")


def issue_authorization(intent, risk_event_id):
    return RiskAuthorization(
        intent_id=intent.intent_id,
        fingerprint=intent_fingerprint(intent),
        risk_event_id=_required_text(risk_event_id, "risk_event_id"),
    )


@dataclass(frozen=True)
class FillEvidence:
    intent_id: str
    portfolio_id: str
    strategy_id: str
    venue: str
    market: str
    side: str
    base_asset: str
    quote_asset: str
    filled_quantity: Decimal
    execution_price: Decimal
    fee_amount: Decimal
    fee_asset: str
    quote_version: str
    fill_id: str

    def __post_init__(self):
        for name in ("intent_id", "portfolio_id", "strategy_id", "venue", "market",
                     "base_asset", "quote_asset", "fee_asset", "quote_version", "fill_id"):
            _required_text(getattr(self, name), name)
        if self.side not in ("BUY", "SELL"):
            raise FingerprintError("side must be BUY or SELL")
        _decimal(self.filled_quantity, "filled_quantity", positive=True)
        _decimal(self.execution_price, "execution_price", positive=True)
        _decimal(self.fee_amount, "fee_amount", non_negative=True)


def verify_fill(intent, authorization, fill):
    """Validate identity and conservative execution bounds for one partial/full fill."""
    if not isinstance(intent, OrderIntent) or not isinstance(authorization, RiskAuthorization):
        raise FingerprintError("intent and authorization are required")
    if not isinstance(fill, FillEvidence):
        raise FingerprintError("fill evidence is required")
    expected = intent_fingerprint(intent)
    if authorization.intent_id != intent.intent_id or authorization.fingerprint != expected:
        raise FingerprintError("risk authorization fingerprint does not match persisted intent")
    for field in ("intent_id", "portfolio_id", "strategy_id", "venue", "market", "side",
                  "base_asset", "quote_asset", "fee_asset", "quote_version"):
        if getattr(fill, field) != getattr(intent, field):
            raise FingerprintError(f"fill {field} does not match authorized intent")
    qty = _decimal(fill.filled_quantity, "filled_quantity", positive=True)
    if qty > _decimal(intent.quantity, "quantity", positive=True):
        raise FingerprintError("fill quantity exceeds authorized quantity")
    price = _decimal(fill.execution_price, "execution_price", positive=True)
    limit_price = _decimal(intent.limit_price, "limit_price", positive=True)
    if intent.side == "BUY" and price > limit_price:
        raise FingerprintError("BUY fill exceeds authorized limit price")
    if intent.side == "SELL" and price < limit_price:
        raise FingerprintError("SELL fill is below authorized limit price")
    fee = _decimal(fill.fee_amount, "fee_amount", non_negative=True)
    if fee > _decimal(intent.max_fee, "max_fee", non_negative=True):
        raise FingerprintError("fill fee exceeds authorized maximum")
    return True
