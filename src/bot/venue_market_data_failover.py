"""Fail-closed, sticky venue selection for isolated Spot market-data feeds.

This selector consumes already validated/persisted health evidence. It does not
merge books or trades and does not perform network I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from bot.venue_market_data_quality_policy import get_venue_quality_policy


VENUE_FAILOVER_PRIORITY = (
    "binance",
    "okx_spot",
    "bybit_spot",
    "coinbase_exchange",
    "kraken_spot",
)


@dataclass(frozen=True, slots=True)
class VenueSelection:
    provider_id: str | None
    instrument: str
    base_asset: str
    quote_asset: str
    market_type: str
    reason: str


def _fresh_persisted(evidence: Mapping[str, Any]) -> bool:
    return (
        evidence.get("fresh") is True
        and evidence.get("persisted") is True
        and evidence.get("integrity_valid") is True
    )


def venue_is_eligible(
    provider_id: str,
    *,
    instrument: str,
    base_asset: str,
    quote_asset: str,
    market_type: str,
    book: Mapping[str, Any],
    trades: Mapping[str, Any],
) -> bool:
    """Require same-provider, same-market fresh persisted book and trade proof."""
    policy = get_venue_quality_policy(provider_id)
    if policy is None or not policy.enabled or market_type != "spot":
        return False
    expected_identity = (instrument, base_asset, quote_asset, market_type)
    book_identity = (
        book.get("instrument"), book.get("base_asset"),
        book.get("quote_asset"), book.get("market_type"),
    )
    trade_identity = (
        trades.get("instrument"), trades.get("base_asset"),
        trades.get("quote_asset"), trades.get("market_type"),
    )
    if book_identity != expected_identity or trade_identity != expected_identity:
        return False
    if book.get("provider_id") != provider_id or trades.get("provider_id") != provider_id:
        return False
    if not _fresh_persisted(book) or not _fresh_persisted(trades):
        return False
    roots = (policy.upstream_root,)
    metadata = book.get("sequence_metadata")
    if not isinstance(metadata, dict):
        return False
    return (
        policy.accepts_book(
            provider_id=provider_id,
            source_id=str(book.get("source_id") or ""),
            market_type=str(book.get("market_type") or ""),
            endpoint_id=str(book.get("endpoint_id") or ""),
            upstream_roots=tuple(book.get("upstream_roots") or ()),
            sequence_id=book.get("sequence_id"),
            sequence_metadata=metadata,
        )
        and policy.accepts_trades(
            provider_id=provider_id,
            source_id=str(trades.get("source_id") or ""),
            market_type=str(trades.get("market_type") or ""),
            endpoint_id=str(trades.get("endpoint_id") or ""),
            upstream_roots=tuple(trades.get("upstream_roots") or ()),
        )
        and tuple(book.get("upstream_roots") or ()) == roots
        and tuple(trades.get("upstream_roots") or ()) == roots
    )


def select_active_venue(
    venue_evidence: Mapping[str, Mapping[str, Mapping[str, Any]]],
    *,
    instrument: str,
    base_asset: str,
    quote_asset: str,
    market_type: str = "spot",
    current_provider: str | None = None,
) -> VenueSelection:
    """Keep the current eligible venue; otherwise choose first eligible priority.

    venue_evidence maps provider -> {"book": evidence, "trades": evidence}.
    An absent or malformed feed fails closed.
    """
    eligible: list[str] = []
    for provider_id in VENUE_FAILOVER_PRIORITY:
        pair = venue_evidence.get(provider_id)
        if not isinstance(pair, Mapping):
            continue
        book, trades = pair.get("book"), pair.get("trades")
        if not isinstance(book, Mapping) or not isinstance(trades, Mapping):
            continue
        if venue_is_eligible(
            provider_id,
            instrument=instrument,
            base_asset=base_asset,
            quote_asset=quote_asset,
            market_type=market_type,
            book=book,
            trades=trades,
        ):
            eligible.append(provider_id)

    if current_provider in eligible:
        chosen, reason = current_provider, "sticky_current_venue"
    elif eligible:
        chosen, reason = eligible[0], "priority_failover"
    else:
        chosen, reason = None, "no_eligible_venue_fail_closed"
    return VenueSelection(
        provider_id=chosen,
        instrument=instrument,
        base_asset=base_asset,
        quote_asset=quote_asset,
        market_type=market_type,
        reason=reason,
    )
