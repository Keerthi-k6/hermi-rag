"""LLM providers called over HTTP. Two endpoints do not justify two SDK dependencies."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any

import httpx

from ..models import Usage
from ..ports import Completion, Message

MAX_ATTEMPTS = 3
MAX_OUTPUT_TOKENS = 1024
ANTHROPIC_VERSION = "2023-06-01"


class LLMError(RuntimeError):
    """A provider call failed. The message is safe to show and never holds the response body."""


class _HttpLLM:
    is_mock = False

    def __init__(self, provider: str, model: str, client: httpx.AsyncClient, backoff_s: float = 0.5) -> None:
        self.provider = provider
        self.model = model
        self._client = client
        self._backoff_s = backoff_s

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        reason = "no attempt made"
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                await asyncio.sleep(self._backoff_s * 2 ** (attempt - 1))
            try:
                response = await self._client.post(path, json=body)
            except httpx.TransportError as exc:
                reason = type(exc).__name__
                continue
            if response.status_code == 429 or response.status_code >= 500:
                reason = f"HTTP {response.status_code}"
                continue
            if response.is_error:
                raise LLMError(f"{self.provider} rejected the request (HTTP {response.status_code})")
            data: dict[str, Any] = response.json()
            return data
        raise LLMError(f"{self.provider} is unavailable ({reason})")


class OpenAIChat(_HttpLLM):
    """OpenAI, and any server with a compatible /chat/completions endpoint such as Ollama."""

    async def complete(self, task: str, messages: Sequence[Message]) -> Completion:
        data = await self._post(
            "chat/completions",
            {"model": self.model, "messages": [m.model_dump() for m in messages]},
        )
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"{self.provider} returned an unexpected response") from exc
        usage = data.get("usage") or {}
        if "prompt_tokens" not in usage:
            return Completion(text=text, usage=estimate_usage(messages, text))
        return Completion(
            text=text,
            usage=Usage(input_tokens=usage["prompt_tokens"], output_tokens=usage.get("completion_tokens", 0)),
        )


class AnthropicMessages(_HttpLLM):
    async def complete(self, task: str, messages: Sequence[Message]) -> Completion:
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        data = await self._post(
            "messages",
            {
                "model": self.model,
                "max_tokens": MAX_OUTPUT_TOKENS,
                "system": system,
                "messages": [m.model_dump() for m in messages if m.role != "system"],
            },
        )
        try:
            text = "".join(block["text"] for block in data["content"] if block["type"] == "text")
            usage = Usage(
                input_tokens=data["usage"]["input_tokens"], output_tokens=data["usage"]["output_tokens"]
            )
        except (KeyError, TypeError) as exc:
            raise LLMError(f"{self.provider} returned an unexpected response") from exc
        return Completion(text=text, usage=usage)


def estimate_usage(messages: Sequence[Message], output: str) -> Usage:
    """About four characters per token, for providers that report nothing."""
    return Usage(
        input_tokens=sum(len(m.content) for m in messages) // 4,
        output_tokens=len(output) // 4,
        estimated=True,
    )
