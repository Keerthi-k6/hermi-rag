"""Data shared between components and returned by the API."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ShortText = Annotated[str, StringConstraints(max_length=100)]


class Route(StrEnum):
    DOCS = "docs"
    SQL = "sql"
    HYBRID = "hybrid"
    REFUSE = "refuse"


class RetrievalMode(StrEnum):
    BM25 = "bm25"
    DENSE = "dense"
    HYBRID = "hybrid"
    HYBRID_RERANK = "hybrid_rerank"


class Document(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    text: str
    tags: tuple[str, ...] = ()
    source_path: str = ""


class Chunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    doc_id: str
    title: str
    section: str
    text: str
    position: int
    tags: tuple[str, ...] = ()
    source_path: str = ""


class RetrievedChunk(BaseModel):
    chunk: Chunk
    rank: int
    score: float
    # Per-stage scores, keyed "bm25", "dense", "rrf" and "rerank". Stages that did not run are absent.
    scores: dict[str, float] = Field(default_factory=dict)


class SearchFilters(BaseModel):
    """A chunk matches when it satisfies every non-empty field; within a field any value matches."""

    tags: list[ShortText] = Field(default_factory=list, max_length=20)
    doc_ids: list[ShortText] = Field(default_factory=list, max_length=50)


class SqlResult(BaseModel):
    sql: str
    columns: list[str] = Field(default_factory=list)
    rows: list[list[Any]] = Field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    elapsed_ms: float = 0.0
    error: str | None = None


class Citation(BaseModel):
    """`marker` is the label used in the answer text: D1, D2 for documents and S1 for SQL."""

    marker: str
    kind: Literal["document", "sql"]
    title: str
    snippet: str
    chunk_id: str | None = None
    doc_id: str | None = None
    section: str | None = None
    score: float | None = None


class TraceStep(BaseModel):
    name: str
    status: Literal["ok", "error", "retry"] = "ok"
    duration_ms: float = 0.0
    attributes: dict[str, Any] = Field(default_factory=dict)


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    # True when a provider did not report usage and the counts are approximations.
    estimated: bool = False


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    mode: RetrievalMode = RetrievalMode.HYBRID
    top_k: int = Field(default=5, ge=1, le=20)


class Answer(BaseModel):
    text: str
    route: Route
    refused: bool = False
    refusal_reason: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    chunks: list[RetrievedChunk] = Field(default_factory=list)
    sql: SqlResult | None = None
    trace: list[TraceStep] = Field(default_factory=list)
    trace_id: str = ""
    retries: int = 0
    usage: Usage = Field(default_factory=Usage)
    latency_ms: float = 0.0
    llm_provider: str = "mock"
    llm_model: str = "mock"
    is_mock: bool = True
