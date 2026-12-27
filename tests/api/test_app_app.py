"""The HTTP API over the real graph with scripted components."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from data_rag_agent.config import Settings
from data_rag_agent.models import RetrievalMode, SqlResult

pytestmark = pytest.mark.app

FACT = "Raft elects one leader per term."
ROWS = SqlResult(sql="SELECT 42", columns=["n"], rows=[[42]], row_count=1)


@pytest.fixture
def make_client(tmp_path: Path, scripted_llm: Any, fixed_retriever: Any, scripted_sql: Any) -> Any:
    from fastapi.testclient import TestClient

    from data_rag_agent.agent.graph import Agent
    from data_rag_agent.agent.nodes import Nodes
    from data_rag_agent.api.app import create_app
    from data_rag_agent.bootstrap import Components

    def make(**replies: list[str]) -> Any:
        llm, retriever, sql = scripted_llm(**replies), fixed_retriever(FACT), scripted_sql(ROWS)

        async def build(_: Settings) -> Components:
            return Components(Agent(Nodes(llm, retriever, sql)), llm, retriever, sql, [RetrievalMode.HYBRID])

        settings = Settings(
            _env_file=None,
            trace_path=tmp_path / "traces.jsonl",
            report_path=tmp_path / "report.json",
            static_dir=tmp_path / "none",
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
