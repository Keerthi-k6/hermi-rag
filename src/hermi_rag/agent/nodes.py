"""Agent steps. Each takes the state and returns the fields it changed. `graph.py` connects them."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TypedDict

from ..models import Answer, ChatRequest, Citation, RetrievedChunk, Route, SqlResult
from ..observability.recorder import Recorder
from ..ports import LLM, Message, Retriever, SqlExecutor
from ..sql.examples import similar_examples
from ..sql.schema import linked_schema
from ..text import MARKER, split_marker_groups
from .guardrails import grounding_problems, keep_supported, screen_question
from .prompts import (
    CANNOT_ANSWER,
    INSUFFICIENT,
    link_messages,
    render_sql,
    route_messages,
    sql_messages,
    synthesis_messages,
)

SNIPPET_CHARS = 400
REFUSAL_TEXT = {
    "unsafe": "I can't help with that request. I can answer questions about the docs and the retail data.",
    "out_of_scope": "That is outside what I can answer. I cover Apache Spark, Apache Iceberg, Trino "
    "and the sample retail data.",
    "no_evidence": "I couldn't find enough evidence in the docs or the retail data to answer that.",
    "ungrounded": "I drafted an answer but couldn't verify it against the sources, so I'm not showing it.",
}
_FENCE = re.compile(r"^```\w*|```$")
_JSON = re.compile(r"\{.*\}", re.DOTALL)


@dataclass(frozen=True)
class Run:
    request: ChatRequest
    recorder: Recorder


class State(TypedDict, total=False):
    run: Run
    route: Route
    refusal: str
    chunks: list[RetrievedChunk]
    sql: SqlResult | None
    draft: str
    problems: list[str]
    retries: int
    answer: Answer


@dataclass(frozen=True)
class SqlOptions:
    """What the SQL prompt contains. `evals/ablation.py` measures each part."""

    link_schema: bool = False
    rules: bool = False
    examples: int = 0


class Nodes:
    def __init__(
        self,
        llm: LLM,
        retriever: Retriever,
        sql: SqlExecutor,
        max_retries: int = 1,
        sql_options: SqlOptions | None = None,
    ) -> None:
        self._sql_options = sql_options or SqlOptions()
        self._llm = llm
        self._retriever = retriever
        self._sql = sql
        self._max_retries = max_retries

    async def _ask(self, run: Run, task: str, messages: list[Message]) -> str:
        completion = await self._llm.complete(task, messages)
        run.recorder.add_usage(completion.usage)
        return completion.text.strip()

    async def route(self, state: State) -> State:
        run = state["run"]
        question = run.request.question
        async with run.recorder.step("route") as step:
            if screen_question(question):
                route, reason, refusal = Route.REFUSE, "the input screen matched an unsafe pattern", "unsafe"
            else:
                route, reason = parse_route(await self._ask(run, "route", route_messages(question)))
                refusal = "out_of_scope" if route is Route.REFUSE else ""
            step.attributes = {"route": route.value, "reason": reason}
        await run.recorder.emit("route", {"route": route.value, "reason": reason})
        return {"route": route, "refusal": refusal, "retries": 0, "problems": []}

    async def retrieve(self, state: State) -> State:
        run = state["run"]
        request = run.request
        async with run.recorder.step("retrieve") as step:
            chunks = await self._retriever.retrieve(
                request.question, request.top_k, request.mode, request.filters
            )
            step.attributes = {
                "mode": request.mode.value,
                "chunk_ids": [c.chunk.id for c in chunks],
                "scores": [c.scores for c in chunks],
            }
        await run.recorder.emit("retrieval", {"chunks": [c.model_dump(mode="json") for c in chunks]})
        return {"chunks": chunks}

    async def query(self, state: State) -> State:
        """Write and run SQL, giving the model its error message when an attempt fails."""
        run = state["run"]
        question, options = run.request.question, self._sql_options
        result, failed_sql, error = None, "", ""
        schema = self._sql.schema_prompt
        if options.link_schema:
            async with run.recorder.step("link_schema") as step:
                selected = parse_link(await self._ask(run, "link_schema", link_messages(question, schema)))
                schema = linked_schema(selected)
                step.attributes = {"tables": sorted(selected)}
        examples = similar_examples(question, options.examples) if options.examples else ""
        for attempt in range(self._max_retries + 1):
            async with run.recorder.step("sql") as step:
                messages = sql_messages(
                    question, schema, failed_sql, error, rules=options.rules, examples=examples
                )
                sql = _FENCE.sub("", await self._ask(run, "sql", messages)).strip()
                if sql == CANNOT_ANSWER:
                    step.attributes = {"outcome": "the tables cannot answer this"}
                    return {"sql": None}
                result = await self._sql.execute(sql)
                step.attributes = {"sql": result.sql, "rows": result.row_count, "attempt": attempt + 1}
                if result.error:
                    step.status = "retry" if attempt < self._max_retries else "error"
                    step.attributes["error"] = result.error
            if result.error:
                failed_sql, error = sql, result.error
            elif not result.rows and attempt < self._max_retries:
                failed_sql, error = sql, "it returned no rows. Check the joins and filter values."
            else:
                break
        if result is not None:
            await run.recorder.emit("sql", result.model_dump(mode="json"))
        return {"sql": result}

    async def synthesize(self, state: State) -> State:
        run = state["run"]
        chunks, sql = state.get("chunks", []), usable_sql(state)
        # A hybrid question needs both halves. Answering one and hiding the gap would mislead.
        missing_sql = state["route"] in (Route.SQL, Route.HYBRID) and sql is None
        missing_docs = state["route"] in (Route.DOCS, Route.HYBRID) and not chunks
        if missing_sql or missing_docs:
            return {"draft": "", "refusal": "no_evidence"}
        async with run.recorder.step("synthesize") as step:
            messages = synthesis_messages(run.request.question, chunks, sql, state.get("problems", []))
            draft = split_marker_groups(await self._ask(run, "synthesize", messages))
            step.attributes = {"sources": len(chunks) + (sql is not None), "attempt": state["retries"] + 1}
        return {"draft": draft, "refusal": "no_evidence" if INSUFFICIENT in draft.upper() else ""}

    async def guard(self, state: State) -> State:
        run = state["run"]
        async with run.recorder.step("guardrail") as step:
            problems = grounding_problems(state["draft"], source_texts(state), run.request.question)
            step.attributes = {"problems": problems}
            if not problems:
                return {"problems": []}
            if state["retries"] < self._max_retries:
                step.status = "retry"
                return {"problems": problems, "retries": state["retries"] + 1}
            kept = keep_supported(state["draft"], source_texts(state), run.request.question)
            if kept and covers_route(kept, state["route"]):
                step.attributes["dropped_unsupported_sentences"] = True
                return {"problems": [], "draft": kept}
            step.status = "error"
            return {"problems": problems, "refusal": "ungrounded"}

    async def finish(self, state: State) -> State:
        """Build the answer. Text is streamed only here, so nothing unchecked reaches the user."""
        run = state["run"]
        recorder = run.recorder
        refusal = state.get("refusal", "")
        text = REFUSAL_TEXT[refusal] if refusal else state["draft"]
        for piece in re.findall(r"\S+\s*", text):
            await recorder.emit("token", {"text": piece})
        answer = Answer(
            text=text,
            route=state["route"],
            refused=bool(refusal),
            refusal_reason=refusal or None,
            citations=[] if refusal else build_citations(state),
            chunks=state.get("chunks", []),
            sql=state.get("sql"),
            trace=recorder.steps,
            trace_id=recorder.trace_id,
            retries=state["retries"],
            usage=recorder.usage,
            latency_ms=round(recorder.elapsed_ms, 3),
            llm_provider=self._llm.provider,
            llm_model=self._llm.model,
            is_mock=self._llm.is_mock,
        )
        await recorder.emit("final", answer.model_dump(mode="json"))
        return {"answer": answer}


def covers_route(text: str, route: Route) -> bool:
    """A hybrid answer must still cite both a document and the SQL result."""
    kinds = {marker[0] for marker in MARKER.findall(text)}
    return kinds == {"D", "S"} if route is Route.HYBRID else bool(kinds)


def next_after_route(state: State) -> list[str]:
    return {
        Route.DOCS: ["retrieve"],
        Route.SQL: ["query"],
        Route.HYBRID: ["retrieve", "query"],
        Route.REFUSE: ["finish"],
    }[state["route"]]


def next_after_synthesize(state: State) -> str:
    return "finish" if state["refusal"] else "guard"


def next_after_guard(state: State) -> str:
    return "synthesize" if state["problems"] and not state["refusal"] else "finish"


def parse_route(text: str) -> tuple[Route, str]:
    """Fall back to docs when the reply is malformed: it only reads public documents."""
    match = _JSON.search(text)
    try:
        data = json.loads(match.group()) if match else {}
        return Route(data["route"]), str(data.get("reason", ""))[:300]
    except (ValueError, KeyError, TypeError):
        return Route.DOCS, "the router reply was not valid, so the docs were searched"


def parse_link(text: str) -> dict[str, list[str]]:
    """The tables and columns the model chose. A malformed reply gives none, which keeps the full schema."""
    match = _JSON.search(text)
    try:
        data = json.loads(match.group()) if match else {}
    except ValueError:
        return {}
    return {
        str(table): [str(c) for c in columns] for table, columns in data.items() if isinstance(columns, list)
    }


def usable_sql(state: State) -> SqlResult | None:
    result = state.get("sql")
    return result if result is not None and not result.error and result.rows else None


def source_texts(state: State) -> dict[str, str]:
    sources = {f"D{i}": item.chunk.text for i, item in enumerate(state.get("chunks", []), 1)}
    if sql := usable_sql(state):
        sources["S1"] = render_sql(sql)
    return sources


def build_citations(state: State) -> list[Citation]:
    chunks, citations = state.get("chunks", []), []
    for marker in dict.fromkeys(MARKER.findall(state["draft"])):
        if marker == "S1":
            sql = usable_sql(state)
            snippet = sql.sql if sql else ""
            citations.append(Citation(marker=marker, kind="sql", title="Retail database", snippet=snippet))
            continue
        item = chunks[int(marker[1:]) - 1]
        citations.append(
            Citation(
                marker=marker,
                kind="document",
                title=item.chunk.title,
                snippet=item.chunk.text[:SNIPPET_CHARS],
                chunk_id=item.chunk.id,
                doc_id=item.chunk.doc_id,
                section=item.chunk.section,
                score=item.score,
            )
        )
    return citations
