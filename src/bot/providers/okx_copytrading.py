"""Read-only OKX public copy-trading leaderboard adapter."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx


@dataclass(frozen=True, slots=True)
class OKXLeadTrader:
    venue: str
    unique_code: str
    nickname: str
    aum: Decimal | None
    pnl_90d: Decimal | None
    pnl_ratio_90d: Decimal | None
    win_ratio: Decimal | None
    lead_days: int | None
    copy_trader_count: int | None
    instruments: tuple[str, ...]
    profile_image_url: str | None
    data_version: str | None
    observed_at: datetime
    trust_tier: str = "B"
    ranking_eligible: bool = False


@dataclass(frozen=True, slots=True)
class OKXLeaderboardPage:
    traders: tuple[OKXLeadTrader, ...]
    page: int
    total_pages: int
    data_version: str | None
    source: str = "okx_public_lead_traders"
    ranking_eligible: bool = False


class OKXCopyTradingPublicClient:
    """Fetch exchange-published lead trader ranks; never accesses user accounts.

    The EEA host is the default for EU-region accounts. A caller may override the
    host only when its OKX entity/account region requires a different API domain.
    Exchange leaderboard metrics are discovery inputs, not independently verified
    performance; all returned profiles remain ineligible for our verified ranking.
    """

    BASE_URL = "https://eea.okx.com"
    SORT_TYPES = {"overview", "pnl", "aum", "win_ratio", "pnl_ratio", "current_copy_trader_pnl"}
    INSTRUMENT_TYPES = {"SWAP", "SPOT"}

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
    def _decimal(value: Any) -> Decimal | None:
        if value in (None, ""):
            return None
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError("Malformed numeric value in OKX leaderboard") from exc
        if not number.is_finite():
            raise ValueError("Non-finite numeric value in OKX leaderboard")
        return number

    async def get_leaderboard(
        self,
        *,
        inst_type: str = "SWAP",
        sort_type: str = "overview",
        page: int = 1,
        limit: int = 10,
        min_lead_days: str | None = None,
    ) -> OKXLeaderboardPage:
        inst_type = inst_type.upper()
        if inst_type not in self.INSTRUMENT_TYPES:
            raise ValueError("inst_type must be SWAP or SPOT")
        if sort_type not in self.SORT_TYPES:
            raise ValueError("Unsupported OKX lead trader sort type")
        if page < 1 or not 1 <= limit <= 20:
            raise ValueError("page must be positive and limit must be between 1 and 20")
        if min_lead_days is not None and min_lead_days not in {"1", "2", "3", "4"}:
            raise ValueError("min_lead_days must be one of 1, 2, 3, or 4")
        params: dict[str, str] = {
            "instType": inst_type,
            "sortType": sort_type,
            "page": str(page),
            "limit": str(limit),
        }
        if min_lead_days is not None:
            params["minLeadDays"] = min_lead_days
        if self._client is not None:
            response = await self._client.get(
                f"{self.base_url}/api/v5/copytrading/public-lead-traders", params=params
            )
            response.raise_for_status()
            raw = response.json()
        else:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.get(
                    f"{self.base_url}/api/v5/copytrading/public-lead-traders", params=params
                )
                response.raise_for_status()
                raw = response.json()
        if not isinstance(raw, dict) or raw.get("code") != "0":
            raise ValueError("OKX public leaderboard returned an unsuccessful response")
        data = raw.get("data")
        if not isinstance(data, list) or not data or not isinstance(data[0], dict):
            raise ValueError("Unexpected OKX public leaderboard response")
        container = data[0]
        ranks = container.get("ranks", [])
        if not isinstance(ranks, list):
            raise ValueError("Malformed OKX leaderboard ranks")
        data_version = str(container["dataVer"]) if container.get("dataVer") else None
        observed_at = datetime.now(UTC)
        traders: list[OKXLeadTrader] = []
        for row in ranks:
            if not isinstance(row, dict) or not row.get("uniqueCode"):
                raise ValueError("OKX leaderboard row is missing uniqueCode")
            instruments = row.get("traderInsts") or []
            if not isinstance(instruments, list):
                raise ValueError("Malformed OKX trader instrument list")
            lead_days_raw = row.get("leadDays")
            copy_count_raw = row.get("copyTraderNum")
            traders.append(OKXLeadTrader(
                venue="okx",
                unique_code=str(row["uniqueCode"]),
                nickname=str(row.get("nickName") or "Anonymous trader"),
                aum=self._decimal(row.get("aum")),
                pnl_90d=self._decimal(row.get("pnl")),
                pnl_ratio_90d=self._decimal(row.get("pnlRatio")),
                win_ratio=self._decimal(row.get("winRatio")),
                lead_days=int(lead_days_raw) if lead_days_raw not in (None, "") else None,
                copy_trader_count=int(copy_count_raw) if copy_count_raw not in (None, "") else None,
                instruments=tuple(str(item) for item in instruments),
                profile_image_url=str(row["portLink"]) if row.get("portLink") else None,
                data_version=data_version,
                observed_at=observed_at,
            ))
        return OKXLeaderboardPage(
            traders=tuple(traders),
            page=page,
            total_pages=int(container.get("totalPage", "1")),
            data_version=data_version,
        )
