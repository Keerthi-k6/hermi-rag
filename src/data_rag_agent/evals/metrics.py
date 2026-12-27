"""Pure metric functions."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Collection, Sequence
from typing import Any

from ..agent.guardrails import grounding_problems
from ..models import Answer


def recall_at_k(ranked: Sequence[str], relevant: Collection[str], k: int = 5) -> float:
    """Share of relevant docs found in the first k chunks. `ranked` holds each chunk's doc id."""
    if not relevant:
        raise ValueError("recall needs at least one relevant document")
    return len(set(ranked[:k]) & set(relevant)) / len(set(relevant))


def reciprocal_rank(ranked: Sequence[str], relevant: Collection[str], k: int = 5) -> float:
    return next((1 / rank for rank, doc in enumerate(ranked[:k], 1) if doc in relevant), 0.0)


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile: always one of the measured values."""
    if not values:
        raise ValueError("percentile needs at least one value")
    return sorted(values)[max(0, math.ceil(q / 100 * len(values)) - 1)]


def same_rows(actual: Sequence[Sequence[Any]], expected: Sequence[Sequence[Any]], ordered: bool) -> bool:
    """Compare result sets, ignoring column names and column order. Row order counts only if `ordered`."""
    left, right = [_normal(r) for r in actual], [_normal(r) for r in expected]
    return left == right if ordered else Counter(left) == Counter(right)


def _normal(row: Sequence[Any]) -> tuple[str, ...]:
    return tuple(sorted(_cell(value) for value in row))


def _cell(value: Any) -> str:
    if isinstance(value, bool) or value is None:
        return str(value)
    try:
        # Two decimals: engines and equivalent formulas differ in the last bits of a float.
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return str(value).removesuffix(" 00:00:00").removesuffix("T00:00:00")


def citations_valid(answer: Answer, sources: dict[str, str], question: str) -> bool:
    """Re-check an answer's citations against its sources."""
    listed = {c.marker for c in answer.citations}
    return listed <= set(sources) and not grounding_problems(answer.text, sources, question)
