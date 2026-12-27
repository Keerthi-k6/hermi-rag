from pathlib import Path

import pytest

from data_rag_agent.evals.metrics import citations_valid, percentile, recall_at_k, reciprocal_rank, same_rows
from data_rag_agent.evals.report import render_markdown, update_readme
from data_rag_agent.models import Answer, Citation, Route


def test_recall_counts_each_document_once_and_stops_at_k() -> None:
    assert recall_at_k(["a", "a", "b"], ["a", "c"]) == 0.5
    assert recall_at_k(["x"] * 5 + ["a"], ["a"]) == 0
    with pytest.raises(ValueError):
        recall_at_k(["a"], [])


def test_reciprocal_rank() -> None:
    assert reciprocal_rank(["x", "a", "a"], ["a"]) == 0.5
    assert reciprocal_rank(["x"], ["a"]) == 0


def test_percentile_is_a_measured_value() -> None:
    values = [float(v) for v in range(1, 21)]
    assert percentile(values, 50) == 10
    assert percentile(values, 95) == 19
    assert percentile([7.0], 95) == 7


@pytest.mark.parametrize(
    ("actual", "expected", "ordered", "same"),
    [
        ([["a", 1]], [["a", 1.001]], True, True),
        ([["a", 1]], [[1, "a"]], True, True),
        ([["a", 1], ["b", 2]], [["b", 2], ["a", 1]], False, True),
        ([["a", 1], ["b", 2]], [["b", 2], ["a", 1]], True, False),
        ([["a", 1]], [["a", 1], ["a", 1]], False, False),
        ([["a", 1.0]], [["a", 1.02]], False, False),
        ([[None]], [[0]], False, False),
        ([[0.0569]], [[0.0630]], False, False),
        ([[0.06301]], [[0.06303]], False, True),
    ],
)
def test_same_rows(
    actual: list[list[object]], expected: list[list[object]], ordered: bool, same: bool
) -> None:
    assert same_rows(actual, expected, ordered) is same


def test_citations_are_judged_against_the_labels() -> None:
    def answer(*citations: Citation) -> Answer:
        return Answer(text="t", route=Route.HYBRID, citations=list(citations))

    doc = Citation(marker="D1", kind="document", title="t", snippet="s", doc_id="raft")
    sql = Citation(marker="S1", kind="sql", title="t", snippet="s")
    assert citations_valid(answer(doc), ["raft"], needs_sql=False)
    assert not citations_valid(answer(doc), ["kafka"], needs_sql=False)
    assert not citations_valid(answer(doc), ["raft"], needs_sql=True)
    assert citations_valid(answer(doc, sql), ["raft"], needs_sql=True)
    assert not citations_valid(answer(), [], needs_sql=False)


def test_report_labels_the_mock_and_lists_missing_metrics() -> None:
    report = {
        "generated_at": "now",
        "splits": {"dev": {"n": 1}},
        "config": {"chunk_size": 1, "chunk_overlap": 0},
        "llm": {"provider": "mock", "model": "m", "is_mock": True},
        "retrieval": {"bm25": {"dev": {"recall_at_5": 0.5, "mrr_at_5": 0.25, "n": 2}}},
        "end_to_end": {"dev": {"routing_accuracy": {"value": 1.0, "n": 1}}},
        "not_measured": [{"metric": "cost", "reason": "mock"}],
    }
    text = render_markdown(report)
    assert "**mock**" in text
    assert "| bm25 | dev | 0.500 | 0.250 | 2 |" in text
    assert "- `cost`: mock" in text


def test_readme_block_is_replaced_and_the_rest_is_kept(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("top\n<!-- evals:start -->\nold\n<!-- evals:end -->\nbottom\n")
    update_readme(readme, "# Eval report\n\n## Retrieval\n\nnew\n")
    text = readme.read_text()
    assert text.startswith("top\n")
    assert text.endswith("\nbottom\n")
    assert "old" not in text
    assert "new" in text
