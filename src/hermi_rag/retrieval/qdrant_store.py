"""Qdrant vector store."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from ..models import Chunk, SearchFilters

IN_MEMORY = ":memory:"
_UPSERT_BATCH = 128


def point_id(chunk_id: str) -> str:
    """Qdrant ids must be integers or UUIDs, so derive a stable UUID from the chunk id."""
    return str(uuid.uuid5(uuid.NAMESPACE_OID, chunk_id))


class QdrantVectorStore:
    """Implements `ports.VectorStore`. Connects to `url`, or runs locally at `path` (or `IN_MEMORY`)."""

    def __init__(
        self,
        collection: str,
        dimension: int,
        *,
        url: str | None = None,
        path: str | None = None,
        api_key: str | None = None,
    ) -> None:
        if (url is None) == (path is None):
            raise ValueError("set exactly one of url and path")

        from qdrant_client import (  # type: ignore[import-not-found,unused-ignore]
            AsyncQdrantClient,
            models,
        )

        self._collection = collection
        self._dimension = dimension
        self._models = models
        if url is not None:
            self._client = AsyncQdrantClient(url=url, api_key=api_key)
        elif path == IN_MEMORY:
            self._client = AsyncQdrantClient(location=IN_MEMORY)
        else:
            self._client = AsyncQdrantClient(path=path)

    async def index(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """Recreate the collection. Searches fail between the delete and the create."""
        if await self._client.collection_exists(self._collection):
            await self._client.delete_collection(self._collection)
        await self._create()
        await self._upsert(chunks, vectors)

    async def _create(self) -> None:
        await self._client.create_collection(
            self._collection,
            vectors_config=self._models.VectorParams(
                size=self._dimension, distance=self._models.Distance.COSINE
            ),
        )

    async def _upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        points = [self._point(chunk, vector) for chunk, vector in zip(chunks, vectors, strict=True)]
        for start in range(0, len(points), _UPSERT_BATCH):
            await self._client.upsert(self._collection, points=points[start : start + _UPSERT_BATCH])

    async def holds(self, count: int) -> bool:
        """True when the collection exists with exactly `count` points."""
        if not await self._client.collection_exists(self._collection):
            return False
        found = await self._client.count(self._collection, exact=True)
        return bool(found.count == count)

    async def add(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """Create the collection if needed and add the chunks. Safe to run from several replicas at once."""
        try:
            await self._create()
        except Exception:
            # Another replica may have created it first. Anything else is a real failure.
            if not await self._client.collection_exists(self._collection):
                raise
        await self._upsert(chunks, vectors)

    async def search(
        self, vector: Sequence[float], limit: int, filters: SearchFilters
    ) -> list[tuple[str, float]]:
        response = await self._client.query_points(
            self._collection,
            query=list(vector),
            query_filter=self._filter(filters),
            limit=limit,
            with_payload=["chunk_id"],
        )
        found = [(str((point.payload or {})["chunk_id"]), float(point.score)) for point in response.points]
        return sorted(found, key=lambda item: (-item[1], item[0]))

    async def close(self) -> None:
        await self._client.close()

    def _point(self, chunk: Chunk, vector: Sequence[float]) -> Any:
        return self._models.PointStruct(
            id=point_id(chunk.id),
            vector=list(vector),
            payload={"chunk_id": chunk.id, "doc_id": chunk.doc_id, "tags": list(chunk.tags)},
        )

    def _filter(self, filters: SearchFilters) -> Any:
        fields = {"tags": filters.tags, "doc_id": filters.doc_ids}
        conditions: list[Any] = [
            self._models.FieldCondition(key=key, match=self._models.MatchAny(any=values))
            for key, values in fields.items()
            if values
        ]
        return self._models.Filter(must=conditions) if conditions else None
