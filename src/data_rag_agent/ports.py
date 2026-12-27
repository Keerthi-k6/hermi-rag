"""Interfaces between the agent and its adapters."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from pydantic import BaseModel, Field

from .models import Chunk, RetrievalMode, RetrievedChunk, SearchFilters, SqlResult, Usage


class Embedder(Protocol):
    @property
    def dimension(self) -> int: ...

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


class Reranker(Protocol):
    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        """Return one relevance score per text, in input order. Higher is better."""
        ...


class VectorStore(Protocol):
    async def index(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """Replace the collection contents."""
        ...

    async def search(
        self, vector: Sequence[float], limit: int, filters: SearchFilters
    ) -> list[tuple[str, float]]:
        """Return (chunk id, similarity), best first."""
        ...


class Retriever(Protocol):
    async def retrieve(
        self, query: str, top_k: int, mode: RetrievalMode, filters: SearchFilters
    ) -> list[RetrievedChunk]: ...


class SqlExecutor(Protocol):
    @property
    def schema_prompt(self) -> str:
        """Allowlisted tables and columns, described for an LLM."""
        ...

    async def execute(self, sql: str) -> SqlResult:
        """Validate and run a query. Rejections and failures are reported in `SqlResult.error`."""
        ...


class Message(BaseModel):
    role: str
    content: str


class Completion(BaseModel):
    text: str
    usage: Usage = Field(default_factory=Usage)


class LLM(Protocol):
    @property
    def provider(self) -> str: ...

    @property
    def model(self) -> str: ...

    @property
    def is_mock(self) -> bool: ...

    async def complete(self, task: str, messages: Sequence[Message]) -> Completion:
        """`task` is "route", "sql" or "synthesize". Real providers may ignore it; the mock switches on it."""
        ...
