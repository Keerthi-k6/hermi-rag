import asyncio
import threading
from collections.abc import Sequence

import pytest

from data_rag_agent.models import Chunk, RetrievalMode, SearchFilters
from data_rag_agent.ports import Embedder, Reranker, Retriever, VectorStore
from data_rag_agent.retrieval import (
    BM25Index,
    HybridRetriever,
    MemoryVectorStore,
    MissingComponentError,
    StaleIndexError,
    index_vectors,
)

NO_FILTERS = SearchFilters()


class FakeTopicEmbedder:
    """Counts words per topic, so synonyms land close together. Not a real model."""

    topics = (("kafka", "stream", "events"), ("spark", "batch", "shuffle"), ("sql", "join", "table"))

    @property
    def dimension(self) -> int:
        return len(self.topics)

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def _embed(self, text: str) -> list[float]:
        words = text.lower().split()
        return [float(sum(words.count(word) for word in topic)) for topic in self.topics]


class FakeLengthReranker:
    """Scores a text by its negative length and records what it was given. Not a real model."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        self.seen = list(texts)
        return [-float(len(text)) for text in texts]


def make_chunk(doc_id: str, text: str, tag: str) -> Chunk:
    return Chunk(id=f"{doc_id}:0", doc_id=doc_id, title="", section="", text=text, position=0, tags=(tag,))


CHUNKS = [
    make_chunk("kafka", "kafka stream retention settings explained at length", "streaming"),
    make_chunk("events", "events arrive late", "streaming"),
    make_chunk("spark", "spark shuffle retention", "batch"),
    make_chunk("sql", "join a table", "sql"),
]


async def build(chunks: Sequence[Chunk] = CHUNKS, **options: int) -> HybridRetriever:
    embedder, store = FakeTopicEmbedder(), MemoryVectorStore()
    await index_vectors(chunks, embedder, store)
    return HybridRetriever(
        chunks, BM25Index(chunks), embedder=embedder, store=store, reranker=FakeLengthReranker(), **options
    )


def test_implementations_satisfy_ports() -> None:
    retriever: Retriever = HybridRetriever([], BM25Index([]))
    store: VectorStore = MemoryVectorStore()
    embedder: Embedder = FakeTopicEmbedder()
    reranker: Reranker = FakeLengthReranker()
    assert all((retriever, store, embedder, reranker))


async def test_bm25_mode() -> None:
    results = await (await build()).retrieve("kafka retention", 5, RetrievalMode.BM25, NO_FILTERS)
    assert [r.chunk.doc_id for r in results] == ["kafka", "spark"]
    assert [r.rank for r in results] == [1, 2]
    assert all(r.scores == {"bm25": r.score} for r in results)


async def test_dense_mode_finds_a_synonym_bm25_misses() -> None:
    retriever = await build()
    results = await retriever.retrieve("kafka", 2, RetrievalMode.DENSE, NO_FILTERS)
    assert {r.chunk.doc_id for r in results} == {"kafka", "events"}
    assert all(r.scores == {"dense": r.score} for r in results)


async def test_hybrid_mode_fuses_both_rankings() -> None:
    results = await (await build()).retrieve("kafka retention", 4, RetrievalMode.HYBRID, NO_FILTERS)
    # BM25: kafka, spark. Dense: events and kafka tie at 1, then spark and sql tie at 0, each by id.
    expected = {"kafka": 1 / 61 + 1 / 62, "spark": 1 / 62 + 1 / 63, "events": 1 / 61, "sql": 1 / 64}
    assert [r.chunk.doc_id for r in results] == ["kafka", "spark", "events", "sql"]
    for result in results:
        assert result.score == result.scores["rrf"] == pytest.approx(expected[result.chunk.doc_id])
    assert set(results[0].scores) == {"bm25", "dense", "rrf"}
    assert set(results[2].scores) == {"dense", "rrf"}


async def test_rerank_mode_orders_by_reranker() -> None:
    retriever = await build()
    results = await retriever.retrieve("kafka retention", 2, RetrievalMode.HYBRID_RERANK, NO_FILTERS)
    assert [r.chunk.doc_id for r in results] == ["sql", "events"]
    assert [r.score for r in results] == [r.scores["rerank"] for r in results] == [-12.0, -18.0]
    assert set(results[0].scores) == {"dense", "rrf", "rerank"}


async def test_reranker_sees_more_than_top_k_but_at_most_the_pool() -> None:
    chunks = [make_chunk(f"d{i:02}", f"kafka {'x ' * i}", "t") for i in range(20)]
    embedder, store, reranker = FakeTopicEmbedder(), MemoryVectorStore(), FakeLengthReranker()
    await index_vectors(chunks, embedder, store)
    retriever = HybridRetriever(
        chunks, BM25Index(chunks), embedder=embedder, store=store, reranker=reranker, candidate_pool=5
    )
    assert len(await retriever.retrieve("kafka", 2, RetrievalMode.HYBRID_RERANK, NO_FILTERS)) == 2
    assert len(reranker.seen) == 5
    await retriever.retrieve("kafka", 4, RetrievalMode.HYBRID_RERANK, NO_FILTERS)
    assert len(reranker.seen) == 8


@pytest.mark.parametrize("mode", list(RetrievalMode))
async def test_filters_apply_in_every_mode(mode: RetrievalMode) -> None:
    results = await (await build()).retrieve("retention", 5, mode, SearchFilters(tags=["batch"]))
    assert [r.chunk.doc_id for r in results] == ["spark"]


@pytest.mark.parametrize("mode", list(RetrievalMode))
async def test_filter_without_matches_gives_no_results(mode: RetrievalMode) -> None:
    assert await (await build()).retrieve("retention", 5, mode, SearchFilters(doc_ids=["none"])) == []


async def test_bm25_and_dense_run_concurrently() -> None:
    # Each side waits for the other, so running them in sequence breaks the barrier.
    barrier = threading.Barrier(2, timeout=5)

    class WaitingIndex(BM25Index):
        def search(
            self, query: str, limit: int, filters: SearchFilters | None = None
        ) -> list[tuple[str, float]]:
            barrier.wait()
            return super().search(query, limit, filters)

    class FakeWaitingEmbedder(FakeTopicEmbedder):
        async def embed_query(self, text: str) -> list[float]:
            await asyncio.to_thread(barrier.wait)
            return await super().embed_query(text)

    store = MemoryVectorStore()
    await index_vectors(CHUNKS, FakeTopicEmbedder(), store)
    retriever = HybridRetriever(CHUNKS, WaitingIndex(CHUNKS), embedder=FakeWaitingEmbedder(), store=store)
    assert await retriever.retrieve("kafka", 2, RetrievalMode.HYBRID, NO_FILTERS)


@pytest.mark.parametrize(
    ("mode", "missing", "component"),
    [
        (RetrievalMode.DENSE, "embedder", "embedder"),
        (RetrievalMode.DENSE, "store", "vector store"),
        (RetrievalMode.HYBRID, "embedder", "embedder"),
        (RetrievalMode.HYBRID, "store", "vector store"),
        (RetrievalMode.HYBRID_RERANK, "embedder", "embedder"),
        (RetrievalMode.HYBRID_RERANK, "store", "vector store"),
        (RetrievalMode.HYBRID_RERANK, "reranker", "reranker"),
    ],
)
async def test_missing_component_is_an_error(mode: RetrievalMode, missing: str, component: str) -> None:
    retriever = HybridRetriever(
        CHUNKS,
        BM25Index(CHUNKS),
        embedder=None if missing == "embedder" else FakeTopicEmbedder(),
        store=None if missing == "store" else MemoryVectorStore(),
        reranker=None if missing == "reranker" else FakeLengthReranker(),
    )
    with pytest.raises(MissingComponentError, match=f"'{mode.value}' needs a {component}") as error:
        await retriever.retrieve("kafka", 2, mode, NO_FILTERS)
    assert (error.value.mode, error.value.component) == (mode, component)


async def test_bm25_mode_needs_no_optional_component() -> None:
    retriever = HybridRetriever(CHUNKS, BM25Index(CHUNKS))
    assert await retriever.retrieve("kafka", 1, RetrievalMode.BM25, NO_FILTERS)


async def test_store_with_unknown_chunk_is_an_error() -> None:
    embedder, store = FakeTopicEmbedder(), MemoryVectorStore()
    await index_vectors(CHUNKS, embedder, store)
    retriever = HybridRetriever(CHUNKS[1:], BM25Index(CHUNKS[1:]), embedder=embedder, store=store)
    with pytest.raises(StaleIndexError, match="kafka:0"):
        await retriever.retrieve("kafka", 4, RetrievalMode.DENSE, NO_FILTERS)


async def test_invalid_arguments() -> None:
    with pytest.raises(ValueError, match="top_k"):
        await (await build()).retrieve("kafka", 0, RetrievalMode.BM25, NO_FILTERS)
    with pytest.raises(ValueError, match="candidate_pool"):
        await build(candidate_pool=0)
    with pytest.raises(ValueError, match="unique"):
        HybridRetriever([CHUNKS[0], CHUNKS[0]], BM25Index([]))
