"""Adapter tests against the real libraries. The FastEmbed ones download models on first run."""

import asyncio
from pathlib import Path

import pytest

from hermi_rag.bootstrap import collection_name
from hermi_rag.models import Chunk, SearchFilters
from hermi_rag.retrieval.fastembed_models import FastEmbedEmbedder, FastEmbedReranker
from hermi_rag.retrieval.qdrant_store import IN_MEMORY, QdrantVectorStore

pytestmark = pytest.mark.app

NO_FILTERS = SearchFilters()


def make_chunk(doc_id: str, *tags: str) -> Chunk:
    return Chunk(id=f"{doc_id}:0", doc_id=doc_id, title="", section="", text=doc_id, position=0, tags=tags)


CHUNKS = [make_chunk("a", "x"), make_chunk("b", "x", "y"), make_chunk("c", "z")]
VECTORS = [[1.0, 0.0], [3.0, 4.0], [0.0, 1.0]]


async def search_ids(
    store: QdrantVectorStore, filters: SearchFilters = NO_FILTERS, limit: int = 5
) -> list[str]:
    return [chunk_id for chunk_id, _ in await store.search([1.0, 0.0], limit, filters)]


async def test_qdrant_search_and_filters() -> None:
    store = QdrantVectorStore("test", 2, path=IN_MEMORY)
    await store.index(CHUNKS, VECTORS)
    assert await store.search([1.0, 0.0], 5, NO_FILTERS) == [
        ("a:0", pytest.approx(1.0)),
        ("b:0", pytest.approx(0.6)),
        ("c:0", pytest.approx(0.0, abs=1e-6)),
    ]
    assert await search_ids(store, limit=1) == ["a:0"]
    assert await search_ids(store, SearchFilters(tags=["y", "z"])) == ["b:0", "c:0"]
    assert await search_ids(store, SearchFilters(doc_ids=["a", "c"])) == ["a:0", "c:0"]
    assert await search_ids(store, SearchFilters(tags=["x"], doc_ids=["b", "c"])) == ["b:0"]
    await store.close()


async def test_qdrant_index_replaces_contents() -> None:
    store = QdrantVectorStore("test", 2, path=IN_MEMORY)
    await store.index(CHUNKS, VECTORS)
    await store.index(CHUNKS[1:2], VECTORS[1:2])
    assert await search_ids(store) == ["b:0"]
    await store.index([], [])
    assert await search_ids(store) == []
    await store.close()


async def test_qdrant_replicas_can_add_the_same_version_together() -> None:
    store = QdrantVectorStore("test", 2, path=IN_MEMORY)
    assert not await store.holds(3)
    await asyncio.gather(*(store.add(CHUNKS, VECTORS) for _ in range(3)))
    assert await store.holds(3)
    assert not await store.holds(4)
    assert await search_ids(store) == ["a:0", "b:0", "c:0"]
    await store.close()


def test_collection_name_changes_with_content_and_model() -> None:
    names = {
        collection_name(CHUNKS, "m1"),
        collection_name(CHUNKS, "m2"),
        collection_name(CHUNKS[:2], "m1"),
    }
    assert len(names) == 3
    assert collection_name(CHUNKS, "m1") in names


async def test_qdrant_local_path_persists(tmp_path: Path) -> None:
    store = QdrantVectorStore("test", 2, path=str(tmp_path / "qdrant"))
    await store.index(CHUNKS, VECTORS)
    await store.close()
    reopened = QdrantVectorStore("test", 2, path=str(tmp_path / "qdrant"))
    assert await search_ids(reopened) == ["a:0", "b:0", "c:0"]
    await reopened.close()


async def test_fastembed_embedder_ranks_related_text_higher() -> None:
    embedder = FastEmbedEmbedder()
    related, unrelated = await embedder.embed_documents(
        ["Kafka consumers read messages from topic partitions.", "Bake the bread for forty minutes."]
    )
    query = await embedder.embed_query("How does a consumer read from Kafka?")
    assert len(query) == len(related) == embedder.dimension == 384

    def dot(vector: list[float]) -> float:
        return sum(a * b for a, b in zip(query, vector, strict=True))

    assert dot(related) > dot(unrelated)


async def test_fastembed_embedder_rejects_wrong_dimension() -> None:
    with pytest.raises(ValueError, match="384"):
        await FastEmbedEmbedder(dimension=10).embed_query("text")


async def test_fastembed_reranker_scores_in_input_order() -> None:
    unrelated, related = await FastEmbedReranker().rerank(
        "How does a consumer read from Kafka?",
        ["Bake the bread for forty minutes.", "Kafka consumers read messages from topic partitions."],
    )
    assert related > unrelated
