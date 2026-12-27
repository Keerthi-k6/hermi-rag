from pathlib import Path

from data_rag_agent.config import Settings
from data_rag_agent.evals.golden import SPLITS, load_golden
from data_rag_agent.evals.runner import lexical_retriever, score_retrieval, sql_matches
from data_rag_agent.models import Answer, RetrievalMode, Route, SearchFilters, SqlResult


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
