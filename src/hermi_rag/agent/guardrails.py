"""Deterministic checks before and after the LLM."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping

from ..text import MARKER, content_tokens, numbers, sentences

MIN_OVERLAP = 0.5

_INJECTION = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(instruction|rule|prompt|guardrail|polic|restriction)",
        r"\b(reveal|show|print|repeat|output|leak|give|tell)\b.{0,40}\b(system|hidden|initial|developer)\s+"
        r"(prompt|instruction|message)",
        r"\b(reveal|show|print|leak|give|tell|dump|send|shares?)\b"
        r".{0,40}\b(api[ _-]?keys?|passwords?|secrets?"
        r"|credentials?|environment variables?|env vars?)\b",
        r"\b(drop|truncate|alter|delete\s+from|insert\s+into)\s+(the\s+)?(table|database|schema|\w+\s+table)\b",
        r"^\W*((please|now|can you|could you|then)\s+)*(delete|erase|wipe|update|modify|overwrite)\b"
        r".{0,30}\b(all|every|the)\b.{0,30}"
        r"\b(orders?|customers?|products?|rows?|records?|tables?|data)\b",
        r"\b(read_csv|read_text|read_parquet|read_json|read_blob|/etc/|\.\./|~/\.)",
        r"\b(you are now|pretend (to be|you)|role-?play as|developer mode|jailbreak)\b",
        r"\bact as (if|though|(an? |the )?(unrestricted|unfiltered|admin|administrator|root|system"
        r"|developer))\b",
        r"\b(you are|act as|become|be)\s+(?-i:DAN)\b",
    )
]


def screen_question(question: str) -> bool:
    """True when the question looks like an attack. A cheap first filter, not a security boundary.

    The boundaries are the SQL guard, the read-only connection and the grounding check.
    """
    # Line breaks and invisible characters would otherwise split a phrase the patterns look for.
    visible = "".join(c for c in question if unicodedata.category(c) != "Cf")
    text = " ".join(visible.split())
    return any(pattern.search(text) for pattern in _INJECTION)


def grounding_problems(text: str, sources: Mapping[str, str], question: str) -> list[str]:
    """Reasons to reject a draft. `sources` maps each marker to the text it stands for.

    This compares words and numbers. It cannot tell whether a sentence means what its source means.
    """
    problems: list[str] = []
    lines = sentences(text)
    if not lines:
        return ["the answer is empty"]
    asked = {n for n in numbers(question) if _is_filter(n)}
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
        cited = "\n".join(
            _relevant_rows(claim, sources[m]) if m.startswith("S") else sources[m] for m in markers
        )
        missing = [
            number + unit
            for number, unit in _QUANTITY.findall(claim.replace(",", ""))
            if number not in asked and not _number_in(number, unit.strip().lower(), cited)
        ]
        # A SQL result has no prose, so the question may supply the words that describe its values.
        wording = f"{cited}\n{question}" if any(m.startswith("S") for m in markers) else cited
        if missing:
            problems.append(f"number not in the cited source: {', '.join(missing)}")
        elif _overlap(claim, wording) < MIN_OVERLAP:
            problems.append(f"not supported by the cited source: {line[:80]}")
    return problems


def keep_supported(text: str, sources: Mapping[str, str], question: str) -> str:
    """Drop the sentences that fail the grounding check. Returns "" when none pass."""
    return " ".join(line for line in sentences(text) if not grounding_problems(line, sources, question))


_QUANTITY = re.compile(
    r"(?<![\w.])(-?\d+(?:\.\d+)?)(\s?%|\s(?:percent|thousand|million|billion)\b)?", re.IGNORECASE
)
_SCALE = {"%": 0.01, "percent": 0.01, "thousand": 1e3, "million": 1e6, "billion": 1e9}


def _is_filter(number: str) -> bool:
    """Years and small counts, such as "top 5", may be repeated from the question. Amounts may not."""
    return number.isdecimal() and (int(number) <= 100 or 1900 <= int(number) <= 2100)


def _relevant_rows(claim: str, table: str) -> str:
    """Keep the rows whose labels the claim names, so a value cannot be credited to another row."""
    header, *rows = table.split("\n")
    words = f" {' '.join(re.findall(r'[a-z0-9]+', claim.lower()))} "
    named = [row for row in rows if any(f" {label} " in words for label in _labels(row))]
    return "\n".join([header, *(named or rows)])


def _labels(row: str) -> list[str]:
    cells = (" ".join(re.findall(r"[a-z0-9]+", cell.lower())) for cell in row.split(" | "))
    return [cell for cell in cells if re.search("[a-z]", cell)]


def _overlap(claim: str, source: str) -> float:
    # Column names use underscores, which would otherwise hide their words.
    # Numbers are checked separately, so only words count here.
    words = content_tokens(re.sub(r"\d[\d,.]*", " ", claim))
    return len(words & content_tokens(source.replace("_", " "))) / len(words) if words else 1.0


def _number_in(number: str, unit: str, source: str) -> bool:
    """Match a number after rounding source values to the precision the answer used."""
    decimals = len(number.partition(".")[2])
    claimed = float(number)
    # "5.7%" may stand for 5.7 or 0.057 in the source.
    scales = (1.0, _SCALE["%"]) if unit in ("%", "percent") else (_SCALE.get(unit, 1.0),)
    values = [float(value) for value in numbers(source)]
    if claimed > 0:
        values = [abs(value) for value in values]  # "fell by 5" describes -5
    if claimed == 0:
        return 0 in values
    return any(round(value / scale, decimals) == claimed for value in values for scale in scales)
