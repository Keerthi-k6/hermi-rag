"""Small text helpers shared by the guardrail and the mock LLM."""

from __future__ import annotations

import re

STOPWORDS = frozenset(
    """
    a about after all also an and any are as at be because been before being between both but by can
    could did do does doing for from had has have how i if in into is it its just like may me might more
    most much my no not of on one only or other our out over should so some such than that the their
    them then there these they this those to too under up us use used using very was we were what when
    where which while who why will with would you your
    """.split()  # noqa: SIM905
)
_WORD = re.compile(r"[a-z0-9]+")
_NUMBER = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?")
MARKER = re.compile(r"\[([DS]\d+)\]")
# A marker that follows the full stop still belongs to the sentence before it.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?!\[[DS]\d+\])|\n+")


def stem(word: str) -> str:
    """Strip common suffixes. Crude, but it is applied equally to both sides of a comparison."""
    for suffix in ("ing", "ies", "ed", "es", "s", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def content_tokens(text: str) -> set[str]:
    return {stem(w) for w in _WORD.findall(text.lower()) if w not in STOPWORDS and len(w) > 1}


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_END.split(text) if part and part.strip()]


def numbers(text: str) -> list[str]:
    """Numeric literals without thousands separators."""
    return [match.rstrip(",").replace(",", "") for match in _NUMBER.findall(text)]
