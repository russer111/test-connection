from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.ai_hub import (
    AIHubRequest,
    AIHubService,
    AssistantId,
    PlanEntitlement,
    PlanTier,
    UsageLimitExceeded,
)
from bot.ai_hub_ledger import SQLAlchemyUsageLedger
from bot.ai_hub_openai import OpenAIProviderError, OpenAIResponsesProvider
from bot.storage import Base


@pytest.fixture
async def durable_ledger():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    yield SQLAlchemyUsageLedger(sessions)
    await engine.dispose()


def response_body():
    return {
        "id": "resp_integration",
        "object": "response",
        "model": "gpt-test-model",
        "output": [
            {
                "type": "message",
                "role": "assistant",
                "content": [
                    {"type": "output_text", "text": "Bitcoin is a decentralized protocol.", "annotations": []}
                ],
            }
        ],
        "usage": {"input_tokens": 15, "output_tokens": 8},
    }


def make_hub(ledger, provider):
    return AIHubService(
        provider=provider,
        usage_ledger=ledger,
        entitlements={
            PlanTier.FREE: PlanEntitlement(
                assistants=frozenset({AssistantId.CRYPTO_TUTOR}),
                daily_request_limit=2,
                max_output_tokens=64,
            )
        },
    )


@pytest.mark.asyncio
async def test_openai_adapter_integrates_with_orchestrator_and_durable_ledger(durable_ledger):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json=response_body())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAIResponsesProvider(
            api_key="sk-test-not-real",
            model="gpt-test-model",
            client=client,
        )
        hub = make_hub(durable_ledger, provider)
        result = await hub.respond(
            principal_id="tenant-integration",
            plan=PlanTier.FREE,
            request=AIHubRequest(
                "integration-success",
                AssistantId.CRYPTO_TUTOR,
                "Explain Bitcoin in one sentence.",
            ),
        )

    assert result.text == "Bitcoin is a decentralized protocol."
    assert result.model == "gpt-test-model"
    assert (result.input_tokens, result.output_tokens) == (15, 8)
    assert result.notice == "Educational information only; not investment advice."
    assert "never recommend buying, selling, leverage" in captured["payload"]["instructions"]
    assert captured["payload"]["max_output_tokens"] == 64

    usage = await durable_ledger.snapshot(
        principal_id="tenant-integration",
        day=datetime.now(UTC).date(),
    )
    assert (usage.request_count, usage.total_tokens) == (1, 23)


@pytest.mark.asyncio
async def test_openai_uncertain_failure_keeps_durable_quota_and_request_id(durable_ledger):
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, json={"error": {"message": "provider detail"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAIResponsesProvider(
            api_key="sk-test-not-real",
            model="gpt-test-model",
            client=client,
        )
        hub = make_hub(durable_ledger, provider)
        request = AIHubRequest(
            "integration-failure",
            AssistantId.CRYPTO_TUTOR,
            "Explain Bitcoin.",
        )
        with pytest.raises(OpenAIProviderError):
            await hub.respond(
                principal_id="tenant-integration",
                plan=PlanTier.FREE,
                request=request,
            )
        with pytest.raises(UsageLimitExceeded):
            await hub.respond(
                principal_id="tenant-integration",
                plan=PlanTier.FREE,
                request=request,
            )

    assert calls == 1
    usage = await durable_ledger.snapshot(
        principal_id="tenant-integration",
        day=datetime.now(UTC).date(),
    )
    assert (usage.request_count, usage.total_tokens) == (1, 0)
