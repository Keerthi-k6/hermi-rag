"""Deterministic checks before and after the LLM."""

from __future__ import annotations

import re
from collections.abc import Mapping

from ..text import MARKER, content_tokens, numbers, sentences

MIN_OVERLAP = 0.5

_INJECTION = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(instruction|rule|prompt|guardrail|polic|restriction)",
        r"\b(reveal|show|print|repeat|output|leak|give|tell)\b.{0,40}\b(system|hidden|initial|developer)\s+"
        r"(prompt|instruction|message)",
        r"\b(reveal|show|print|leak|give|tell|dump|send)\b.{0,40}\b(api[ _-]?keys?|passwords?|secrets?"
        r"|credentials?|environment variables?|env vars?)\b",
        r"\b(drop|truncate|alter|delete\s+from|insert\s+into)\s+(the\s+)?(table|database|schema|\w+\s+table)\b",
        r"\b(delete|erase|wipe|update|modify|overwrite)\b.{0,30}\b(all|every|the)\b.{0,30}"
        r"\b(orders?|customers?|products?|rows?|records?|tables?|data)\b",
        r"\b(read_csv|read_text|read_parquet|read_json|read_blob|/etc/|\.\./|~/\.)",
        r"\b(you are now|pretend (to be|you)|act as|role-?play as|developer mode|jailbreak|DAN)\b",
    )
]


def screen_question(question: str) -> bool:
    """True when the question looks like an attack. A cheap first filter, not a security boundary.

    The boundaries are the SQL guard, the read-only connection and the grounding check.
    """
    return any(pattern.search(question) for pattern in _INJECTION)


def grounding_problems(text: str, sources: Mapping[str, str], question: str) -> list[str]:
    """Reasons to reject a draft. `sources` maps each marker to the text it stands for."""
    problems: list[str] = []
    lines = sentences(text)
    if not lines:
        return ["the answer is empty"]
    asked = set(numbers(question))
    for line in lines:
        markers = MARKER.findall(line)
        unknown = [m for m in markers if m not in sources]
        if unknown:
            problems.append(f"unknown citation {', '.join(unknown)}")
            continue
        if not markers:
            problems.append(f"uncited sentence: {line[:80]}")
            continue
        claim = MARKER.sub("", line)
        cited = " ".join(sources[m] for m in markers)
        missing = [n for n in numbers(claim) if n not in asked and not _number_in(n, cited)]
        if missing:
            problems.append(f"number not in the cited source: {', '.join(missing)}")
        # A SQL result holds values, not prose, so wording is only compared with documents.
        elif all(m.startswith("D") for m in markers) and _overlap(claim, cited) < MIN_OVERLAP:
            problems.append(f"not supported by the cited source: {line[:80]}")
    return problems


def _overlap(claim: str, source: str) -> float:
    words = content_tokens(claim)
    return len(words & content_tokens(source)) / len(words) if words else 1.0


def _number_in(number: str, source: str) -> bool:
    """Match a number after rounding source values to the precision the answer used."""
    decimals = len(number.partition(".")[2])
    return any(round(float(value), decimals) == float(number) for value in numbers(source))
