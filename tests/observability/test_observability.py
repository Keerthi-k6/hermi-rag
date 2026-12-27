import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from data_rag_agent.config import Settings
from data_rag_agent.models import Answer, Route, Usage
from data_rag_agent.observability.otel import configure_tracing, langfuse_target
from data_rag_agent.observability.recorder import Recorder, write_json
from data_rag_agent.observability.redact import MASK, redact


@pytest.mark.parametrize(
    "secret",
    [
        "sk-abcdefghijklmnop1234",
        "Bearer abcdef1234567890",
        "AKIAABCDEFGHIJKLMNOP",
        "ghp_abcdefghijklmnopqrstuvwxyz",
        "eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl",
        "password=hunter2",
        "postgres://user:hunter2@host/db",
    ],
)
def test_secret_values_are_removed(secret: str) -> None:
    cleaned = redact(f"before {secret} after")
    assert MASK in cleaned
    assert "hunter2" not in cleaned
    assert secret not in cleaned


def test_nested_keys_are_masked_and_token_counts_survive() -> None:
    value = {"api_key": "abc", "nested": [{"Authorization": "xyz"}], "input_tokens": 12}
    assert redact(value) == {"api_key": MASK, "nested": [{"Authorization": MASK}], "input_tokens": 12}


async def test_step_is_recorded_and_emitted(event_log: Any) -> None:
    recorder = Recorder(event_log)
    async with recorder.step("sql") as step:
        step.attributes = {"sql": "SELECT 1", "password": "x"}
    assert recorder.steps[0].attributes == {"sql": "SELECT 1", "password": MASK}
    assert event_log.names == ["trace"]


async def test_failed_step_keeps_the_type_but_not_the_message() -> None:
    recorder = Recorder()
    with pytest.raises(ValueError):
        async with recorder.step("sql"):
            raise ValueError("secret detail")
    assert recorder.steps[0].status == "error"
    assert recorder.steps[0].attributes == {"error": "ValueError"}


def test_usage_adds_up_and_stays_estimated() -> None:
    recorder = Recorder()
    recorder.add_usage(Usage(input_tokens=1, output_tokens=2, estimated=True))
    recorder.add_usage(Usage(input_tokens=3, output_tokens=4))
    assert recorder.usage == Usage(input_tokens=4, output_tokens=6, estimated=True)


async def test_json_trace_is_one_redacted_line_per_request(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "traces.jsonl"
    answer = Answer(text="t", route=Route.DOCS, trace_id="abc")
    await write_json(path, "my key is sk-abcdefghijklmnop1234", answer)
    await write_json(path, "second", answer)
    lines = path.read_text().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["trace_id"] == "abc"
    assert "sk-abc" not in lines[0]


def test_langfuse_target_uses_its_otlp_endpoint() -> None:
    settings = Settings(
        _env_file=None,
        langfuse_host="https://cloud.langfuse.com/",
        langfuse_project_id="p1",
        langfuse_secret_key=SecretStr("sk-lf-x"),
    )
    url, headers = langfuse_target(settings)
    assert url == "https://cloud.langfuse.com/api/public/otel/v1/traces"
    assert headers["Authorization"] == "Bearer sk-lf-x"
    assert headers["langfuse-project-id"] == "p1"


def test_no_exporter_without_a_destination() -> None:
    assert configure_tracing(Settings(_env_file=None)) is False
