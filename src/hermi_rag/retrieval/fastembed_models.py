"""Local ONNX embedding and reranking models from FastEmbed.

Models load on first use, which downloads them when `cache_dir` does not hold them yet.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
DEFAULT_EMBEDDING_DIMENSION = 384
DEFAULT_RERANKER_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"


class FastEmbedEmbedder:
    """Implements `ports.Embedder`. Set `dimension` together with `model_name`."""

    def __init__(
        self,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        *,
        dimension: int = DEFAULT_EMBEDDING_DIMENSION,
        cache_dir: str | None = None,
    ) -> None:
        self._model_name = model_name
        self._dimension = dimension
        self._cache_dir = cache_dir
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return await asyncio.to_thread(self._embed_documents, list(texts))

    async def embed_query(self, text: str) -> list[float]:
        return await asyncio.to_thread(self._embed_query, text)

    def _embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._to_list(vector) for vector in self._load().passage_embed(texts)]

    def _embed_query(self, text: str) -> list[float]:
        return self._to_list(next(iter(self._load().query_embed(text))))

    def _to_list(self, vector: Any) -> list[float]:
        values: list[float] = vector.tolist()
        if len(values) != self._dimension:
            raise ValueError(
                f"{self._model_name} returned dimension {len(values)}, but {self._dimension} is configured"
            )
        return values

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                from fastembed import TextEmbedding  # type: ignore[import-not-found,unused-ignore]

                self._model = TextEmbedding(model_name=self._model_name, cache_dir=self._cache_dir)
            return self._model


class FastEmbedReranker:
    """Cross-encoder. Implements `ports.Reranker`; scores are unbounded logits."""

    def __init__(
        self, model_name: str = DEFAULT_RERANKER_MODEL, *, cache_dir: str | None = None, concurrency: int = 2
    ) -> None:
        # Each call already uses several cores, so running many at once only makes all of them slower.
        self._threads = ThreadPoolExecutor(concurrency, thread_name_prefix="rerank")
        self._model_name = model_name
        self._cache_dir = cache_dir
        self._model: Any = None
        self._lock = threading.Lock()

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._threads, self._rerank, query, list(texts))

    def _rerank(self, query: str, texts: list[str]) -> list[float]:
        return [float(score) for score in self._load().rerank(query, texts)]

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                from fastembed.rerank.cross_encoder import (  # type: ignore[import-not-found,unused-ignore]
                    TextCrossEncoder,
                )

                self._model = TextCrossEncoder(model_name=self._model_name, cache_dir=self._cache_dir)
            return self._model
