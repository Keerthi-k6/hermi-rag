import pytest

from data_rag_agent.models import Chunk, SearchFilters
from data_rag_agent.retrieval import MemoryVectorStore


def make_chunk(doc_id: str, tag: str) -> Chunk:
    return Chunk(id=f"{doc_id}:0", doc_id=doc_id, title="", section="", text="", position=0, tags=(tag,))


A, B, C = make_chunk("a", "x"), make_chunk("b", "y"), make_chunk("c", "y")


async def test_cosine_order_limit_and_filters() -> None:
    store = MemoryVectorStore()
    await store.index([A, B, C], [[10.0, 0.0], [3.0, 4.0], [0.0, 0.0]])
    assert await store.search([2.0, 0.0], 5, SearchFilters()) == [
        ("a:0", pytest.approx(1.0)),
        ("b:0", pytest.approx(0.6)),
        ("c:0", 0.0),
    ]
    assert [i for i, _ in await store.search([1.0, 0.0], 1, SearchFilters(tags=["y"]))] == ["b:0"]
    assert [i for i, _ in await store.search([1.0, 0.0], 5, SearchFilters(doc_ids=["c"]))] == ["c:0"]


async def test_ties_are_ordered_by_id() -> None:
    store = MemoryVectorStore()
    await store.index([C, A, B], [[1.0], [1.0], [1.0]])
    assert [i for i, _ in await store.search([1.0], 5, SearchFilters())] == ["a:0", "b:0", "c:0"]


async def test_index_replaces_contents() -> None:
    store = MemoryVectorStore()
    await store.index([A], [[1.0]])
    await store.index([B], [[1.0]])
    assert [i for i, _ in await store.search([1.0], 5, SearchFilters())] == ["b:0"]


async def test_mismatched_input() -> None:
    store = MemoryVectorStore()
    with pytest.raises(ValueError, match="shorter"):
        await store.index([A, B], [[1.0]])
    with pytest.raises(ValueError, match="same dimension"):
        await store.index([A, B], [[1.0], [1.0, 2.0]])
