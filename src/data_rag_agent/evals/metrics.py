"""Pure metric functions."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Collection, Sequence
from typing import Any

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
        # Formulas that are equivalent can differ in the last bits. Rates need more decimals than amounts.
        number = float(value)
        return f"{number:.2f}" if abs(number) >= 1 else f"{number:.4f}"
    except (TypeError, ValueError):
        return str(value).removesuffix(" 00:00:00").removesuffix("T00:00:00")


def citations_valid(answer: Answer, relevant_docs: Collection[str], needs_sql: bool) -> bool:
    """Compare an answer's citations with the human-written labels, not with the guardrail that passed it.

    The answer must cite a labelled document if there are any, and the SQL result if the question needs one.
    """
    cited_docs = {c.doc_id for c in answer.citations if c.kind == "document"}
    cites_sql = any(c.kind == "sql" for c in answer.citations)
    if not answer.citations:
        return False
    return (not relevant_docs or bool(cited_docs & set(relevant_docs))) and (not needs_sql or cites_sql)
