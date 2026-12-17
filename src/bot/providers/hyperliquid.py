"""Read-only public Hyperliquid account-history adapter for copy-trading research."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx


_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


@dataclass(frozen=True, slots=True)
class HyperliquidFill:
    venue: str
    account: str
    event_id: str
    timestamp: datetime
    symbol: str
    side: str
    direction: str
    quantity: Decimal
    price: Decimal
    closed_pnl: Decimal
    fee: Decimal | None
    fee_token: str | None
    transaction_hash: str | None
    source: str = "hyperliquid_info_user_fills"
    trust_tier: str = "A"
    ranking_eligible: bool = False


class HyperliquidPublicDataClient:
    """Fetch public account fills and portfolio observations; never signs or submits orders.

    Fill history is capped by the upstream API (2,000 per response and 10,000 most
    recent fills for time-range queries). This adapter therefore does not claim a
    complete lifetime record and never marks an account ranking-eligible by itself.
    """

    BASE_URL = "https://api.hyperliquid.xyz"
    MAX_FILLS = 2000

    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout_seconds: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    @staticmethod
    def validate_address(address: str) -> str:
        if not isinstance(address, str) or not _ADDRESS_RE.fullmatch(address):
            raise ValueError("A 0x-prefixed 40-hex-character account address is required")
        return address.lower()

    async def _post_info(self, payload: dict[str, Any]) -> Any:
        if self._client is not None:
            response = await self._client.post(f"{self.base_url}/info", json=payload)
            response.raise_for_status()
            return response.json()
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(f"{self.base_url}/info", json=payload)
            response.raise_for_status()
            return response.json()

    async def get_user_fills(self, address: str) -> list[HyperliquidFill]:
        account = self.validate_address(address)
        raw = await self._post_info({
            "type": "userFills",
            "user": account,
            "aggregateByTime": False,
        })
        if not isinstance(raw, list) or len(raw) > self.MAX_FILLS:
            raise ValueError("Unexpected Hyperliquid fills response")
        fills: list[HyperliquidFill] = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("Malformed Hyperliquid fill")
            try:
                timestamp_ms = int(item["time"])
                quantity = Decimal(str(item["sz"]))
                price = Decimal(str(item["px"]))
                closed_pnl = Decimal(str(item.get("closedPnl", "0")))
                fee = Decimal(str(item["fee"])) if item.get("fee") is not None else None
            except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                raise ValueError("Malformed numeric field in Hyperliquid fill") from exc
            if timestamp_ms <= 0 or quantity <= 0 or price <= 0:
                raise ValueError("Hyperliquid fill has invalid timestamp, size, or price")
            tid = item.get("tid")
            event_id = str(tid if tid is not None else f'{item.get("hash", "")}:{item.get("oid", "")}:{timestamp_ms}')
            if event_id in {":", ""}:
                raise ValueError("Hyperliquid fill has no stable event identifier")
            side_raw = str(item.get("side", "")).upper()
            if side_raw not in {"B", "A"}:
                raise ValueError("Unknown Hyperliquid fill side")
            fills.append(HyperliquidFill(
                venue="hyperliquid",
                account=account,
                event_id=event_id,
                timestamp=datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC),
                symbol=str(item.get("coin", "")),
                side="buy" if side_raw == "B" else "sell",
                direction=str(item.get("dir", "")),
                quantity=quantity,
                price=price,
                closed_pnl=closed_pnl,
                fee=fee,
                fee_token=str(item["feeToken"]) if item.get("feeToken") else None,
                transaction_hash=str(item["hash"]) if item.get("hash") else None,
            ))
        return sorted(fills, key=lambda fill: (fill.timestamp, fill.event_id))

    async def get_user_portfolio(self, address: str) -> dict[str, Any]:
        account = self.validate_address(address)
        raw = await self._post_info({"type": "portfolio", "user": account})
        if not isinstance(raw, list):
            raise ValueError("Unexpected Hyperliquid portfolio response")
        windows: dict[str, Any] = {}
        for row in raw:
            if not isinstance(row, list) or len(row) != 2 or not isinstance(row[1], dict):
                continue
            name, values = row
            windows[str(name)] = values
        return {
            "venue": "hyperliquid",
            "account": account,
            "source": "hyperliquid_info_portfolio",
            "observed_at": datetime.now(UTC),
            "windows": windows,
            "ranking_eligible": False,
            "completeness": "partial_until_transfers_funding_and_fill_history_are_reconciled",
        }
