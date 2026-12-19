"""Provider-neutral, fail-closed foundations for the THOR AI Hub.

This module is deliberately not wired into the public API. The caller must supply
an authenticated principal and an explicitly configured entitlement policy before
the service can be used. The in-memory ledger and mock provider are for tests only.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Protocol


class AssistantId(StrEnum):
    CRYPTO_TUTOR = "crypto_tutor"
    MARKET_ANALYST = "market_analyst"
    CLIENT_SUPPORT = "client_support"
    PORTFOLIO_RISK_EXPLAINER = "portfolio_risk_explainer"
    TECHNICAL_ASSISTANT = "technical_assistant"


class PlanTier(StrEnum):
    FREE = "free"
    PRO = "pro"
    PREMIUM = "premium"
    VIP = "vip"


class Capability(StrEnum):
    KNOWLEDGE_SEARCH = "knowledge.search"
    SUPPORT_ARTICLE_READ = "support.article.read"
    MARKET_DATA_READ = "market_data.read"
    PORTFOLIO_SUMMARY_READ = "portfolio.summary.read"
    TRADE_EXECUTION = "trade.execute"
    WALLET_SIGNING = "wallet.sign"
    WITHDRAWAL = "wallet.withdraw"
    SECRET_READ = "account.secret.read"


class AIHubError(Exception):
    """Base error for AI Hub request handling."""


class AccessDenied(AIHubError):
    """The principal or assistant is not entitled to perform this operation."""


class UsageLimitExceeded(AIHubError):
    """A configured usage limit has been reached."""


class ProviderContractError(AIHubError):
    """A provider returned usage or content outside the declared contract."""


@dataclass(frozen=True, slots=True)
class AssistantDefinition:
    assistant_id: AssistantId
    title: str
    description: str
    capabilities: frozenset[Capability]
    notice: str
    system_instructions: str


ASSISTANT_CATALOG: dict[AssistantId, AssistantDefinition] = {
    AssistantId.CRYPTO_TUTOR: AssistantDefinition(
        AssistantId.CRYPTO_TUTOR,
        "Crypto Tutor",
        "Beginner-friendly crypto education and terminology.",
        frozenset({Capability.KNOWLEDGE_SEARCH}),
        "Educational information only; not investment advice.",
        "Teach concepts clearly for beginners. Define jargon, distinguish facts from examples, explain uncertainty, and never recommend buying, selling, leverage, or a specific asset.",
    ),
    AssistantId.MARKET_ANALYST: AssistantDefinition(
        AssistantId.MARKET_ANALYST,
        "Market Analyst",
        "Explains validated market observations and their limitations.",
        frozenset({Capability.MARKET_DATA_READ, Capability.KNOWLEDGE_SEARCH}),
        "Market information may be delayed or incomplete; not investment advice.",
        "Explain only market observations and source data explicitly supplied by the application. State timestamps, missing data, and uncertainty. Do not invent prices, indicators, events, or citations; do not make trade recommendations.",
    ),
    AssistantId.CLIENT_SUPPORT: AssistantDefinition(
        AssistantId.CLIENT_SUPPORT,
        "Client Support",
        "Explains portal features and approved support documentation.",
        frozenset({Capability.SUPPORT_ARTICLE_READ}),
        "For account-specific or security matters, contact human support.",
        "Answer only from approved portal and support information supplied by the application. Never request passwords, private keys, seed phrases, one-time codes, or payment details. Escalate account-specific and security matters to human support.",
    ),
    AssistantId.PORTFOLIO_RISK_EXPLAINER: AssistantDefinition(
        AssistantId.PORTFOLIO_RISK_EXPLAINER,
        "Portfolio & Risk Explainer",
        "Explains risk concepts and, when authorized, read-only portfolio summaries.",
        frozenset({Capability.KNOWLEDGE_SEARCH, Capability.PORTFOLIO_SUMMARY_READ}),
        "General risk education only; no personalized investment recommendation.",
        "Explain general risk concepts and only summarize portfolio data explicitly authorized and supplied by the application. Do not assess suitability, recommend allocations, or instruct a user to buy or sell.",
    ),
    AssistantId.TECHNICAL_ASSISTANT: AssistantDefinition(
        AssistantId.TECHNICAL_ASSISTANT,
        "Technical Assistant",
        "Explains indicators, charts, APIs and portal functionality.",
        frozenset({Capability.KNOWLEDGE_SEARCH, Capability.MARKET_DATA_READ}),
        "Technical information only; market data can be incomplete or delayed.",
        "Explain technical concepts and portal functionality. Treat supplied data as potentially delayed or incomplete. Never invent API behavior, indicators, or results, and never provide execution instructions that place trades.",
    ),
}


@dataclass(frozen=True, slots=True)
class PlanEntitlement:
    """Runtime-configured limits; commercial quotas are intentionally not hard-coded."""

    assistants: frozenset[AssistantId]
    daily_request_limit: int
    max_output_tokens: int

    def __post_init__(self) -> None:
        if self.daily_request_limit < 1:
            raise ValueError("daily_request_limit must be positive")
        if self.max_output_tokens < 1:
            raise ValueError("max_output_tokens must be positive")


@dataclass(frozen=True, slots=True)
class AIHubRequest:
    request_id: str
    assistant_id: AssistantId
    message: str


@dataclass(frozen=True, slots=True)
class ProviderResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True, slots=True)
class UsageSnapshot:
    request_count: int
    total_tokens: int


@dataclass(frozen=True, slots=True)
class AIHubResponse:
    assistant_id: AssistantId
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    notice: str


class AIProvider(Protocol):
    async def generate(
        self,
        *,
        assistant: AssistantDefinition,
        message: str,
        instructions: str,
        max_output_tokens: int,
    ) -> ProviderResponse: ...


class UsageLedger(Protocol):
    async def reserve_request(
        self, *, principal_id: str, day: date, request_id: str, daily_limit: int
    ) -> bool: ...

    async def settle_request(
        self, *, principal_id: str, day: date, request_id: str, total_tokens: int
    ) -> None: ...

    async def release_request(
        self, *, principal_id: str, day: date, request_id: str
    ) -> None: ...


class InMemoryUsageLedger:
    """Atomic in-memory ledger for tests/local development; never use as production billing."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        # None = reserved, -1 = failed/uncertain, >= 0 = settled token count.
        self._requests: dict[tuple[str, date], dict[str, int | None]] = {}

    async def reserve_request(
        self, *, principal_id: str, day: date, request_id: str, daily_limit: int
    ) -> bool:
        key = (principal_id, day)
        async with self._lock:
            requests = self._requests.setdefault(key, {})
            if request_id in requests or len(requests) >= daily_limit:
                return False
            requests[request_id] = None
            return True

    async def settle_request(
        self, *, principal_id: str, day: date, request_id: str, total_tokens: int
    ) -> None:
        if total_tokens < 0:
            raise ValueError("total_tokens cannot be negative")
        async with self._lock:
            requests = self._requests.get((principal_id, day), {})
            if request_id not in requests:
                raise ValueError("usage request was not reserved")
            current = requests[request_id]
            if current == -1:
                raise ValueError("failed usage request cannot be settled")
            if current is not None:
                if current != total_tokens:
                    raise ValueError("usage request was settled with different token count")
                return
            requests[request_id] = total_tokens

    async def release_request(
        self, *, principal_id: str, day: date, request_id: str
    ) -> None:
        async with self._lock:
            requests = self._requests.get((principal_id, day))
            if requests is not None and request_id in requests and requests[request_id] is None:
                # Preserve quota and idempotency after uncertain provider outcomes.
                requests[request_id] = -1

    async def snapshot(self, *, principal_id: str, day: date) -> UsageSnapshot:
        async with self._lock:
            requests = self._requests.get((principal_id, day), {})
            settled = [value for value in requests.values() if value is not None and value >= 0]
            return UsageSnapshot(len(requests), sum(settled))


