"""Provider-specific quality policy for isolated Spot market-data feeds.

This registry deliberately enables only adapters whose native book/trade identity
and sequence semantics are currently represented in the evidence contracts.
A configured provider is not eligible for failover merely because it is listed here.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VenueQualityPolicy:
    provider_id: str
    book_source_id: str
    trade_source_id: str
    upstream_root: str
    market_type: str
    book_endpoint_id: str
    trade_endpoint_ids: tuple[str, ...]
    sequence_semantics: str
    enabled: bool = True

    def accepts_book(
        self,
        *,
        provider_id: str,
        source_id: str,
        market_type: str,
        endpoint_id: str,
        upstream_roots: tuple[str, ...],
        sequence_id: str | None,
        sequence_metadata: dict[str, object],
    ) -> bool:
        if (
            not self.enabled
            or provider_id != self.provider_id
            or source_id != self.book_source_id
            or market_type != self.market_type
            or endpoint_id != self.book_endpoint_id
            or upstream_roots != (self.upstream_root,)
            or not isinstance(sequence_metadata, dict)
        ):
            return False
        if self.sequence_semantics == "binance_update_id":
            return sequence_id is not None and sequence_id.isdigit()
        if self.sequence_semantics == "bybit_update_id_cross_sequence":
            update_id = sequence_metadata.get("update_id")
            cross_sequence = sequence_metadata.get("cross_sequence")
            return (
                type(update_id) is int and update_id >= 0
                and type(cross_sequence) is int and cross_sequence >= 0
                and sequence_id == str(update_id)
            )
        if self.sequence_semantics == "okx_seq_id_prev_seq_id":
            seq_id = sequence_metadata.get("seq_id")
            prev_seq_id = sequence_metadata.get("prev_seq_id")
            action = sequence_metadata.get("action")
            return (
                type(seq_id) is int and seq_id >= 0
                and type(prev_seq_id) is int
                and (
                    action == "snapshot" and prev_seq_id == -1
                    or action == "update" and prev_seq_id >= 0
                )
                and sequence_id == str(seq_id)
            )
        if self.sequence_semantics == "coinbase_sequence_continuity":
            return sequence_id is None and sequence_metadata.get("sequence_valid") is True
        if self.sequence_semantics == "kraken_v2_crc32_checksum":
            return sequence_id is None and sequence_metadata.get("checksum_valid") is True
        return False

    def accepts_trades(
        self,
        *,
        provider_id: str,
        source_id: str,
        market_type: str,
        endpoint_id: str,
        upstream_roots: tuple[str, ...],
    ) -> bool:
        return (
            self.enabled
            and provider_id == self.provider_id
            and source_id == self.trade_source_id
            and market_type == self.market_type
            and endpoint_id in self.trade_endpoint_ids
            and upstream_roots == (self.upstream_root,)
        )


VENUE_QUALITY_POLICIES: dict[str, VenueQualityPolicy] = {
    "binance": VenueQualityPolicy(
        provider_id="binance",
        book_source_id="binance_spot_l2",
        trade_source_id="binance_spot_trades",
        upstream_root="exchange:binance",
        market_type="spot",
        book_endpoint_id="binance_spot_ws_diff_depth+rest_depth_snapshot",
        trade_endpoint_ids=("binance_spot_ws_aggtrade", "binance_spot_rest_aggtrades"),
        sequence_semantics="binance_update_id",
    ),
    "bybit_spot": VenueQualityPolicy(
        provider_id="bybit_spot",
        book_source_id="bybit_spot_l2",
        trade_source_id="bybit_spot_trades",
        upstream_root="exchange:bybit",
        market_type="spot",
        book_endpoint_id="bybit_v5_public_spot_ws",
        trade_endpoint_ids=("bybit_v5_public_spot_ws",),
        sequence_semantics="bybit_update_id_cross_sequence",
    ),
    "okx_spot": VenueQualityPolicy(
        provider_id="okx_spot",
        book_source_id="okx_spot_l2",
        trade_source_id="okx_spot_trades",
        upstream_root="exchange:okx",
        market_type="spot",
        book_endpoint_id="okx_spot_public_ws",
        trade_endpoint_ids=("okx_spot_public_ws",),
        sequence_semantics="okx_seq_id_prev_seq_id",
    ),
    # These transports need their source-specific integrity metadata connected
    # to the evidence payload before they can be considered for automatic failover.
    "coinbase_exchange": VenueQualityPolicy(
        provider_id="coinbase_exchange",
        book_source_id="coinbase_exchange_spot_l2",
        trade_source_id="coinbase_exchange_spot_trades",
        upstream_root="exchange:coinbase",
        market_type="spot",
        book_endpoint_id="coinbase_exchange_public_ws",
        trade_endpoint_ids=("coinbase_exchange_public_ws",),
        sequence_semantics="coinbase_sequence_continuity",
        enabled=False,
    ),
    "kraken_spot": VenueQualityPolicy(
        provider_id="kraken_spot",
        book_source_id="kraken_spot_l2",
        trade_source_id="kraken_spot_trades",
        upstream_root="exchange:kraken",
        market_type="spot",
        book_endpoint_id="kraken_spot_v2_public_ws",
        trade_endpoint_ids=("kraken_spot_v2_public_ws",),
        sequence_semantics="kraken_v2_crc32_checksum",
        enabled=False,
    ),
}


def get_venue_quality_policy(provider_id: str) -> VenueQualityPolicy | None:
    """Return policy only for a known provider; unknown providers fail closed."""
    return VENUE_QUALITY_POLICIES.get(provider_id)
