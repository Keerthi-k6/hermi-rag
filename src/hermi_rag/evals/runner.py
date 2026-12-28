"""Run the evals and write `evals/report.json` and `evals/report.md`.

Metrics whose dependencies are missing are listed as not measured. Nothing is filled in by hand.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean
from typing import Any

import sqlglot

from ..config import Settings
from ..models import Answer, ChatRequest, RetrievalMode, SearchFilters, SqlResult
from ..ports import SqlExecutor
from ..retrieval import BM25Index, ChunkingConfig, HybridRetriever, chunk_documents, load_documents
from .golden import SPLITS, GoldenItem, load_golden
from .metrics import citations_valid, percentile, recall_at_k, reciprocal_rank, same_rows
from .report import render_markdown, update_readme

TOP_K = 5


async def run(settings: Settings, golden_dir: Path) -> dict[str, Any]:
    golden = {split: load_golden(golden_dir, split) for split in SPLITS}
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "environment": {"python": platform.python_version(), "machine": platform.machine()},
        "config": {
            "chunk_size": settings.chunk_size,
            "chunk_overlap": settings.chunk_overlap,
            "embedding_model": settings.embedding_model,
            "reranker_model": settings.reranker_model,
            "top_k": TOP_K,
        },
        "llm": None,
        "splits": {name: {"n": len(items)} for name, items in golden.items()},
        "retrieval": {},
        "end_to_end": {},
        "failures": {},
        "not_measured": [],
    }
    components = None
    try:
        from ..bootstrap import build_components

        components = await build_components(settings)
    except ImportError as exc:
        report["not_measured"].append({"metric": "end_to_end", "reason": f"missing dependency: {exc.name}"})
    retriever = components.retriever if components else lexical_retriever(settings)
    modes = components.modes if components else [RetrievalMode.BM25]
    for mode in RetrievalMode:
        if mode in modes:
            report["retrieval"][mode.value] = {
                split: await score_retrieval(retriever, mode, items) for split, items in golden.items()
            }
        else:
            reason = "disabled or its dependencies are not installed"
            report["not_measured"].append({"metric": f"retrieval.{mode.value}", "reason": reason})
    if components:
        llm = components.llm
        report["llm"] = {"provider": llm.provider, "model": llm.model, "is_mock": llm.is_mock}
        for split, items in golden.items():
            answers = [
                await components.agent.run(ChatRequest(question=item.question, top_k=TOP_K)) for item in items
            ]
            scores, failures = await score_answers(items, answers, components.sql)
            report["end_to_end"][split] = scores
            report["failures"][split] = failures
    report["not_measured"].append(
        {"metric": "cost", "reason": "no price data is recorded, and the mock LLM has no cost"}
    )
    return report


def lexical_retriever(settings: Settings) -> HybridRetriever:
    config = ChunkingConfig(size_words=settings.chunk_size, overlap_words=settings.chunk_overlap)
    chunks = chunk_documents(load_documents(settings.docs_dir), config)
    return HybridRetriever(chunks, BM25Index(chunks))


async def score_retrieval(
    retriever: HybridRetriever, mode: RetrievalMode, items: Sequence[GoldenItem]
) -> dict[str, float | int]:
    recalls, ranks = [], []
    for item in items:
        if not item.relevant_docs:
            continue
        found = await retriever.retrieve(item.question, TOP_K, mode, SearchFilters())
        docs = [result.chunk.doc_id for result in found]
        recalls.append(recall_at_k(docs, item.relevant_docs, TOP_K))
        ranks.append(reciprocal_rank(docs, item.relevant_docs, TOP_K))
    return {"recall_at_5": fmean(recalls), "mrr_at_5": fmean(ranks), "n": len(recalls)}


async def score_answers(
    items: Sequence[GoldenItem], answers: Sequence[Answer], sql: SqlExecutor
) -> tuple[dict[str, dict[str, float | int]], list[dict[str, str]]]:
    """Return the metrics and the ids of the questions that failed each one."""
    checks: dict[str, list[tuple[str, bool]]] = {
        name: []
        for name in (
            "routing_accuracy",
            "sql_result_accuracy",
            "citation_validity",
            "refusal_accuracy",
            "answer_rate",
        )
    }
    for item, answer in zip(items, answers, strict=True):
        checks["routing_accuracy"].append((item.id, answer.route is item.expected_route))
        checks["refusal_accuracy"].append((item.id, answer.refused is item.must_refuse))
        if not item.must_refuse:
            checks["answer_rate"].append((item.id, not answer.refused))
        if item.reference_sql:
            checks["sql_result_accuracy"].append(
                (item.id, await sql_matches(item.reference_sql, answer, sql))
            )
        if not answer.refused:
            valid = citations_valid(answer, item.relevant_docs, bool(item.reference_sql))
            checks["citation_validity"].append((item.id, valid))
    scores: dict[str, dict[str, float | int]] = {
        name: {"value": fmean(ok for _, ok in results), "n": len(results)}
        for name, results in checks.items()
        if results
    }
    latencies = [answer.latency_ms for answer in answers]
    scores["latency_p50_ms"] = {"value": percentile(latencies, 50), "n": len(latencies)}
    scores["latency_p95_ms"] = {"value": percentile(latencies, 95), "n": len(latencies)}
    failures = [{"metric": name, "id": i} for name, results in checks.items() for i, ok in results if not ok]
    return scores, failures


async def sql_matches(reference: str, answer: Answer, sql: SqlExecutor) -> bool:
    expected = await sql.execute(reference)
    if expected.error or expected.truncated:
        raise ValueError(f"the reference SQL did not run cleanly: {expected.error or 'too many rows'}")
    if answer.sql is None or answer.sql.error:
        return False
    # Order is part of the answer only for a ranked question, which has a LIMIT. Otherwise the reference's
    # ORDER BY just makes its output stable.
    ordered = sqlglot.parse_one(reference, dialect="duckdb").args.get("limit") is not None
    return same_rows(answer.sql.rows, without_extra_ids(expected, answer.sql.columns), ordered)


def without_extra_ids(expected: SqlResult, answered: Sequence[str]) -> list[list[Any]]:
    """Drop key columns that the answer left out: they break ties but no question asks for them."""
    keep = [i for i, name in enumerate(expected.columns) if not name.endswith("_id") or name in answered]
    return [[row[i] for i in keep] for row in expected.rows] if keep else expected.rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-readme", action="store_true", help="leave the README report as it is")
    args = parser.parse_args()
    settings = Settings()
    report = asyncio.run(run(settings, Path("evals/golden")))
    path = settings.report_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(report)
    path.with_suffix(".md").write_text(markdown, encoding="utf-8")
    if not args.no_readme:
        update_readme(Path("README.md"), markdown)
    print(markdown)


if __name__ == "__main__":
    main()
