from __future__ import annotations

import json

import httpx
import pytest

from bot.ai_hub import ASSISTANT_CATALOG, AssistantId, ProviderContractError
from bot.ai_hub_openai import OpenAIProviderError, OpenAIResponsesProvider


def provider(client: httpx.AsyncClient) -> OpenAIResponsesProvider:
    return OpenAIResponsesProvider(
        api_key="sk-test-not-real",
        model="gpt-test-model",
        timeout_seconds=2,
        client=client,
    )


def response_body(
    *,
    text: str = "A grounded test response.",
    input_tokens: int = 12,
    output_tokens: int = 7,
    model: str = "gpt-test-model",
):
    return {
        "id": "resp_test",
        "object": "response",
        "model": model,
        "output": [
            {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            }
        ],
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
    }


@pytest.mark.asyncio
async def test_responses_api_request_and_response_contract():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers.get("Authorization")
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json=response_body())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await provider(client).generate(
            assistant=ASSISTANT_CATALOG[AssistantId.CRYPTO_TUTOR],
            message="Explain Bitcoin.",
            instructions="Be accurate and cautious.",
            max_output_tokens=32,
        )

    assert captured["url"] == OpenAIResponsesProvider.ENDPOINT
    assert captured["authorization"] == "Bearer sk-test-not-real"
    assert captured["payload"] == {
        "model": "gpt-test-model",
        "instructions": "Be accurate and cautious.",
        "input": "Explain Bitcoin.",
        "max_output_tokens": 32,
    }
    assert result.text == "A grounded test response."
    assert result.model == "gpt-test-model"
    assert result.input_tokens == 12
    assert result.output_tokens == 7


@pytest.mark.asyncio
async def test_provider_http_error_is_sanitized_and_not_retried():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, json={"error": {"message": "sensitive provider detail"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(OpenAIProviderError) as error:
            await provider(client).generate(
                assistant=ASSISTANT_CATALOG[AssistantId.CRYPTO_TUTOR],
                message="Question",
                instructions="Instructions",
                max_output_tokens=32,
            )

    assert calls == 1
    assert "429" in str(error.value)
    assert "sensitive provider detail" not in str(error.value)


@pytest.mark.asyncio
async def test_transport_timeout_is_not_retried():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("simulated timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(OpenAIProviderError, match="timed out"):
            await provider(client).generate(
                assistant=ASSISTANT_CATALOG[AssistantId.CRYPTO_TUTOR],
                message="Question",
                instructions="Instructions",
                max_output_tokens=32,
            )

    assert calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"output": [], "usage": {"input_tokens": 1, "output_tokens": 1}},
        {
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "ok"}]}],
            "usage": {"input_tokens": -1, "output_tokens": 1},
        },
        {
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "ok"}]}],
            "usage": {"input_tokens": 1, "output_tokens": 100},
        },
        {
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "ok"}]}],
            "usage": {"input_tokens": True, "output_tokens": 1},
        },
    ],
)
async def test_malformed_or_out_of_contract_response_is_rejected(body):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderContractError):
            await provider(client).generate(
                assistant=ASSISTANT_CATALOG[AssistantId.CRYPTO_TUTOR],
                message="Question",
                instructions="Instructions",
                max_output_tokens=32,
            )


@pytest.mark.asyncio
async def test_empty_output_text_is_rejected():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=response_body(text="   "))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderContractError, match="no output text"):
            await provider(client).generate(
                assistant=ASSISTANT_CATALOG[AssistantId.CRYPTO_TUTOR],
                message="Question",
                instructions="Instructions",
                max_output_tokens=32,
            )


def test_provider_requires_key_model_and_positive_timeout():
    with pytest.raises(ValueError):
        OpenAIResponsesProvider(api_key="", model="gpt-test")
    with pytest.raises(ValueError):
        OpenAIResponsesProvider(api_key="key", model="")
    with pytest.raises(ValueError):
        OpenAIResponsesProvider(api_key="key", model="gpt-test", timeout_seconds=0)



@pytest.mark.asyncio
async def test_provider_rejects_input_and_output_limits_before_network_call():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=response_body())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        instance = provider(client)
        args = {
            "assistant": ASSISTANT_CATALOG[AssistantId.CRYPTO_TUTOR],
            "message": "Question",
            "instructions": "Instructions",
        }
        with pytest.raises(ValueError, match="max_output_tokens"):
            await instance.generate(**args, max_output_tokens=4097)
        with pytest.raises(ValueError, match="message"):
            await instance.generate(**{**args, "message": "x" * 8001}, max_output_tokens=32)
        with pytest.raises(ValueError, match="instructions"):
            await instance.generate(**{**args, "instructions": "x" * 12001}, max_output_tokens=32)

    assert calls == 0


def test_provider_rejects_non_finite_timeout():
    import math

    for timeout in (math.inf, math.nan, -math.inf):
        with pytest.raises(ValueError, match="finite positive"):
            OpenAIResponsesProvider(api_key="key", model="gpt-test", timeout_seconds=timeout)
