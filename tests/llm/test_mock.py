import json

import pytest
import sqlglot

from data_rag_agent.agent.guardrails import grounding_problems
from data_rag_agent.agent.prompts import CANNOT_ANSWER, INSUFFICIENT, synthesis_messages
from data_rag_agent.llm.mock import MockLLM, route, synthesize
from data_rag_agent.llm.mock_sql import write_sql
from data_rag_agent.models import Chunk, RetrievedChunk, SqlResult

TEXT = (
    "A quorum write waits for a majority of replicas. This lets reads see the newest value after a failure."
)


def chunk(text: str = TEXT) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=Chunk(id="a-0", doc_id="a", title="Replication", section="Quorums", text=text, position=0),
        rank=1,
        score=1,
    )


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Why does a quorum need a majority of replicas?", "docs"),
        ("How many orders were placed online?", "sql"),
        ("What is an idempotent pipeline, and how many orders do we have per region?", "hybrid"),
        ("Who won the football match?", "refuse"),
    ],
)
def test_route(question: str, expected: str) -> None:
    assert json.loads(route(question))["route"] == expected


def test_answer_is_grounded_by_the_real_guardrail() -> None:
    prompt = synthesis_messages("How many replicas does a quorum write wait for?", [chunk()], None, [])
    answer = synthesize(prompt[-1].content)
    assert "[D1]" in answer
    assert grounding_problems(answer, {"D1": TEXT}, "") == []


def test_unrelated_source_gives_insufficient_evidence() -> None:
    prompt = synthesis_messages("What colour are bananas?", [chunk()], None, [])
    assert synthesize(prompt[-1].content) == INSUFFICIENT


def test_sql_rows_are_cited() -> None:
    result = SqlResult(sql="q", columns=["region", "order_count"], rows=[["North", 12]], row_count=1)
    prompt = synthesis_messages("orders by region", [], result, [])
    assert synthesize(prompt[-1].content) == "region: North, order count: 12 [S1]."


async def test_replies_are_deterministic() -> None:
    messages = synthesis_messages("What does a quorum write wait for?", [chunk()], None, [])
    llm = MockLLM()
    assert await llm.complete("synthesize", messages) == await llm.complete("synthesize", messages)


@pytest.mark.parametrize(
    ("question", "parts"),
    [
        (
            "Total revenue by category in 2024",
            ["SUM(oi.quantity", "GROUP BY p.category", "2024", "completed"],
        ),
        ("Top 3 products by revenue", ["GROUP BY p.product_name", "DESC", "LIMIT 3"]),
        ("How many cancelled orders were there?", ["COUNT(DISTINCT o.order_id)", "o.status = 'cancelled'"]),
        ("How many corporate customers do we have?", ["c.segment IN ('corporate')"]),
        ("Which region has the fewest customers?", ["GROUP BY c.region", "ASC", "LIMIT 1"]),
    ],
)
def test_sql_templates(question: str, parts: list[str]) -> None:
    sql = write_sql(question)
    sqlglot.parse_one(sql, dialect="duckdb")
    for part in parts:
        assert part in sql


def test_unknown_metric_cannot_be_answered() -> None:
    assert write_sql("What is the share price?") == CANNOT_ANSWER


def test_hard_wrapped_sentences_are_joined() -> None:
    text = "A quorum write waits for a majority\nof replicas before it reports success."
    prompt = synthesis_messages("How many replicas does a quorum write wait for?", [chunk(text)], None, [])
    assert synthesize(prompt[-1].content) == text.replace("\n", " ")[:-1] + " [D1]."
