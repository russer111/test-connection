"""Read-only public Hyperliquid account-history adapter for copy-trading research."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx


_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


@dataclass(frozen=True, slots=True)
class HyperliquidLedgerUpdate:
    venue: str
    account: str
    event_id: str
    timestamp: datetime
    event_type: str
    delta: dict[str, Any]
    raw_payload: dict[str, Any]
    transaction_hash: str | None
    source: str
    trust_tier: str = "A"
    ranking_eligible: bool = False


@dataclass(frozen=True, slots=True)
class HyperliquidLedgerPage:
    events: tuple[HyperliquidLedgerUpdate, ...]
    start_time_ms: int
    end_time_ms: int
    possible_truncation: bool
    source: str




@dataclass(frozen=True, slots=True)
class HyperliquidLedgerHistory:
    events: tuple[HyperliquidLedgerUpdate, ...]
    start_time_ms: int
    end_time_ms: int
    pages_fetched: int
    complete: bool
    possible_truncation: bool
    source: str
    stop_reason: str | None = None
    account: str | None = None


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
    raw_payload: dict[str, Any]
    source: str = "hyperliquid_info_user_fills"
    trust_tier: str = "A"
    ranking_eligible: bool = False




@dataclass(frozen=True, slots=True)
class HyperliquidFillPage:
    fills: tuple[HyperliquidFill, ...]
    start_time_ms: int
    end_time_ms: int
    possible_truncation: bool
    source: str


@dataclass(frozen=True, slots=True)
class HyperliquidFillHistory:
    fills: tuple[HyperliquidFill, ...]
    start_time_ms: int
    end_time_ms: int
    pages_fetched: int
    pagination_complete: bool
    possible_truncation: bool
    api_history_limit: int
    history_cap_may_apply: bool
    estimated_request_weight: int
    request_weight_budget: int
    history_cap_reached: bool
    source: str
    stop_reason: str | None = None
    account: str | None = None




@dataclass(frozen=True, slots=True)
class HyperliquidPortfolioPoint:
    window: str
    metric: str
    timestamp: datetime
    value: Decimal
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class HyperliquidPortfolioWindow:
    name: str
    volume: Decimal | None
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class HyperliquidPortfolioHistory:
    account: str
    observed_at: datetime
    points: tuple[HyperliquidPortfolioPoint, ...]
    windows: tuple[HyperliquidPortfolioWindow, ...]
    source: str
    completeness: str
    ranking_eligible: bool = False




@dataclass(frozen=True, slots=True)
class HyperliquidSubAccount:
    address: str
    master: str
    name: str | None
    clearinghouse_state: dict[str, Any]
    spot_state: dict[str, Any]
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class HyperliquidAccountFamily:
    requested_account: str
    role: str
    master_account: str | None
    members: tuple[str, ...]
    subaccounts: tuple[HyperliquidSubAccount, ...]
    scope_verified: bool
    observed_at: datetime
    source: str
    completeness: str
    raw_role_payload: dict[str, Any]
    raw_subaccounts_payload: tuple[dict[str, Any], ...]




@dataclass(frozen=True, slots=True)
class HyperliquidUserVaultPosition:
    account: str
    vault_address: str
    equity: Decimal
    observed_at: datetime
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class HyperliquidUserVaultEquities:
    account: str
    positions: tuple[HyperliquidUserVaultPosition, ...]
    observed_at: datetime
    source: str
    completeness: str


@dataclass(frozen=True, slots=True)
class HyperliquidVaultFollower:
    user: str
    vault_equity: Decimal
    pnl: Decimal
    all_time_pnl: Decimal
    days_following: int
    vault_entry_time_ms: int
    lockup_until_ms: int
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class HyperliquidVaultDetails:
    vault_address: str
    leader: str
    name: str
    description: str
    user: str | None
    apr: Decimal | None
    leader_fraction: Decimal | None
    leader_commission: Decimal | None
    max_distributable: Decimal | None
    max_withdrawable: Decimal | None
    is_closed: bool | None
    allow_deposits: bool | None
    always_close_on_withdraw: bool | None
    follower_state: dict[str, Any] | None
    relationship: dict[str, Any] | None
    portfolio: tuple[dict[str, Any], ...]
    followers: tuple[HyperliquidVaultFollower, ...]
    observed_at: datetime
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class HyperliquidVaultDiscovery:
    account: str
    equities: HyperliquidUserVaultEquities
    details: tuple[HyperliquidVaultDetails, ...]
    details_complete: bool
    stop_reason: str | None
    observed_at: datetime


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

    @staticmethod
    def _parse_fill(account: str, item: Any, *, source: str) -> HyperliquidFill:
        if not isinstance(item, dict):
            raise ValueError("Malformed Hyperliquid fill")
        try:
            raw_timestamp = item["time"]
            if isinstance(raw_timestamp, bool):
                raise ValueError("boolean timestamp is invalid")
            if isinstance(raw_timestamp, int):
                timestamp_ms = raw_timestamp
            elif isinstance(raw_timestamp, str) and raw_timestamp.isdecimal():
                timestamp_ms = int(raw_timestamp)
            else:
                raise ValueError("timestamp must be an integer millisecond value")
            quantity = Decimal(str(item["sz"]))
            price = Decimal(str(item["px"]))
            closed_pnl = Decimal(str(item.get("closedPnl", "0")))
            fee = Decimal(str(item["fee"])) if item.get("fee") is not None else None
        except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
            raise ValueError("Malformed numeric field in Hyperliquid fill") from exc
        decimals = [quantity, price, closed_pnl] + ([fee] if fee is not None else [])
        if timestamp_ms <= 0 or any(not value.is_finite() for value in decimals):
            raise ValueError("Hyperliquid fill contains invalid or non-finite numeric values")
        if quantity <= 0 or price <= 0:
            raise ValueError("Hyperliquid fill has invalid timestamp, size, or price")

        tid = item.get("tid")
        if tid is not None:
            if isinstance(tid, bool) or not isinstance(tid, (int, str)) or not str(tid).strip():
                raise ValueError("Hyperliquid fill has invalid trade identifier")
            event_id = str(tid)
        else:
            canonical = json.dumps(item, sort_keys=True, separators=(",", ":"), default=str)
            event_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        side_raw = str(item.get("side", "")).upper()
        symbol = str(item.get("coin", "")).strip()
        if side_raw not in {"B", "A"}:
            raise ValueError("Unknown Hyperliquid fill side")
        if not symbol:
            raise ValueError("Hyperliquid fill has no symbol")
        try:
            occurred_at = datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)
        except (OverflowError, OSError, ValueError) as exc:
            raise ValueError("Hyperliquid fill timestamp is out of range") from exc
        return HyperliquidFill(
            venue="hyperliquid",
            account=account,
            event_id=event_id,
            timestamp=occurred_at,
            symbol=symbol,
            side="buy" if side_raw == "B" else "sell",
            direction=str(item.get("dir", "")),
            quantity=quantity,
            price=price,
            closed_pnl=closed_pnl,
            fee=fee,
            fee_token=str(item["feeToken"]) if item.get("feeToken") else None,
            transaction_hash=str(item["hash"]) if item.get("hash") else None,
            raw_payload=dict(item),
            source=source,
        )

    async def get_user_fills(self, address: str) -> list[HyperliquidFill]:
        account = self.validate_address(address)
        raw = await self._post_info({
            "type": "userFills",
            "user": account,
            "aggregateByTime": False,
        })
        if not isinstance(raw, list) or len(raw) > self.MAX_FILLS:
            raise ValueError("Unexpected Hyperliquid fills response")
        fills = [
            self._parse_fill(account, item, source="hyperliquid_info_user_fills")
            for item in raw
        ]
        return sorted(fills, key=lambda fill: (fill.timestamp, fill.event_id))

    async def _get_user_fills_by_time(
        self,
        address: str,
        *,
        start_time_ms: int,
        end_time_ms: int | None = None,
    ) -> HyperliquidFillPage:
        account = self.validate_address(address)
        start, end = self._validate_time_range(start_time_ms, end_time_ms)
        raw = await self._post_info({
            "type": "userFillsByTime",
            "user": account,
            "startTime": start,
            "endTime": end,
            "aggregateByTime": False,
        })
        if not isinstance(raw, list) or len(raw) > self.MAX_FILLS:
            raise ValueError("Unexpected Hyperliquid fills-by-time response")
        fills = tuple(sorted(
            (
                self._parse_fill(account, item, source="hyperliquid_info_user_fills_by_time")
                for item in raw
            ),
            key=lambda fill: (fill.timestamp, fill.event_id),
        ))
        for fill in fills:
            timestamp_ms = int(fill.timestamp.timestamp() * 1000)
            if timestamp_ms < start or timestamp_ms > end:
                raise ValueError("Hyperliquid fill falls outside requested time range")
        return HyperliquidFillPage(
            fills=fills,
            start_time_ms=start,
            end_time_ms=end,
            possible_truncation=(
                len(raw) >= 500
                or len({int(fill.timestamp.timestamp() * 1000) for fill in fills}) >= 500
            ),
            source="userFillsByTime",
        )

    async def get_user_fills_by_time(
        self,
        address: str,
        *,
        start_time_ms: int,
        end_time_ms: int | None = None,
    ) -> HyperliquidFillPage:
        """Fetch one inclusive time-range page; 2,000 rows may be truncated."""
        return await self._get_user_fills_by_time(
            address, start_time_ms=start_time_ms, end_time_ms=end_time_ms
        )

    async def get_user_fills_by_time_paginated(
        self,
        address: str,
        *,
        start_time_ms: int,
        end_time_ms: int | None = None,
        max_pages: int = 20,
    ) -> HyperliquidFillHistory:
        """Fetch at most the API's 10,000 most recent fills; never claim lifetime completeness."""
        account = self.validate_address(address)
        start, end = self._validate_time_range(start_time_ms, end_time_ms)
        if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= 20:
            raise ValueError("max_pages must be an integer between 1 and 20")

        cursor = start
        seen: dict[str, HyperliquidFill] = {}
        pages_fetched = 0
        pagination_complete = False
        request_weight = 0
        request_weight_budget = 1000
        stop_reason: str | None = "max_pages"
        for _ in range(max_pages):
            # Reserve the maximum documented per-page weight (20 base plus
            # 100 for 2,000 returned fills) before making another request.
            if request_weight + 120 > request_weight_budget:
                stop_reason = "request_weight_budget"
                break
            request_weight += 20
            try:
                page = await self._get_user_fills_by_time(
                    account, start_time_ms=cursor, end_time_ms=end
                )
            except httpx.HTTPError:
                stop_reason = "upstream_error"
                break
            pages_fetched += 1
            request_weight += (len(page.fills) + 19) // 20
            new_fills = 0
            for fill in page.fills:
                if fill.event_id not in seen:
                    seen[fill.event_id] = fill
                    new_fills += 1

            if len(seen) >= 10000:
                stop_reason = "api_history_cap"
                break
            if not page.possible_truncation:
                pagination_complete = True
                stop_reason = None
                break
            if new_fills == 0:
                stop_reason = "cursor_no_progress"
                break

            last_timestamp_ms = int(page.fills[-1].timestamp.timestamp() * 1000)
            if last_timestamp_ms > cursor:
                cursor = last_timestamp_ms
        else:
            stop_reason = "max_pages"

        fills = tuple(sorted(seen.values(), key=lambda fill: (fill.timestamp, fill.event_id)))
        history_cap_reached = stop_reason == "api_history_cap"
        return HyperliquidFillHistory(
            fills=fills,
            start_time_ms=start,
            end_time_ms=end,
            pages_fetched=pages_fetched,
            pagination_complete=pagination_complete,
            possible_truncation=not pagination_complete,
            api_history_limit=10000,
            history_cap_may_apply=True,
            history_cap_reached=history_cap_reached,
            estimated_request_weight=request_weight,
            request_weight_budget=request_weight_budget,
            source="userFillsByTime",
            stop_reason=stop_reason,
            account=account,
        )

    @staticmethod
    def _validate_time_range(start_time_ms: int, end_time_ms: int | None) -> tuple[int, int]:
        if isinstance(start_time_ms, bool) or not isinstance(start_time_ms, int) or start_time_ms <= 0:
            raise ValueError("start_time_ms must be a positive integer")
        end = int(datetime.now(UTC).timestamp() * 1000) if end_time_ms is None else end_time_ms
        if isinstance(end, bool) or not isinstance(end, int) or end < start_time_ms:
            raise ValueError("end_time_ms must be an integer not earlier than start_time_ms")
        return start_time_ms, end

    async def _get_ledger_updates(
        self,
        address: str,
        *,
        update_type: str,
        start_time_ms: int,
        end_time_ms: int | None = None,
    ) -> HyperliquidLedgerPage:
        account = self.validate_address(address)
        start, end = self._validate_time_range(start_time_ms, end_time_ms)
        if update_type not in {"userFunding", "userNonFundingLedgerUpdates"}:
            raise ValueError("Unsupported Hyperliquid ledger update type")
        raw = await self._post_info({
            "type": update_type,
            "user": account,
            "startTime": start,
            "endTime": end,
        })
        if not isinstance(raw, list) or len(raw) > 500:
            raise ValueError("Unexpected Hyperliquid ledger response")
        events: list[HyperliquidLedgerUpdate] = []
        for item in raw:
            if not isinstance(item, dict) or not isinstance(item.get("delta"), dict):
                raise ValueError("Malformed Hyperliquid ledger update")
            try:
                raw_timestamp = item["time"]
                if isinstance(raw_timestamp, bool):
                    raise ValueError("boolean timestamp is invalid")
                timestamp_ms = int(raw_timestamp)
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Hyperliquid ledger update has invalid timestamp") from exc
            if timestamp_ms < start or timestamp_ms > end:
                raise ValueError("Hyperliquid ledger update falls outside requested time range")
            delta = item["delta"]
            event_type = str(delta.get("type") or "unknown").strip()
            if update_type == "userFunding":
                if event_type != "funding" or "usdc" not in delta:
                    raise ValueError("Malformed Hyperliquid funding update")
                try:
                    amount = Decimal(str(delta["usdc"]))
                except (InvalidOperation, ValueError, TypeError) as exc:
                    raise ValueError("Malformed Hyperliquid funding amount") from exc
                if not amount.is_finite():
                    raise ValueError("Non-finite Hyperliquid funding amount")
            tx_hash = str(item["hash"]) if item.get("hash") else None
            # A transaction hash may contain more than one ledger delta.
            # Hash the complete event payload so distinct events in one tx do not collide.
            canonical = json.dumps(item, sort_keys=True, separators=(",", ":"), default=str)
            event_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            events.append(HyperliquidLedgerUpdate(
                venue="hyperliquid",
                account=account,
                event_id=event_id,
                timestamp=datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC),
                event_type=event_type,
                delta=dict(delta),
                raw_payload=dict(item),
                transaction_hash=tx_hash,
                source=(
                    "hyperliquid_info_user_funding"
                    if update_type == "userFunding"
                    else "hyperliquid_info_user_non_funding_ledger_updates"
                ),
            ))
        events.sort(key=lambda event: (event.timestamp, event.event_id))
        return HyperliquidLedgerPage(
            events=tuple(events),
            start_time_ms=start,
            end_time_ms=end,
            possible_truncation=len(raw) == 500,
            source=update_type,
        )

    async def get_user_funding_history(
        self,
        address: str,
        *,
        start_time_ms: int,
        end_time_ms: int | None = None,
    ) -> HyperliquidLedgerPage:
        """Fetch one bounded page of funding payments; 500 rows may be truncated."""
        return await self._get_ledger_updates(
            address,
            update_type="userFunding",
            start_time_ms=start_time_ms,
            end_time_ms=end_time_ms,
        )

    async def get_user_non_funding_ledger_updates(
        self,
        address: str,
        *,
        start_time_ms: int,
        end_time_ms: int | None = None,
    ) -> HyperliquidLedgerPage:
        """Fetch deposits, withdrawals and transfers in one bounded time range."""
        return await self._get_ledger_updates(
            address,
            update_type="userNonFundingLedgerUpdates",
            start_time_ms=start_time_ms,
            end_time_ms=end_time_ms,
        )



    async def _get_paginated_ledger_updates(
        self,
        address: str,
        *,
        update_type: str,
        start_time_ms: int,
        end_time_ms: int | None = None,
        max_pages: int = 20,
    ) -> HyperliquidLedgerHistory:
        account = self.validate_address(address)
        start, end = self._validate_time_range(start_time_ms, end_time_ms)
        if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= 20:
            raise ValueError("max_pages must be an integer between 1 and 20")
        if update_type not in {"userFunding", "userNonFundingLedgerUpdates"}:
            raise ValueError("Unsupported Hyperliquid ledger update type")

        cursor = start
        seen: dict[str, HyperliquidLedgerUpdate] = {}
        pages_fetched = 0
        complete = False
        stop_reason: str | None = "max_pages"
        for _ in range(max_pages):
            try:
                page = await self._get_ledger_updates(
                    account,
                    update_type=update_type,
                    start_time_ms=cursor,
                    end_time_ms=end,
                )
            except httpx.HTTPError:
                stop_reason = "upstream_error"
                break
            pages_fetched += 1
            new_events = 0
            for event in page.events:
                if event.event_id not in seen:
                    seen[event.event_id] = event
                    new_events += 1

            if not page.possible_truncation:
                complete = True
                stop_reason = None
                break
            if not page.events:
                stop_reason = "full_page_without_events"
                break
            if new_events == 0:
                stop_reason = "cursor_no_progress"
                break

            # The API's next startTime is the last returned timestamp and is
            # inclusive. Re-query that boundary and deduplicate by event ID.
            last_timestamp_ms = int(page.events[-1].timestamp.timestamp() * 1000)
            if last_timestamp_ms > cursor:
                cursor = last_timestamp_ms
            # If timestamps are equal, keep the same cursor. A bounded retry can
            # collect more events in that block; a repeated page is detected above.

        events = tuple(sorted(seen.values(), key=lambda event: (event.timestamp, event.event_id)))
        return HyperliquidLedgerHistory(
            events=events,
            start_time_ms=start,
            end_time_ms=end,
            pages_fetched=pages_fetched,
            complete=complete,
            possible_truncation=not complete,
            source=update_type,
            stop_reason=stop_reason,
            account=account,
        )

    async def get_user_funding_history_paginated(
        self,
        address: str,
        *,
        start_time_ms: int,
        end_time_ms: int | None = None,
        max_pages: int = 20,
    ) -> HyperliquidLedgerHistory:
        """Fetch a bounded, deduplicated funding history; never overstate completeness."""
        return await self._get_paginated_ledger_updates(
            address,
            update_type="userFunding",
            start_time_ms=start_time_ms,
            end_time_ms=end_time_ms,
            max_pages=max_pages,
        )

    async def get_user_non_funding_ledger_updates_paginated(
        self,
        address: str,
        *,
        start_time_ms: int,
        end_time_ms: int | None = None,
        max_pages: int = 20,
    ) -> HyperliquidLedgerHistory:
        """Fetch a bounded, deduplicated non-funding ledger history."""
        return await self._get_paginated_ledger_updates(
            address,
            update_type="userNonFundingLedgerUpdates",
            start_time_ms=start_time_ms,
            end_time_ms=end_time_ms,
            max_pages=max_pages,
        )

    def parse_user_portfolio_history(
        self, portfolio: dict[str, Any]
    ) -> HyperliquidPortfolioHistory:
        if not isinstance(portfolio, dict) or portfolio.get("venue") != "hyperliquid":
            raise ValueError("Malformed Hyperliquid portfolio envelope")
        account = self.validate_address(str(portfolio.get("account", "")))
        observed_at = portfolio.get("observed_at")
        if not isinstance(observed_at, datetime) or observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Hyperliquid portfolio observed_at must be timezone-aware")
        source = str(portfolio.get("source", "") or "").strip()
        windows_raw = portfolio.get("windows")
        if not source or len(source) > 100 or not isinstance(windows_raw, dict):
            raise ValueError("Hyperliquid portfolio source or windows are invalid")

        points: list[HyperliquidPortfolioPoint] = []
        windows: list[HyperliquidPortfolioWindow] = []
        for name, values in windows_raw.items():
            window_name = str(name).strip()
            if not window_name or len(window_name) > 30 or not isinstance(values, dict):
                raise ValueError("Hyperliquid portfolio window is malformed")
            volume_raw = values.get("vlm")
            volume: Decimal | None = None
            if volume_raw is not None:
                if isinstance(volume_raw, bool):
                    raise ValueError("Hyperliquid portfolio volume is invalid")
                try:
                    volume = Decimal(str(volume_raw))
                except (InvalidOperation, TypeError, ValueError) as exc:
                    raise ValueError("Hyperliquid portfolio volume is invalid") from exc
                if not volume.is_finite() or volume < 0:
                    raise ValueError("Hyperliquid portfolio volume must be finite and non-negative")

            for metric, field_name in (
                ("account_value", "accountValueHistory"),
                ("pnl", "pnlHistory"),
            ):
                rows = values.get(field_name, [])
                if not isinstance(rows, list):
                    raise ValueError(f"Hyperliquid {field_name} must be a list")
                seen_timestamps: set[int] = set()
                for row in rows:
                    if not isinstance(row, (list, tuple)) or len(row) != 2:
                        raise ValueError(f"Malformed Hyperliquid {field_name} point")
                    raw_timestamp, raw_value = row
                    if isinstance(raw_timestamp, bool):
                        raise ValueError("Hyperliquid portfolio timestamp cannot be boolean")
                    if isinstance(raw_timestamp, int):
                        timestamp_ms = raw_timestamp
                    elif isinstance(raw_timestamp, str) and raw_timestamp.isdecimal():
                        timestamp_ms = int(raw_timestamp)
                    else:
                        raise ValueError("Hyperliquid portfolio timestamp must be integer milliseconds")
                    if timestamp_ms <= 0 or timestamp_ms in seen_timestamps:
                        raise ValueError("Hyperliquid portfolio timestamp is invalid or duplicated")
                    seen_timestamps.add(timestamp_ms)
                    if isinstance(raw_value, bool):
                        raise ValueError("Hyperliquid portfolio value cannot be boolean")
                    try:
                        value = Decimal(str(raw_value))
                    except (InvalidOperation, TypeError, ValueError) as exc:
                        raise ValueError("Hyperliquid portfolio value is invalid") from exc
                    if not value.is_finite() or (metric == "account_value" and value < 0):
                        raise ValueError("Hyperliquid portfolio value is non-finite or out of range")
                    try:
                        timestamp = datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)
                    except (OverflowError, OSError, ValueError) as exc:
                        raise ValueError("Hyperliquid portfolio timestamp is out of range") from exc
                    points.append(HyperliquidPortfolioPoint(
                        window=window_name,
                        metric=metric,
                        timestamp=timestamp,
                        value=value,
                        raw_payload={"timestamp_ms": raw_timestamp, "value": raw_value},
                    ))
            windows.append(HyperliquidPortfolioWindow(
                name=window_name,
                volume=volume,
                raw_payload=dict(values),
            ))

        points.sort(key=lambda point: (point.window, point.metric, point.timestamp))
        windows.sort(key=lambda window: window.name)
        return HyperliquidPortfolioHistory(
            account=account,
            observed_at=observed_at.astimezone(UTC),
            points=tuple(points),
            windows=tuple(windows),
            source=source,
            completeness="partial_until_transfers_funding_fills_and_equity_are_reconciled",
            ranking_eligible=False,
        )

    async def get_user_portfolio_history(self, address: str) -> HyperliquidPortfolioHistory:
        portfolio = await self.get_user_portfolio(address)
        return self.parse_user_portfolio_history(portfolio)

    async def get_user_role(self, address: str) -> dict[str, Any]:
        account = self.validate_address(address)
        raw = await self._post_info({"type": "userRole", "user": account})
        if not isinstance(raw, dict):
            raise ValueError("Malformed Hyperliquid userRole response")
        role = raw.get("role")
        if role not in {"missing", "user", "agent", "vault", "subAccount"}:
            raise ValueError("Unknown Hyperliquid userRole")
        return {"venue": "hyperliquid", "account": account, "role": role, "raw_payload": raw}

    async def get_user_subaccounts(self, address: str) -> tuple[HyperliquidSubAccount, ...]:
        account = self.validate_address(address)
        raw = await self._post_info({"type": "subAccounts", "user": account})
        if not isinstance(raw, list):
            raise ValueError("Malformed Hyperliquid subAccounts response")
        subaccounts: list[HyperliquidSubAccount] = []
        seen: set[str] = set()
        for row in raw:
            if not isinstance(row, dict):
                raise ValueError("Malformed Hyperliquid subaccount record")
            subaccount = self.validate_address(str(row.get("subAccountUser", "")))
            master = self.validate_address(str(row.get("master", "")))
            if master != account or subaccount == account or subaccount in seen:
                raise ValueError("Hyperliquid subaccount master or identity mismatch")
            seen.add(subaccount)
            name = row.get("name")
            if name is not None and (not isinstance(name, str) or len(name) > 100):
                raise ValueError("Hyperliquid subaccount name is invalid")
            clearinghouse = row.get("clearinghouseState", {})
            spot = row.get("spotState", {})
            if not isinstance(clearinghouse, dict) or not isinstance(spot, dict):
                raise ValueError("Hyperliquid subaccount state payload is invalid")
            subaccounts.append(HyperliquidSubAccount(
                address=subaccount,
                master=master,
                name=name,
                clearinghouse_state=clearinghouse,
                spot_state=spot,
                raw_payload=dict(row),
            ))
        return tuple(sorted(subaccounts, key=lambda item: item.address))

    async def get_user_account_family(self, address: str) -> HyperliquidAccountFamily:
        account = self.validate_address(address)
        role_response = await self.get_user_role(account)
        role = role_response["role"]
        if role != "user":
            return HyperliquidAccountFamily(
                requested_account=account,
                role=role,
                master_account=None,
                members=(account,),
                subaccounts=(),
                scope_verified=False,
                observed_at=datetime.now(UTC),
                source="userRole+subAccounts",
                completeness="account_role_does_not_confirm_master_scope",
                raw_role_payload=role_response["raw_payload"],
                raw_subaccounts_payload=(),
            )
        subaccounts = await self.get_user_subaccounts(account)
        raw_rows = tuple(item.raw_payload for item in subaccounts)
        return HyperliquidAccountFamily(
            requested_account=account,
            role=role,
            master_account=account,
            members=(account, *(item.address for item in subaccounts)),
            subaccounts=subaccounts,
            scope_verified=True,
            observed_at=datetime.now(UTC),
            source="userRole+subAccounts",
            completeness="master_and_all_reported_subaccounts_observed",
            raw_role_payload=role_response["raw_payload"],
            raw_subaccounts_payload=raw_rows,
        )

    @staticmethod
    def _parse_vault_decimal(raw: Any, field: str, *, non_negative: bool = False) -> Decimal | None:
        if raw is None:
            return None
        if isinstance(raw, bool):
            raise ValueError(f"Hyperliquid vault {field} cannot be boolean")
        try:
            value = Decimal(str(raw))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Hyperliquid vault {field} is invalid") from exc
        if not value.is_finite() or (non_negative and value < 0):
            raise ValueError(f"Hyperliquid vault {field} is non-finite or out of range")
        return value

    async def get_user_vault_equities(self, address: str) -> HyperliquidUserVaultEquities:
        account = self.validate_address(address)
        raw = await self._post_info({"type": "userVaultEquities", "user": account})
        if not isinstance(raw, list) or len(raw) > 10000:
            raise ValueError("Malformed or excessive Hyperliquid userVaultEquities response")
        observed_at = datetime.now(UTC)
        positions: list[HyperliquidUserVaultPosition] = []
        seen: set[str] = set()
        for row in raw:
            if not isinstance(row, dict):
                raise ValueError("Malformed Hyperliquid user vault equity record")
            vault_address = self.validate_address(str(row.get("vaultAddress", "")))
            if vault_address in seen:
                raise ValueError("Duplicate Hyperliquid user vault equity record")
            seen.add(vault_address)
            equity = self._parse_vault_decimal(row.get("equity"), "equity", non_negative=True)
            if equity is None:
                raise ValueError("Hyperliquid user vault equity is missing")
            positions.append(HyperliquidUserVaultPosition(
                account=account,
                vault_address=vault_address,
                equity=equity,
                observed_at=observed_at,
                raw_payload=dict(row),
            ))
        positions.sort(key=lambda item: item.vault_address)
        return HyperliquidUserVaultEquities(
            account=account,
            positions=tuple(positions),
            observed_at=observed_at,
            source="hyperliquid_info_user_vault_equities",
            completeness="point_in_time_equity_snapshot_not_historical_return",
        )

    async def get_vault_details(
        self, vault_address: str, *, user: str | None = None
    ) -> HyperliquidVaultDetails:
        vault = self.validate_address(vault_address)
        account = self.validate_address(user) if user is not None else None
        payload: dict[str, Any] = {"type": "vaultDetails", "vaultAddress": vault}
        if account is not None:
            payload["user"] = account
        raw = await self._post_info(payload)
        if not isinstance(raw, dict):
            raise ValueError("Malformed Hyperliquid vaultDetails response")
        returned_vault = self.validate_address(str(raw.get("vaultAddress", "")))
        leader = self.validate_address(str(raw.get("leader", "")))
        if returned_vault != vault:
            raise ValueError("Hyperliquid vaultDetails returned a different vault address")
        name = raw.get("name")
        description = raw.get("description", "")
        if not isinstance(name, str) or not name or len(name) > 200:
            raise ValueError("Hyperliquid vault name is invalid")
        if not isinstance(description, str) or len(description) > 5000:
            raise ValueError("Hyperliquid vault description is invalid")

        portfolio_raw = raw.get("portfolio", [])
        followers_raw = raw.get("followers", [])
        follower_state = raw.get("followerState")
        relationship = raw.get("relationship")
        if (
            not isinstance(portfolio_raw, list) or len(portfolio_raw) > 16
            or not isinstance(followers_raw, list) or len(followers_raw) > 10000
            or (follower_state is not None and not isinstance(follower_state, dict))
            or (relationship is not None and not isinstance(relationship, dict))
        ):
            raise ValueError("Hyperliquid vault portfolio, followers or relationship payload is invalid")

        portfolio: list[dict[str, Any]] = []
        for row in portfolio_raw:
            if not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str) or not isinstance(row[1], dict):
                raise ValueError("Malformed Hyperliquid vault portfolio window")
            portfolio.append({"window": row[0], "payload": dict(row[1])})

        followers: list[HyperliquidVaultFollower] = []
        seen_followers: set[str] = set()
        for row in followers_raw:
            if not isinstance(row, dict):
                raise ValueError("Malformed Hyperliquid vault follower record")
            follower = self.validate_address(str(row.get("user", "")))
            if follower in seen_followers:
                raise ValueError("Duplicate Hyperliquid vault follower")
            seen_followers.add(follower)
            days = row.get("daysFollowing")
            entry_time = row.get("vaultEntryTime")
            lockup = row.get("lockupUntil")
            for field, value in (("daysFollowing", days), ("vaultEntryTime", entry_time), ("lockupUntil", lockup)):
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError(f"Hyperliquid vault follower {field} is invalid")
            vault_equity = self._parse_vault_decimal(row.get("vaultEquity"), "follower vaultEquity", non_negative=True)
            pnl = self._parse_vault_decimal(row.get("pnl"), "follower pnl")
            all_time_pnl = self._parse_vault_decimal(row.get("allTimePnl"), "follower allTimePnl")
            if vault_equity is None or pnl is None or all_time_pnl is None:
                raise ValueError("Hyperliquid vault follower financial fields are incomplete")
            followers.append(HyperliquidVaultFollower(
                user=follower, vault_equity=vault_equity, pnl=pnl,
                all_time_pnl=all_time_pnl, days_following=days,
                vault_entry_time_ms=entry_time, lockup_until_ms=lockup,
                raw_payload=dict(row),
            ))

        def optional_bool(field: str) -> bool | None:
            value = raw.get(field)
            if value is not None and not isinstance(value, bool):
                raise ValueError(f"Hyperliquid vault {field} must be boolean")
            return value

        return HyperliquidVaultDetails(
            vault_address=vault,
            leader=leader,
            name=name,
            description=description,
            user=account,
            apr=self._parse_vault_decimal(raw.get("apr"), "apr"),
            leader_fraction=self._parse_vault_decimal(raw.get("leaderFraction"), "leaderFraction"),
            leader_commission=self._parse_vault_decimal(raw.get("leaderCommission"), "leaderCommission"),
            max_distributable=self._parse_vault_decimal(raw.get("maxDistributable"), "maxDistributable", non_negative=True),
            max_withdrawable=self._parse_vault_decimal(raw.get("maxWithdrawable"), "maxWithdrawable", non_negative=True),
            is_closed=optional_bool("isClosed"),
            allow_deposits=optional_bool("allowDeposits"),
            always_close_on_withdraw=optional_bool("alwaysCloseOnWithdraw"),
            follower_state=follower_state,
            relationship=relationship,
            portfolio=tuple(portfolio),
            followers=tuple(followers),
            observed_at=datetime.now(UTC),
            raw_payload=dict(raw),
        )

    async def get_user_vault_discovery(
        self, address: str, *, max_vault_details: int = 20
    ) -> HyperliquidVaultDiscovery:
        if isinstance(max_vault_details, bool) or not isinstance(max_vault_details, int) or not 1 <= max_vault_details <= 50:
            raise ValueError("max_vault_details must be between 1 and 50")
        equities = await self.get_user_vault_equities(address)
        details: list[HyperliquidVaultDetails] = []
        for position in equities.positions[:max_vault_details]:
            details.append(await self.get_vault_details(position.vault_address, user=equities.account))
        complete = len(equities.positions) <= max_vault_details
        return HyperliquidVaultDiscovery(
            account=equities.account,
            equities=equities,
            details=tuple(details),
            details_complete=complete,
            stop_reason=None if complete else "max_vault_details",
            observed_at=datetime.now(UTC),
        )

    async def get_user_portfolio(self, address: str) -> dict[str, Any]:
        account = self.validate_address(address)
        raw = await self._post_info({"type": "portfolio", "user": account})
        if not isinstance(raw, list):
            raise ValueError("Unexpected Hyperliquid portfolio response")
        windows: dict[str, Any] = {}
        for row in raw:
            if not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str) or not isinstance(row[1], dict):
                raise ValueError("Malformed Hyperliquid portfolio window")
            name, values = row
            name = name.strip()
            if not name or name in windows:
                raise ValueError("Hyperliquid portfolio contains an empty or duplicate window")
            windows[name] = values
        return {
            "venue": "hyperliquid",
            "account": account,
            "source": "hyperliquid_info_portfolio",
            "observed_at": datetime.now(UTC),
            "windows": windows,
            "ranking_eligible": False,
            "completeness": "partial_until_transfers_funding_and_fill_history_are_reconciled",
        }
