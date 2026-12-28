"""Fakes shared by tests. They stand in for models and databases, never for the code under test."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from hermi_rag.models import Chunk, RetrievalMode, RetrievedChunk, SearchFilters, SqlResult, Usage
from hermi_rag.ports import Completion, Message
from hermi_rag.sql.generate import build_database


@pytest.fixture(scope="session")
def retail_database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("shared") / "retail.duckdb"
    build_database(path)
    return path


class ScriptedLLM:
    """Returns prepared replies per task and records what it was asked."""

    provider = "scripted"
    model = "scripted"
    is_mock = True

    def __init__(self, **replies: list[str]) -> None:
        self.replies = {task: list(items) for task, items in replies.items()}
        self.calls: list[tuple[str, list[Message]]] = []

    async def complete(self, task: str, messages: Sequence[Message]) -> Completion:
        self.calls.append((task, list(messages)))
        return Completion(text=self.replies[task].pop(0), usage=Usage(input_tokens=10, output_tokens=2))


class FixedRetriever:
    def __init__(self, *texts: str) -> None:
        self.texts = texts

    async def retrieve(
        self, query: str, top_k: int, mode: RetrievalMode, filters: SearchFilters
    ) -> list[RetrievedChunk]:
        return [
            RetrievedChunk(
                chunk=Chunk(id=f"doc-{i}", doc_id="doc", title="Doc", section="Intro", text=text, position=i),
                rank=i + 1,
                score=1.0 / (i + 1),
                scores={"bm25": 1.0 / (i + 1)},
            )
            for i, text in enumerate(self.texts[:top_k])
        ]


class ScriptedSql:
    schema_prompt = "orders(order_id)"

    def __init__(self, *results: SqlResult) -> None:
        self.results = list(results)
        self.executed: list[str] = []

    async def execute(self, sql: str) -> SqlResult:
        self.executed.append(sql)
        return self.results.pop(0)


class EventLog:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    async def __call__(self, event: str, data: dict[str, Any]) -> None:
        self.events.append((event, data))

    @property
    def names(self) -> list[str]:
        return [name for name, _ in self.events]


@pytest.fixture
def scripted_llm() -> type[ScriptedLLM]:
    return ScriptedLLM


@pytest.fixture
def fixed_retriever() -> type[FixedRetriever]:
    return FixedRetriever


@pytest.fixture
def scripted_sql() -> type[ScriptedSql]:
    return ScriptedSql


@pytest.fixture
def event_log() -> EventLog:
    return EventLog()
