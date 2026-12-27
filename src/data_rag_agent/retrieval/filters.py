"""Metadata filtering shared by the in-process indexes."""

from __future__ import annotations

from ..models import Chunk, SearchFilters


def matches(chunk: Chunk, filters: SearchFilters) -> bool:
    if filters.doc_ids and chunk.doc_id not in filters.doc_ids:
        return False
    return not filters.tags or any(tag in filters.tags for tag in chunk.tags)
