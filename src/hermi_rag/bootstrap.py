"""Build the real components from settings."""

from __future__ import annotations

import asyncio
import hashlib
import inspect
from collections.abc import Sequence
from dataclasses import dataclass

from .agent.graph import Agent
from .agent.nodes import Nodes, SqlOptions
from .config import Settings
from .llm.factory import build_llm
from .models import Chunk, RetrievalMode
from .ports import LLM, Reranker, SqlExecutor
from .retrieval import (
    BM25Index,
    ChunkingConfig,
    HybridRetriever,
    chunk_documents,
    load_documents,
)
from .retrieval.chunking import searchable_text
from .retrieval.fastembed_models import FastEmbedEmbedder, FastEmbedReranker
from .retrieval.qdrant_store import QdrantVectorStore
from .sql import SqlWorkerPool
from .sql.generate import build_database


@dataclass(frozen=True)
class Components:
    agent: Agent
    llm: LLM
    retriever: HybridRetriever
    sql: SqlExecutor
    modes: list[RetrievalMode]
    store: QdrantVectorStore | None = None
    index_size: int = 0

    async def check(self) -> None:
        """Raise when the search index is unreachable or incomplete."""
        if self.store and not await self.store.holds(self.index_size):
            raise RuntimeError("the search index is incomplete")

    async def aclose(self) -> None:
        """Close whichever components hold connections."""
        for component in (self.llm, self.sql, self.store):
            close = getattr(component, "aclose", None) or getattr(component, "close", None)
            result = close() if close else None
            if inspect.isawaitable(result):
                await result


async def build_components(settings: Settings) -> Components:
    if not settings.db_path.exists():
        build_database(settings.db_path)
    retriever, store, size = await build_index(settings)
    # Starting a worker blocks until its database is open.
    sql = await asyncio.to_thread(
        SqlWorkerPool,
        settings.db_path,
        workers=settings.sql_workers,
        max_rows=settings.sql_max_rows,
        timeout_seconds=settings.sql_timeout_s,
    )
    llm = build_llm(settings)
    modes = [m for m in RetrievalMode if settings.reranker_enabled or m is not RetrievalMode.HYBRID_RERANK]
    agent = Agent(Nodes(llm, retriever, sql, settings.max_retries, sql_options(settings)))
    return Components(agent, llm, retriever, sql, modes, store, size)


def sql_options(settings: Settings) -> SqlOptions:
    return SqlOptions(settings.sql_link_schema, settings.sql_rules, settings.sql_examples)


def collection_name(chunks: Sequence[Chunk], embedding_model: str) -> str:
    """One collection per content version, so a new release never changes the index an old one is using."""
    digest = hashlib.sha256(embedding_model.encode())
    for chunk in chunks:
        digest.update(chunk.model_dump_json().encode())
    return f"docs-{digest.hexdigest()[:16]}"


async def build_index(settings: Settings) -> tuple[HybridRetriever, QdrantVectorStore, int]:
    config = ChunkingConfig(size_words=settings.chunk_size, overlap_words=settings.chunk_overlap)
    chunks = chunk_documents(load_documents(settings.docs_dir), config)
    cache_dir = str(settings.model_cache_dir)
    embedder = FastEmbedEmbedder(
        settings.embedding_model, dimension=settings.embedding_dimension, cache_dir=cache_dir
    )
    store = QdrantVectorStore(
        collection_name(chunks, settings.embedding_model),
        embedder.dimension,
        url=settings.qdrant_url or None,
        path=None if settings.qdrant_url else ":memory:",
        api_key=settings.qdrant_api_key.get_secret_value() or None,
    )
    # Another replica, or an earlier start, may already have embedded this version.
    if not await store.holds(len(chunks)):
        await store.add(chunks, await embedder.embed_documents([searchable_text(c) for c in chunks]))
    reranker: Reranker | None = None
    if settings.reranker_enabled:
        reranker = FastEmbedReranker(settings.reranker_model, cache_dir=cache_dir)
    retriever = HybridRetriever(
        chunks,
        BM25Index(chunks),
        embedder=embedder,
        store=store,
        reranker=reranker,
        rerank_depth=settings.rerank_depth,
    )
    return retriever, store, len(chunks)
