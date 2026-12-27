import json
from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from data_rag_agent.config import Settings
from data_rag_agent.llm.factory import build_llm
from data_rag_agent.llm.http import AnthropicMessages, LLMError, OpenAIChat
from data_rag_agent.ports import Message

MESSAGES = [Message(role="system", content="rules"), Message(role="user", content="hello there")]
OPENAI_REPLY = {
    "choices": [{"message": {"content": "hi"}}],
    "usage": {"prompt_tokens": 7, "completion_tokens": 2},
}


def client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://llm.test/v1/")


async def test_openai_request_and_usage() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=OPENAI_REPLY)

    result = await OpenAIChat("openai", "m", client(handler)).complete("route", MESSAGES)
    assert (result.text, result.usage.input_tokens, result.usage.output_tokens) == ("hi", 7, 2)
    assert str(seen[0].url) == "https://llm.test/v1/chat/completions"
    assert json.loads(seen[0].content)["messages"][0] == {"role": "system", "content": "rules"}


async def test_missing_usage_is_marked_estimated() -> None:
    reply = {"choices": [{"message": {"content": "hi"}}]}
    llm = OpenAIChat("openai_compatible", "m", client(lambda _: httpx.Response(200, json=reply)))
    assert (await llm.complete("route", MESSAGES)).usage.estimated


async def test_anthropic_moves_the_system_prompt_out_of_messages() -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        content = [{"type": "text", "text": "hi"}]
        return httpx.Response(
            200, json={"content": content, "usage": {"input_tokens": 3, "output_tokens": 1}}
        )

    result = await AnthropicMessages("anthropic", "m", client(handler)).complete("route", MESSAGES)
    assert result.text == "hi"
    assert seen[0]["system"] == "rules"
    assert seen[0]["messages"] == [{"role": "user", "content": "hello there"}]


async def test_transient_errors_are_retried() -> None:
    replies = [httpx.Response(429), httpx.Response(503), httpx.Response(200, json=OPENAI_REPLY)]
    llm = OpenAIChat("openai", "m", client(lambda _: replies.pop(0)), backoff_s=0)
    assert (await llm.complete("route", MESSAGES)).text == "hi"


async def test_retries_are_bounded() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500)

    with pytest.raises(LLMError, match="unavailable"):
        await OpenAIChat("openai", "m", client(handler), backoff_s=0).complete("route", MESSAGES)
    assert calls == 3


async def test_client_errors_fail_at_once_without_leaking_the_body() -> None:
    llm = OpenAIChat("openai", "m", client(lambda _: httpx.Response(401, text="bad key sk-secret")))
    with pytest.raises(LLMError) as caught:
        await llm.complete("route", MESSAGES)
    assert "sk-secret" not in str(caught.value)


async def test_unexpected_response_shape() -> None:
    llm = OpenAIChat("openai", "m", client(lambda _: httpx.Response(200, json={"choices": []})))
    with pytest.raises(LLMError, match="unexpected"):
        await llm.complete("route", MESSAGES)


def test_mock_is_the_default() -> None:
    assert build_llm(Settings(_env_file=None)).is_mock


def test_real_provider_needs_a_key() -> None:
    with pytest.raises(ValidationError, match="DRA_LLM_API_KEY"):
        Settings(_env_file=None, llm_provider="openai", llm_model="m")


def test_ollama_needs_no_key() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="openai_compatible",
        llm_model="m",
        llm_base_url="http://localhost:11434/v1",
    )
    assert not build_llm(settings).is_mock


def test_key_is_not_shown_in_settings_repr() -> None:
    settings = Settings(
        _env_file=None, llm_provider="openai", llm_model="m", llm_api_key=SecretStr("sk-hidden")
    )
    assert "sk-hidden" not in repr(settings)
