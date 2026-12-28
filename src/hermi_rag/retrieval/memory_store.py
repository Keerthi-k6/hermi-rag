"""In-process vector store for tests and for running without Qdrant."""

from __future__ import annotations

import math
from collections.abc import Sequence

from ..models import Chunk, SearchFilters
from .filters import matches


class MemoryVectorStore:
    """Exact cosine search. Implements `ports.VectorStore`."""

    def __init__(self) -> None:
        self._entries: list[tuple[Chunk, list[float]]] = []

    async def index(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        if len({len(vector) for vector in vectors}) > 1:
            raise ValueError("vectors must all have the same dimension")
        self._entries = [(chunk, _unit(vector)) for chunk, vector in zip(chunks, vectors, strict=True)]

    async def search(
        self, vector: Sequence[float], limit: int, filters: SearchFilters
    ) -> list[tuple[str, float]]:
        query = _unit(vector)
        scored = [
            (chunk.id, sum(a * b for a, b in zip(query, entry, strict=True)))
            for chunk, entry in self._entries
            if matches(chunk, filters)
        ]
        return sorted(scored, key=lambda item: (-item[1], item[0]))[:limit]


def _unit(vector: Sequence[float]) -> list[float]:
    # A zero vector has no direction; leaving it as is gives it similarity 0 to everything.
    norm = math.hypot(*vector) or 1.0
    return [value / norm for value in vector]
