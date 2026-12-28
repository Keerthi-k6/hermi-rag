"""The worked examples must run, and must not give away an evaluation question."""

from pathlib import Path

import pytest
import yaml

from hermi_rag.config import Settings
from hermi_rag.sql.examples import EXAMPLES, similar_examples
from hermi_rag.sql.executor import DuckDBExecutor
from hermi_rag.sql.schema import SCHEMA_PROMPT, linked_schema
from hermi_rag.text import content_tokens

EVALS = Path(__file__).resolve().parents[2] / "evals"
QUESTIONS = [
    item
    for path in [*EVALS.glob("sql/*.yaml"), *EVALS.glob("golden/*.yaml")]
    for item in yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if item.get("reference_sql")
]


@pytest.mark.parametrize(("question", "sql"), EXAMPLES, ids=lambda value: value[:30])
def test_example_runs_and_is_not_an_evaluation_question(question: str, sql: str) -> None:
    result = DuckDBExecutor(Settings(_env_file=None).db_path).execute_sync(sql)
    assert not result.error and result.rows
    words = set(content_tokens(question))
    for item in QUESTIONS:
        other = set(content_tokens(item["question"]))
        assert len(words & other) / len(words | other) <= 0.6, item["id"]


def test_most_similar_example_comes_first() -> None:
    text = similar_examples("Which corporate customers spent the most?", 2)
    assert text.startswith("Question: Which four corporate customers")
    assert text.count("SQL:") == 2


def test_linked_schema_keeps_keys_and_drops_the_rest() -> None:
    text = linked_schema({"orders": ["status"], "nonsense": ["x"]})
    assert "status" in text and "store_id" in text and "order_date:" not in text
    assert "returns(" not in text


def test_linking_nothing_valid_keeps_the_whole_schema() -> None:
    assert linked_schema({"nonsense": ["x"]}) == SCHEMA_PROMPT
