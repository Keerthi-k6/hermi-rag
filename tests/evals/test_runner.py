from pathlib import Path

from data_rag_agent.config import Settings
from data_rag_agent.evals.golden import SPLITS, load_golden
from data_rag_agent.evals.runner import lexical_retriever, score_retrieval
from data_rag_agent.models import RetrievalMode, SearchFilters


async def test_configured_chunk_size_reaches_the_retriever() -> None:
    small = lexical_retriever(Settings(_env_file=None, chunk_size=40, chunk_overlap=5))
    found = await small.retrieve("consistent hashing", 5, RetrievalMode.BM25, SearchFilters())
    assert max(len(item.chunk.text.split()) for item in found) <= 40


async def test_scores_cover_only_questions_with_relevant_docs() -> None:
    items = load_golden(Path("evals/golden"), SPLITS[0])
    scores = await score_retrieval(lexical_retriever(Settings(_env_file=None)), RetrievalMode.BM25, items)
    assert scores["n"] == sum(bool(item.relevant_docs) for item in items)
