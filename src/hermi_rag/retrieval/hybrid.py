"""Retriever that combines BM25, dense search, rank fusion and reranking."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import TypeVar

from ..models import Chunk, RetrievalMode, RetrievedChunk, SearchFilters
from ..ports import Embedder, Reranker, VectorStore
from .bm25 import BM25Index
from .chunking import searchable_text
from .fusion import DEFAULT_RRF_K, reciprocal_rank_fusion

T = TypeVar("T")
Ranking = list[tuple[str, float]]


class MissingComponentError(RuntimeError):
    """The requested mode needs a component that was not configured."""

    def __init__(self, mode: RetrievalMode, component: str) -> None:
        super().__init__(f"retrieval mode '{mode.value}' needs a {component}, but none is configured")
        self.mode = mode
        self.component = component


class StaleIndexError(RuntimeError):
    """The vector store returned a chunk the retriever does not know."""


async def index_vectors(chunks: Sequence[Chunk], embedder: Embedder, store: VectorStore) -> None:
    """Embed the chunks and replace the store contents with them."""
    vectors = await embedder.embed_documents([searchable_text(chunk) for chunk in chunks])
    await store.index(chunks, vectors)


class HybridRetriever:
    """Implements `ports.Retriever`. Dense modes expect `index_vectors` to have run for the same chunks."""

    def __init__(
        self,
        chunks: Sequence[Chunk],
        bm25: BM25Index,
        *,
        embedder: Embedder | None = None,
        store: VectorStore | None = None,
        reranker: Reranker | None = None,
        candidate_pool: int = 30,
        rerank_depth: int = 15,
        rrf_k: int = DEFAULT_RRF_K,
    ) -> None:
        if candidate_pool < 1:
            raise ValueError("candidate_pool must be >= 1")
        self._chunks = {chunk.id: chunk for chunk in chunks}
        if len(self._chunks) != len(chunks):
            raise ValueError("chunk ids must be unique")
        self._bm25 = bm25
        self._embedder = embedder
        self._store = store
        self._reranker = reranker
        self._candidate_pool = candidate_pool
        self._rerank_depth = rerank_depth
        self._rrf_k = rrf_k

    async def retrieve(
        self, query: str, top_k: int, mode: RetrievalMode, filters: SearchFilters
    ) -> list[RetrievedChunk]:
        """Return the best `top_k` chunks. Raises `MissingComponentError` instead of changing mode."""
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        pool = max(self._candidate_pool, 2 * top_k)
        if mode is RetrievalMode.BM25:
            return self._results({"bm25": await self._search_bm25(query, pool, filters)}, top_k)

        embedder = _require(self._embedder, "embedder", mode)
        store = _require(self._store, "vector store", mode)
        if mode is RetrievalMode.DENSE:
            return self._results({"dense": await _search_dense(embedder, store, query, pool, filters)}, top_k)

        reranker = _require(self._reranker, "reranker", mode) if mode is RetrievalMode.HYBRID_RERANK else None
        bm25, dense = await asyncio.gather(
            self._search_bm25(query, pool, filters),
            _search_dense(embedder, store, query, pool, filters),
        )
        fused = reciprocal_rank_fusion([_ids(bm25), _ids(dense)], self._rrf_k)
        stages = {"bm25": bm25, "dense": dense, "rrf": fused}
        if reranker is not None:
            stages["rerank"] = await self._rerank(
                reranker, query, _ids(fused)[: max(self._rerank_depth, top_k)]
            )
        return self._results(stages, top_k)

    async def _search_bm25(self, query: str, limit: int, filters: SearchFilters) -> Ranking:
        # In a thread so that scoring does not hold up the dense search on the event loop.
        return await asyncio.to_thread(self._bm25.search, query, limit, filters)

    async def _rerank(self, reranker: Reranker, query: str, ids: list[str]) -> Ranking:
        if not ids:
            return []
        scores = await reranker.rerank(query, [searchable_text(self._chunk(chunk_id)) for chunk_id in ids])
        return sorted(zip(ids, scores, strict=True), key=lambda item: (-item[1], item[0]))

    def _results(self, stages: dict[str, Ranking], top_k: int) -> list[RetrievedChunk]:
        """Rank by the last stage and attach the score each earlier stage gave."""
        by_stage = {name: dict(ranking) for name, ranking in stages.items()}
        final = list(stages.values())[-1]
        return [
            RetrievedChunk(
                chunk=self._chunk(chunk_id),
                rank=rank,
                score=score,
                scores={name: found[chunk_id] for name, found in by_stage.items() if chunk_id in found},
            )
            for rank, (chunk_id, score) in enumerate(final[:top_k], start=1)
        ]

    def _chunk(self, chunk_id: str) -> Chunk:
        try:
            return self._chunks[chunk_id]
        except KeyError:
            raise StaleIndexError(
                f"unknown chunk id {chunk_id!r} in search results; rebuild the index"
            ) from None


async def _search_dense(
    embedder: Embedder, store: VectorStore, query: str, limit: int, filters: SearchFilters
) -> Ranking:
    return await store.search(await embedder.embed_query(query), limit, filters)


def _require(component: T | None, name: str, mode: RetrievalMode) -> T:
    if component is None:
        raise MissingComponentError(mode, name)
    return component


def _ids(ranking: Ranking) -> list[str]:
    return [chunk_id for chunk_id, _ in ranking]
