"""Okapi BM25 over chunks."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Sequence

from ..models import Chunk, SearchFilters
from .chunking import searchable_text
from .filters import matches

# Letters and digits, optionally joined by single `-`, `_` or `.`: exactly-once, order_id, spark.sql.
_TERM = re.compile(r"[^\W_]+(?:[-_.][^\W_]+)*")
_JOINER = re.compile(r"[-_.]")


def tokenize(text: str) -> list[str]:
    """Lowercase terms. A compound term is followed by its parts, so either form of a query matches."""
    tokens: list[str] = []
    for term in _TERM.findall(text.lower()):
        tokens.append(term)
        parts = _JOINER.split(term)
        if len(parts) > 1:
            tokens.extend(parts)
    return tokens


class BM25Index:
    """Immutable index. Term statistics always cover the whole corpus, whatever filters a search uses."""

    def __init__(self, chunks: Sequence[Chunk], *, k1: float = 1.5, b: float = 0.75) -> None:
        if k1 < 0 or not 0 <= b <= 1:
            raise ValueError("k1 must be >= 0 and b must be between 0 and 1")
        self._chunks = list(chunks)
        self._k1 = k1
        self._b = b
        self._postings: defaultdict[str, dict[int, int]] = defaultdict(dict)
        self._lengths: list[int] = []
        for index, chunk in enumerate(self._chunks):
            tokens = tokenize(searchable_text(chunk))
            self._lengths.append(len(tokens))
            for term, count in Counter(tokens).items():
                self._postings[term][index] = count
        self._average_length = sum(self._lengths) / len(self._lengths) if self._lengths else 0.0

    def search(self, query: str, limit: int, filters: SearchFilters | None = None) -> list[tuple[str, float]]:
        """Return (chunk id, score) for chunks sharing a term with the query, best first, ties by id."""
        filters = filters or SearchFilters()
        allowed = {index for index, chunk in enumerate(self._chunks) if matches(chunk, filters)}
        scores: defaultdict[int, float] = defaultdict(float)
        for term in dict.fromkeys(tokenize(query)):
            postings = self._postings.get(term, {})
            idf = self._idf(len(postings))
            for index, frequency in postings.items():
                if index in allowed:
                    scores[index] += idf * self._saturation(frequency, self._lengths[index])
        ranked = [(self._chunks[index].id, score) for index, score in scores.items()]
        return sorted(ranked, key=lambda item: (-item[1], item[0]))[:limit]

    def _idf(self, document_frequency: int) -> float:
        # The `1 +` keeps the weight positive for terms found in more than half of the chunks.
        missing = len(self._chunks) - document_frequency
        return math.log(1 + (missing + 0.5) / (document_frequency + 0.5))

    def _saturation(self, frequency: int, length: int) -> float:
        norm = 1 - self._b + self._b * length / self._average_length
        return frequency * (self._k1 + 1) / (frequency + self._k1 * norm)
