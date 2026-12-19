"""OpenAI Responses API adapter for THOR AI Hub.

This adapter performs one bounded HTTP request per invocation. It never retries:
a timeout or transport failure can leave provider-side execution/billing uncertain.
"""
from __future__ import annotations

import math
from typing import Any

import httpx

from bot.ai_hub import (
    AIHubError,
    AssistantDefinition,
    ProviderContractError,
    ProviderResponse,
)


class OpenAIProviderError(AIHubError):
    """A provider request failed; response bodies are intentionally not exposed."""


class OpenAIResponsesProvider:
    """Minimal raw-HTTP adapter for the official OpenAI Responses API."""

    ENDPOINT = "https://api.openai.com/v1/responses"
    MAX_OUTPUT_TOKENS = 4096
    MAX_MESSAGE_CHARS = 8000
    MAX_INSTRUCTION_CHARS = 12000

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 20.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("An OpenAI API key is required")
        if not model or not model.strip() or len(model) > 128:
            raise ValueError("A valid OpenAI model name is required")
        if not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be a finite positive number")
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._timeout_seconds = timeout_seconds
        self._client = client

    async def generate(
        self,
        *,
        assistant: AssistantDefinition,
        message: str,
        instructions: str,
        max_output_tokens: int,
    ) -> ProviderResponse:
        if not isinstance(message, str) or not message.strip() or len(message) > self.MAX_MESSAGE_CHARS:
            raise ValueError("message must contain 1..8000 characters")
        if not isinstance(instructions, str) or not instructions.strip() or len(instructions) > self.MAX_INSTRUCTION_CHARS:
            raise ValueError("instructions must contain 1..12000 characters")
        if (
            type(max_output_tokens) is not int
            or not 1 <= max_output_tokens <= self.MAX_OUTPUT_TOKENS
        ):
            raise ValueError("max_output_tokens must be an integer from 1 to 4096")

        payload = {
            "model": self._model,
            "instructions": instructions,
            "input": message,
            "max_output_tokens": max_output_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        async def send(client: httpx.AsyncClient) -> httpx.Response:
            try:
                response = await client.post(
                    self.ENDPOINT,
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                return response
            except httpx.TimeoutException as exc:
                raise OpenAIProviderError("OpenAI request timed out; outcome may be uncertain") from exc
            except httpx.HTTPStatusError as exc:
                # Do not include provider response bodies: they may contain user data.
                raise OpenAIProviderError(
                    f"OpenAI returned HTTP {exc.response.status_code}; request was not retried"
                ) from exc
            except httpx.TransportError as exc:
                raise OpenAIProviderError(
                    "OpenAI transport failed; outcome may be uncertain and request was not retried"
                ) from exc

        if self._client is not None:
            response = await send(self._client)
        else:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await send(client)

        try:
            body: Any = response.json()
        except ValueError as exc:
            raise ProviderContractError("OpenAI returned invalid JSON") from exc
        if not isinstance(body, dict):
            raise ProviderContractError("OpenAI returned an unexpected response object")

        text_parts: list[str] = []
        output = body.get("output")
        if not isinstance(output, list):
            raise ProviderContractError("OpenAI response is missing output items")
        for item in output:
            if not isinstance(item, dict) or item.get("type") != "message":
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if (
                    isinstance(part, dict)
                    and part.get("type") == "output_text"
                    and isinstance(part.get("text"), str)
                ):
                    text_parts.append(part["text"])

        answer = "".join(text_parts).strip()
        usage = body.get("usage")
        if not isinstance(usage, dict):
            raise ProviderContractError("OpenAI response is missing usage metadata")
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        if (
            type(input_tokens) is not int
            or input_tokens < 0
            or type(output_tokens) is not int
            or output_tokens < 0
            or output_tokens > max_output_tokens
        ):
            raise ProviderContractError("OpenAI returned invalid token usage")
        if not answer:
            raise ProviderContractError("OpenAI response contained no output text")

        actual_model = body.get("model", self._model)
        if not isinstance(actual_model, str) or not actual_model.strip():
            raise ProviderContractError("OpenAI response contained an invalid model name")

        return ProviderResponse(
            text=answer,
            model=actual_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