class MockAIProvider:
    """Deterministic provider for tests; makes no network or paid API calls."""

    async def generate(
        self,
        *,
        assistant: AssistantDefinition,
        message: str,
        instructions: str,
        max_output_tokens: int,
    ) -> ProviderResponse:
        del assistant, message, instructions
        words = "Mock AI Hub response. No external model was called.".split()
        text = " ".join(words[:max_output_tokens])
        return ProviderResponse(
            text=text,
            model="mock-no-network",
            input_tokens=0,
            output_tokens=len(text.split()),
        )


class AIHubService:
    """Small orchestration core; intentionally has no HTTP, DB or trading dependency."""

    def __init__(
        self,
        *,
        provider: AIProvider,
        usage_ledger: UsageLedger,
        entitlements: dict[PlanTier, PlanEntitlement],
    ) -> None:
        self._provider = provider
        self._usage_ledger = usage_ledger
        self._entitlements = dict(entitlements)

    async def respond(
        self, *, principal_id: str, plan: PlanTier, request: AIHubRequest
    ) -> AIHubResponse:
        principal = principal_id.strip()
        message = request.message.strip()
        if not principal:
            raise AccessDenied("An authenticated principal is required.")
        if not request.request_id.strip() or len(request.request_id) > 128:
            raise ValueError("request_id must contain 1..128 characters")
        if not message or len(message) > 8000:
            raise ValueError("message must contain 1..8000 characters")

        entitlement = self._entitlements.get(plan)
        if entitlement is None or request.assistant_id not in entitlement.assistants:
            raise AccessDenied("This assistant is not included in the current plan.")
        assistant = ASSISTANT_CATALOG[request.assistant_id]
        today = datetime.now(UTC).date()
        reserved = await self._usage_ledger.reserve_request(
            principal_id=principal,
            day=today,
            request_id=request.request_id,
            daily_limit=entitlement.daily_request_limit,
        )
        if not reserved:
            raise UsageLimitExceeded("Daily request limit reached or request ID reused.")

        try:
            result = await self._provider.generate(
                assistant=assistant,
                message=message,
                instructions=assistant.system_instructions,
                max_output_tokens=entitlement.max_output_tokens,
            )
            if (
                result.input_tokens < 0
                or result.output_tokens < 0
                or result.output_tokens > entitlement.max_output_tokens
                or not result.model.strip()
                or not result.text.strip()
            ):
                raise ProviderContractError("Provider response failed contract validation.")
            await self._usage_ledger.settle_request(
                principal_id=principal,
                day=today,
                request_id=request.request_id,
                total_tokens=result.input_tokens + result.output_tokens,
            )
        except Exception:
            await self._usage_ledger.release_request(
                principal_id=principal,
                day=today,
                request_id=request.request_id,
            )
            raise

        return AIHubResponse(
            assistant_id=request.assistant_id,
            text=result.text,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            notice=assistant.notice,
        )


def assert_capability_allowed(
    assistant_id: AssistantId, capability: Capability
) -> None:
    """Fail closed: only explicitly listed read-only capabilities are allowed."""
    definition = ASSISTANT_CATALOG[assistant_id]
    if capability not in definition.capabilities:
        raise AccessDenied(
            f"{assistant_id.value} is not permitted to use {capability.value}."
        )
