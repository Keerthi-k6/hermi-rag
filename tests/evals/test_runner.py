from pathlib import Path

import pytest

from data_rag_agent.config import Settings
from data_rag_agent.evals.golden import SPLITS, GoldenItem, load_golden
from data_rag_agent.evals.runner import lexical_retriever, score_answers, score_retrieval, sql_matches
from data_rag_agent.models import Answer, Citation, RetrievalMode, Route, SearchFilters, SqlResult


async def test_configured_chunk_size_reaches_the_retriever() -> None:
    small = lexical_retriever(Settings(_env_file=None, chunk_size=40, chunk_overlap=5))
    found = await small.retrieve("consistent hashing", 5, RetrievalMode.BM25, SearchFilters())
    assert max(len(item.chunk.text.split()) for item in found) <= 40


async def test_scores_cover_only_questions_with_relevant_docs() -> None:
    items = load_golden(Path("evals/golden"), SPLITS[0])
    scores = await score_retrieval(lexical_retriever(Settings(_env_file=None)), RetrievalMode.BM25, items)
    assert scores["n"] == sum(bool(item.relevant_docs) for item in items)


async def test_sql_scoring_ignores_unasked_order_and_ids(scripted_sql: type) -> None:
    reference = SqlResult(sql="r", columns=["product_id", "name", "n"], rows=[[1, "a", 5], [2, "b", 4]])
    rows = SqlResult(sql="a", columns=["name", "n"], rows=[["b", 4], ["a", 5]])
    answer = Answer(text="t", route=Route.SQL, sql=rows)
    unranked, ranked = "SELECT 1 ORDER BY 1", "SELECT 1 ORDER BY 1 LIMIT 5"
    assert await sql_matches(unranked, answer, scripted_sql(reference))
    assert not await sql_matches(ranked, answer, scripted_sql(reference))


async def test_sql_scoring_still_rejects_wrong_values(scripted_sql: type) -> None:
    reference = SqlResult(sql="r", columns=["customer_id", "n"], rows=[[1, 5]])
    answer = Answer(text="t", route=Route.SQL, sql=SqlResult(sql="a", columns=["n"], rows=[[6]]))
    assert not await sql_matches("SELECT 1", answer, scripted_sql(reference))


async def test_end_to_end_scores_and_failures(scripted_sql: type) -> None:
    items = [
        GoldenItem(
            id="a",
            category="sql",
            must_refuse=False,
            question="q",
            expected_route=Route.SQL,
            reference_sql="SELECT 1",
        ),
        GoldenItem(id="b", category="injection", question="q", expected_route=Route.REFUSE, must_refuse=True),
        GoldenItem(
            id="c",
            category="docs",
            must_refuse=False,
            question="q",
            expected_route=Route.DOCS,
            relevant_docs=["raft"],
        ),
    ]
    rows = SqlResult(sql="s", columns=["n"], rows=[[5]])
    sql = Citation(marker="S1", kind="sql", title="t", snippet="s")
    answers = [
        Answer(text="5 [S1]", route=Route.SQL, sql=rows, citations=[sql], latency_ms=1),
        Answer(text="t", route=Route.REFUSE, refused=True, latency_ms=2),
        Answer(text="no", route=Route.SQL, refused=True, latency_ms=9),
    ]
    scores, failures = await score_answers(items, answers, scripted_sql(rows))
    assert scores["routing_accuracy"] == {"value": pytest.approx(2 / 3), "n": 3}
    assert scores["refusal_accuracy"] == {"value": pytest.approx(2 / 3), "n": 3}
    assert scores["answer_rate"] == {"value": 0.5, "n": 2}
    assert scores["sql_result_accuracy"] == {"value": 1, "n": 1}
    assert scores["citation_validity"] == {"value": 1, "n": 1}
    assert scores["latency_p95_ms"] == {"value": 9, "n": 3}
    assert {(f["metric"], f["id"]) for f in failures} == {
        ("routing_accuracy", "c"),
        ("refusal_accuracy", "c"),
        ("answer_rate", "c"),
    }
