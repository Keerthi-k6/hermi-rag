"""Deterministic stand-in for an LLM: keyword routing, template SQL and extractive answers.

It lets the app, tests and evals run without a key. It does not measure real answer quality.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from html import unescape

from ..agent.prompts import INSUFFICIENT
from ..ports import Completion, Message
from ..text import content_tokens, sentences, stem
from .http import estimate_usage
from .mock_sql import write_sql

MAX_SENTENCES = 3
MIN_MATCH = 0.34
MAX_SQL_ROWS = 12

_RETAIL = re.compile(
    r"\b(orders?|revenue|sales|sold|sell|customers?|shoppers?|products?|stores?|returns?|returned|discounts?"
    r"|categor(y|ies)|regions?|segments?|channels?|units|purchas\w+|spen[dt]\w*)\b",
    re.I,
)
_QUANTITY = re.compile(
    r"\b(how many|how much|total|average|avg|mean|top|highest|lowest|largest|smallest|most|least|fewest|best"
    r"|worst|count|number of|share|fraction|percent\w*|rate|per|by|each|which|list|rank\w*|sum)\b",
    re.I,
)
_CONCEPT = re.compile(
    r"\b(spark|trino|executors?|drivers?|joins?|spill\w*|merge\w*|pushdown|broadcast\w*|serializ\w*"
    r"|batch\w*|stream\w*|cdc|change data capture|parquet|column\w*|partition\w*|compaction|iceberg|delta"
    r"|snapshot\w*|schema|data quality|orchestrat\w*|dag|idempoten\w*|backfill\w*|scd|dimension\w*"
    r"|pipeline\w*|consensus|raft|paxos|quorum\w*|cap|consisten\w*|availability|replica\w*|shard\w*|hash\w*|exactly.once"
    r"|at.least.once|deliver\w*|clocks?|ordering|backpressure|retry|retries|latency|leader\w*|followers?|kafka"
    r"|distributed|nodes?|cluster\w*|features?|leakage|training|models?|precision|recall|auc|calibrat\w*"
    r"|embedding\w*|vectors?|nearest|rag|retriev\w*|chunk\w*|rerank\w*|drift\w*|monitor\w*|warehouse\w*|etl|elt"
    r"|events?|watermark\w*|duplicat\w*|dedup\w*|index\w*|transaction\w*|lakehouse|file sizes?|files?"
    r"|tables?|buckets?|databases?|servers?|cach\w+|keys?|lookups?|nightly|jobs?|real.time|sync\w*|loads?"
    r"|outage\w*|clients?|records?|data ?cent(re|er)s?|stale|scor(e|es|ing)|predict\w*|classif\w*|accura\w*"
    r"|search\w*|semantic|data|metrics?|labels?|storage|writes|reads|queries|query|restart\w*)\b",
    re.I,
)
_FOLLOW_UP = re.compile(r"\band\b.{0,40}\b(what|how should|how would|why|would|should)\b", re.I)
_SOURCE = re.compile(r'<source id="(\w+)" title="([^"]*)">(.*?)</source>', re.S)
_QUESTION = re.compile(r"<question>(.*?)</question>", re.S)


class MockLLM:
    provider = "mock"
    model = "mock-extractive"
    is_mock = True

    async def complete(self, task: str, messages: Sequence[Message]) -> Completion:
        prompt = next(m.content for m in messages if m.role == "user")
        text = _TASKS[task](prompt)
        return Completion(text=text, usage=estimate_usage(messages, text))


def route(question: str) -> str:
    retail = bool(_RETAIL.search(question) and _QUANTITY.search(question))
    concept = bool(_CONCEPT.search(question))
    # A second clause that asks for an explanation makes a retail question hybrid.
    if retail and (concept or _FOLLOW_UP.search(question)):
        name = "hybrid"
    elif retail:
        name = "sql"
    elif concept:
        name = "docs"
    else:
        name = "refuse"
    return json.dumps({"route": name, "reason": f"keyword match: retail={retail}, concept={concept}"})


def synthesize(prompt: str) -> str:
    match = _QUESTION.search(prompt)
    question = unescape(match.group(1)) if match else ""
    documents: list[tuple[str, str, str]] = []
    answer: list[str] = []
    for marker, title, body in _SOURCE.findall(prompt):
        if marker.startswith("S"):
            answer += _describe_rows(marker, unescape(body))
        else:
            documents.append((marker, unescape(title), unescape(body)))
    if documents:
        extracted = _extract(question, documents)
        if not extracted:
            return INSUFFICIENT
        answer = extracted + answer
    return " ".join(answer) or INSUFFICIENT


def _extract(question: str, documents: list[tuple[str, str, str]]) -> list[str]:
    """Quote the sentences that share the most words with the question."""
    wanted = {t for t in content_tokens(question) if t not in _GENERIC}
    if not wanted:
        return []
    scored: list[tuple[float, int, int, str]] = []
    for order, (marker, title, body) in enumerate(documents):
        title_words = content_tokens(title)
        # The docs are hard-wrapped, so a single line break does not end a sentence.
        for line in sentences(re.sub(r"(?<!\n)\n(?!\n)", " ", body)):
            if not line.endswith(".") or len(line) < 40:
                continue
            words = content_tokens(line)
            # The heading gives context to a sentence that says "it", but counts for less than the sentence.
            score = (len(wanted & words) + 0.5 * len(wanted & (title_words - words))) / len(wanted)
            scored.append((-score, order, len(scored), f"{line[:-1]} [{marker}]."))
    best = sorted(scored)[:MAX_SENTENCES]
    if not best or -best[0][0] < MIN_MATCH:
        return []
    return [text for score, _, _, text in best if -score >= MIN_MATCH / 2]


def _describe_rows(marker: str, table: str) -> list[str]:
    header, *rows = [line.split(" | ") for line in table.split("\n")]
    described = []
    for row in rows[:MAX_SQL_ROWS]:
        if len(row) == len(header):
            pairs = ", ".join(
                f"{name.replace('_', ' ')}: {value}" for name, value in zip(header, row, strict=True)
            )
            described.append(f"{pairs} [{marker}].")
    return described


_GENERIC = {
    stem(word)
    for word in (
        *("difference", "explain", "work", "happen", "make", "need", "want"),
        *("get", "help", "mean", "good", "way", "does"),
    )
}


def link_schema(prompt: str) -> str:
    """Choose nothing, which keeps the full schema."""
    return "{}"


_TASKS = {"route": route, "sql": write_sql, "synthesize": synthesize, "link_schema": link_schema}
