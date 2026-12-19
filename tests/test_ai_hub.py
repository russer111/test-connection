from __future__ import annotations

from datetime import UTC, datetime

import pytest

from bot.ai_hub import (
    AIHubRequest,
    AIHubService,
    AccessDenied,
    AssistantId,
    Capability,
    InMemoryUsageLedger,
    MockAIProvider,
    PlanEntitlement,
    PlanTier,
    ProviderContractError,
    ProviderResponse,
    UsageLimitExceeded,
    assert_capability_allowed,
)


def entitlement(*, assistants=None, daily_limit=3, max_output_tokens=64):
    return PlanEntitlement(
        assistants=frozenset(assistants or {AssistantId.CRYPTO_TUTOR}),
        daily_request_limit=daily_limit,
        max_output_tokens=max_output_tokens,
    )


def service(*, provider=None, daily_limit=3, max_output_tokens=64):
    ledger = InMemoryUsageLedger()
    instance = AIHubService(
        provider=provider or MockAIProvider(),
        usage_ledger=ledger,
        entitlements={
            PlanTier.FREE: entitlement(
                daily_limit=daily_limit, max_output_tokens=max_output_tokens
            )
        },
    )
    return instance, ledger


@pytest.mark.asyncio
async def test_mock_provider_returns_without_external_provider_and_records_usage():
    hub, ledger = service()
    response = await hub.respond(
        principal_id="customer-1",
        plan=PlanTier.FREE,
        request=AIHubRequest("req-1", AssistantId.CRYPTO_TUTOR, "What is Bitcoin?"),
    )
    assert response.model == "mock-no-network"
    assert "Mock AI Hub response" in response.text
    assert response.notice == "Educational information only; not investment advice."
    usage = await ledger.snapshot(
        principal_id="customer-1", day=datetime.now(UTC).date()
    )
    assert usage.request_count == 1
    assert usage.total_tokens == response.input_tokens + response.output_tokens


@pytest.mark.asyncio
async def test_provider_receives_assistant_specific_safety_instructions():
    class CapturingProvider:
        def __init__(self):
            self.instructions = None

        async def generate(self, **kwargs):
            self.instructions = kwargs["instructions"]
            return ProviderResponse("Safe mock answer.", "capture", 2, 3)

    provider = CapturingProvider()
    hub, _ = service(provider=provider)
    await hub.respond(
        principal_id="customer-1",
        plan=PlanTier.FREE,
        request=AIHubRequest("req-policy", AssistantId.CRYPTO_TUTOR, "Explain Bitcoin."),
    )
    assert provider.instructions
    assert "never recommend buying, selling, leverage" in provider.instructions


@pytest.mark.asyncio
async def test_plan_cannot_access_unentitled_assistant():
    hub, _ = service()
    with pytest.raises(AccessDenied):
        await hub.respond(
            principal_id="customer-1",
            plan=PlanTier.FREE,
            request=AIHubRequest("req-1", AssistantId.MARKET_ANALYST, "Explain BTC."),
        )


@pytest.mark.asyncio
async def test_daily_request_limit_is_enforced():
    hub, _ = service(daily_limit=1)
    request = AIHubRequest("req-1", AssistantId.CRYPTO_TUTOR, "Explain BTC.")
    await hub.respond(principal_id="customer-1", plan=PlanTier.FREE, request=request)
    with pytest.raises(UsageLimitExceeded):
        await hub.respond(
            principal_id="customer-1",
            plan=PlanTier.FREE,
            request=AIHubRequest("req-2", AssistantId.CRYPTO_TUTOR, "Explain ETH."),
        )


@pytest.mark.asyncio
async def test_duplicate_request_id_is_rejected():
    hub, _ = service()
    request = AIHubRequest("req-1", AssistantId.CRYPTO_TUTOR, "Explain BTC.")
    await hub.respond(principal_id="customer-1", plan=PlanTier.FREE, request=request)
    with pytest.raises(UsageLimitExceeded):
        await hub.respond(principal_id="customer-1", plan=PlanTier.FREE, request=request)


@pytest.mark.asyncio
async def test_provider_failure_retains_reservation_and_idempotency_key():
    class FailingProvider:
        async def generate(self, **kwargs):
            raise RuntimeError("provider unavailable")

    hub, ledger = service(provider=FailingProvider(), daily_limit=1)
    request = AIHubRequest("req-1", AssistantId.CRYPTO_TUTOR, "Explain BTC.")
    with pytest.raises(RuntimeError):
        await hub.respond(principal_id="customer-1", plan=PlanTier.FREE, request=request)
    usage = await ledger.snapshot(
        principal_id="customer-1", day=datetime.now(UTC).date()
    )
    assert usage.request_count == 1
    with pytest.raises(UsageLimitExceeded):
        await hub.respond(principal_id="customer-1", plan=PlanTier.FREE, request=request)


@pytest.mark.asyncio
async def test_provider_cannot_exceed_output_token_entitlement():
    class OversizedProvider:
        async def generate(self, **kwargs):
            return ProviderResponse("too much", "fake", 1, 100)

    hub, ledger = service(provider=OversizedProvider(), max_output_tokens=8)
    with pytest.raises(ProviderContractError):
        await hub.respond(
            principal_id="customer-1",
            plan=PlanTier.FREE,
            request=AIHubRequest("req-1", AssistantId.CRYPTO_TUTOR, "Explain BTC."),
        )
    usage = await ledger.snapshot(
        principal_id="customer-1", day=datetime.now(UTC).date()
    )
    assert usage.request_count == 1


def test_assistants_have_no_trade_or_wallet_capabilities():
    for assistant_id in AssistantId:
        for forbidden in (
            Capability.TRADE_EXECUTION,
            Capability.WALLET_SIGNING,
            Capability.WITHDRAWAL,
            Capability.SECRET_READ,
        ):
            with pytest.raises(AccessDenied):
                assert_capability_allowed(assistant_id, forbidden)


def test_market_assistant_can_only_read_explicitly_allowed_market_data():
    assert_capability_allowed(AssistantId.MARKET_ANALYST, Capability.MARKET_DATA_READ)
    with pytest.raises(AccessDenied):
        assert_capability_allowed(
            AssistantId.MARKET_ANALYST, Capability.PORTFOLIO_SUMMARY_READ
        )


def test_entitlement_limits_must_be_positive():
    with pytest.raises(ValueError):
        PlanEntitlement(frozenset({AssistantId.CRYPTO_TUTOR}), 0, 64)
    with pytest.raises(ValueError):
        PlanEntitlement(frozenset({AssistantId.CRYPTO_TUTOR}), 1, 0)
