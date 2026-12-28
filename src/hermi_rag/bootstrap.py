"""Build the real components from settings."""

from __future__ import annotations

import inspect
from dataclasses import dataclass

from .agent.graph import Agent
from .agent.nodes import Nodes
from .config import Settings
from .llm.factory import build_llm
from .models import RetrievalMode
from .ports import LLM, Reranker, SqlExecutor
from .retrieval import (
    BM25Index,
    ChunkingConfig,
    HybridRetriever,
    chunk_documents,
    index_vectors,
    load_documents,
)
from .retrieval.fastembed_models import FastEmbedEmbedder, FastEmbedReranker
from .retrieval.qdrant_store import QdrantVectorStore
from .sql import DuckDBExecutor
from .sql.generate import build_database

COLLECTION = "docs"


@dataclass(frozen=True)
class Components:
    agent: Agent
    llm: LLM
    retriever: HybridRetriever
    sql: SqlExecutor
    modes: list[RetrievalMode]

    async def aclose(self) -> None:
        """Close whichever components hold connections."""
        for component in (self.llm, self.sql):
            close = getattr(component, "aclose", None) or getattr(component, "close", None)
            result = close() if close else None
            if inspect.isawaitable(result):
                await result


async def build_components(settings: Settings) -> Components:
    if not settings.db_path.exists():
        build_database(settings.db_path)
    retriever = await build_retriever(settings)
    sql = DuckDBExecutor(
        settings.db_path, max_rows=settings.sql_max_rows, timeout_seconds=settings.sql_timeout_s
    )
    llm = build_llm(settings)
    modes = [m for m in RetrievalMode if settings.reranker_enabled or m is not RetrievalMode.HYBRID_RERANK]
    return Components(Agent(Nodes(llm, retriever, sql, settings.max_retries)), llm, retriever, sql, modes)


async def build_retriever(settings: Settings) -> HybridRetriever:
    config = ChunkingConfig(size_words=settings.chunk_size, overlap_words=settings.chunk_overlap)
    chunks = chunk_documents(load_documents(settings.docs_dir), config)
    cache_dir = str(settings.model_cache_dir)
    embedder = FastEmbedEmbedder(
        settings.embedding_model, dimension=settings.embedding_dimension, cache_dir=cache_dir
    )
    store = QdrantVectorStore(
        COLLECTION,
        embedder.dimension,
        url=settings.qdrant_url or None,
        path=None if settings.qdrant_url else ":memory:",
        api_key=settings.qdrant_api_key.get_secret_value() or None,
    )
    await index_vectors(chunks, embedder, store)
    reranker: Reranker | None = None
    if settings.reranker_enabled:
        reranker = FastEmbedReranker(settings.reranker_model, cache_dir=cache_dir)
    return HybridRetriever(chunks, BM25Index(chunks), embedder=embedder, store=store, reranker=reranker)
