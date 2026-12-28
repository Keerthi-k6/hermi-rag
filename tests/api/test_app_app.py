"""The HTTP API over the real graph with scripted components."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from hermi_rag.config import Settings
from hermi_rag.models import RetrievalMode, SqlResult

pytestmark = pytest.mark.app

FACT = "Raft elects one leader per term."
ROWS = SqlResult(sql="SELECT 42", columns=["n"], rows=[[42]], row_count=1)


@pytest.fixture
def make_client(tmp_path: Path, scripted_llm: Any, fixed_retriever: Any, scripted_sql: Any) -> Any:
    from fastapi.testclient import TestClient

    from hermi_rag.agent.graph import Agent
    from hermi_rag.agent.nodes import Nodes
    from hermi_rag.api.app import create_app
    from hermi_rag.bootstrap import Components

    def make(options: dict[str, Any] | None = None, **replies: list[str]) -> Any:
        llm, retriever, sql = scripted_llm(**replies), fixed_retriever(FACT), scripted_sql(ROWS)

        async def build(_: Settings) -> Components:
            return Components(Agent(Nodes(llm, retriever, sql)), llm, retriever, sql, [RetrievalMode.HYBRID])

        settings = Settings(
            _env_file=None,
            trace_path=tmp_path / "traces.jsonl",
            report_path=tmp_path / "report.json",
            static_dir=tmp_path / "none",
            **(options or {}),
        )
        return TestClient(create_app(settings, build), base_url="http://localhost")

    return make


DOCS = {"route": ['{"route": "docs"}'], "synthesize": ["Raft elects one leader per term [D1]."]}


def test_chat_returns_a_cited_answer_and_writes_a_trace(make_client: Any, tmp_path: Path) -> None:
    with make_client(**DOCS) as client:
        body = client.post("/api/chat", json={"question": "Raft?"}).json()
    assert body["citations"][0]["marker"] == "D1"
    trace = json.loads((tmp_path / "traces.jsonl").read_text())
    assert trace["trace_id"] == body["trace_id"]


def test_stream_event_order(make_client: Any) -> None:
    with (
        make_client(**DOCS) as client,
        client.stream("POST", "/api/chat/stream", json={"question": "Raft?"}) as response,
    ):
        assert response.headers["content-type"].startswith("text/event-stream")
        names = [line.removeprefix("event: ") for line in response.iter_lines() if line.startswith("event: ")]
    assert list(dict.fromkeys(n for n in names if n != "trace")) == [
        "route",
        "retrieval",
        "token",
        "final",
        "done",
    ]


def test_stream_reports_a_failure(make_client: Any) -> None:
    with make_client(route=[]) as client:
        body = client.post("/api/chat/stream", json={"question": "Raft?"}).text
    assert body.index("event: error") < body.index("event: done")
    assert "Traceback" not in body


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"question": ""},
        {"question": "x" * 2001},
        {"question": "x", "top_k": 99},
        {"question": "x", "mode": "?"},
    ],
)
def test_invalid_requests_are_rejected(make_client: Any, body: dict[str, Any]) -> None:
    with make_client() as client:
        assert client.post("/api/chat", json=body).status_code == 422


def test_disabled_mode_is_rejected(make_client: Any) -> None:
    with make_client() as client:
        response = client.post("/api/chat", json={"question": "x", "mode": "hybrid_rerank"})
    assert response.status_code == 422


def test_evals_is_404_until_a_report_exists(make_client: Any, tmp_path: Path) -> None:
    with make_client() as client:
        assert client.get("/api/evals").status_code == 404
        (tmp_path / "report.json").write_text('{"generated_at": "now"}')
        assert client.get("/api/evals").json() == {"generated_at": "now"}


def test_health_names_the_provider(make_client: Any) -> None:
    with make_client() as client:
        assert client.get("/api/health").json()["is_mock"] is True


def test_unknown_hosts_are_rejected(make_client: Any) -> None:
    with make_client(**DOCS) as client:
        response = client.post("/api/chat", json={"question": "x"}, headers={"Host": "evil.example"})
    assert response.status_code == 400


def test_large_and_unsized_bodies_are_rejected(make_client: Any) -> None:
    with make_client() as client:
        assert client.post("/api/chat", content=b"x" * 70_000).status_code == 413
        assert client.post("/api/chat", content=iter([b"{}"])).status_code == 413
        long_tag = {"question": "x", "filters": {"tags": ["x" * 101]}}
        assert client.post("/api/chat", json=long_tag).status_code == 422


def test_responses_carry_security_headers(make_client: Any) -> None:
    with make_client() as client:
        headers = client.get("/api/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in headers["content-security-policy"]


def test_failed_requests_leave_a_trace(make_client: Any, tmp_path: Path) -> None:
    with make_client(route=[]) as client:
        client.post("/api/chat/stream", json={"question": "Raft?"})
    assert json.loads((tmp_path / "traces.jsonl").read_text())["error"] == "IndexError"


KEY = "test-key-0123456789"


def test_api_keys_protect_everything_but_health(make_client: Any) -> None:
    with make_client({"api_keys": [KEY]}, **DOCS) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/metrics").status_code == 401
        denied = client.post(
            "/api/chat", json={"question": "Raft?"}, headers={"Authorization": "Bearer nope"}
        )
        assert denied.status_code == 401
        assert denied.headers["www-authenticate"].startswith("Basic")
        bearer = {"Authorization": f"Bearer {KEY}"}
        assert client.post("/api/chat", json={"question": "Raft?"}, headers=bearer).status_code == 200
        assert client.get("/metrics", auth=("anyone", KEY)).status_code == 200


def test_rate_limit_answers_429_with_retry_after(make_client: Any) -> None:
    replies = {name: texts * 2 for name, texts in DOCS.items()}
    with make_client({"rate_limit_per_minute": 1, "rate_limit_burst": 2}, **replies) as client:
        codes = [client.post("/api/chat", json={"question": "Raft?"}) for _ in range(3)]
    assert [r.status_code for r in codes] == [200, 200, 429]
    assert int(codes[2].headers["retry-after"]) > 0


def test_metrics_count_answers(make_client: Any) -> None:
    with make_client(**DOCS) as client:
        client.post("/api/chat", json={"question": "Raft?"})
        text = client.get("/metrics").text
    assert 'hermi_requests_total{outcome="answered"}' in text
    assert 'hermi_step_seconds_count{step="guardrail"}' in text


def test_a_run_over_the_deadline_is_a_504(make_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hermi_rag.agent.nodes import Nodes

    async def hang(*_: Any) -> Any:
        await asyncio.sleep(60)

    monkeypatch.setattr(Nodes, "_ask", hang)
    with make_client({"request_timeout_s": 0.05}) as client:
        assert client.post("/api/chat", json={"question": "Raft?"}).status_code == 504


def test_a_failed_model_provider_is_a_502(make_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hermi_rag.agent.nodes import Nodes
    from hermi_rag.llm.http import LLMError

    async def fail(*_: Any) -> Any:
        raise LLMError("provider is unavailable at internal-host")

    monkeypatch.setattr(Nodes, "_ask", fail)
    with make_client() as client:
        response = client.post("/api/chat", json={"question": "Raft?"})
    assert response.status_code == 502
    assert "internal-host" not in response.text


def test_readiness_follows_the_index(make_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hermi_rag.bootstrap import Components

    async def broken(_: Any) -> None:
        raise RuntimeError

    with make_client() as client:
        assert client.get("/api/ready").status_code == 200
        monkeypatch.setattr(Components, "check", broken)
        assert client.get("/api/ready").status_code == 503
