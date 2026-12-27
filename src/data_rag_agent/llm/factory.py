"""Build the configured LLM."""

from __future__ import annotations

import httpx

from ..config import Settings
from ..ports import LLM
from .http import ANTHROPIC_VERSION, AnthropicMessages, OpenAIChat
from .mock import MockLLM

OPENAI_URL = "https://api.openai.com/v1/"
ANTHROPIC_URL = "https://api.anthropic.com/v1/"


def build_llm(settings: Settings) -> LLM:
    if settings.llm_provider == "mock":
        return MockLLM()
    key = settings.llm_api_key.get_secret_value()
    if settings.llm_provider == "anthropic":
        headers = {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
        url = settings.llm_base_url or ANTHROPIC_URL
        return AnthropicMessages("anthropic", settings.llm_model, _client(settings, url, headers))
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    url = settings.llm_base_url or OPENAI_URL
    return OpenAIChat(settings.llm_provider, settings.llm_model, _client(settings, url, headers))


def _client(settings: Settings, url: str, headers: dict[str, str]) -> httpx.AsyncClient:
    base_url = url if url.endswith("/") else f"{url}/"
    return httpx.AsyncClient(base_url=base_url, headers=headers, timeout=settings.llm_timeout_s)
