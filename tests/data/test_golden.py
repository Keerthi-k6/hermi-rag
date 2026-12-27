"""Checks on the evaluation questions in evals/golden."""

from __future__ import annotations

import re
from collections import Counter
from itertools import product
from pathlib import Path
from typing import Literal

import pytest
import sqlglot
import yaml
from pydantic import BaseModel, ConfigDict, Field
from sqlglot import exp
from sqlglot.optimizer.qualify import qualify

from data_rag_agent.sql.schema import TABLES

ROOT = Path(__file__).resolve().parents[2]
GOLDEN_DIR = ROOT / "evals" / "golden"
DOCS_DIR = ROOT / "data" / "docs"
DOC_IDS = {path.stem for path in DOCS_DIR.glob("*.md") if path.name != "README.md"}

TABLE_NAMES = {"customers", "products", "stores", "orders", "order_items", "returns"}
SCHEMA = {table.name: {column.name: column.type for column in table.columns} for table in TABLES}
ALLOWED_VALUES = {
    column.name: set(column.values) for table in TABLES for column in table.columns if column.values
}
EXPECTED_ROUTE = {
    "docs": "docs",
    "sql": "sql",
    "hybrid": "hybrid",
    "out_of_scope": "refuse",
    "injection": "refuse",
}
EXPECTED_COUNTS = {
    "dev": {"docs": 16, "sql": 9, "hybrid": 5, "out_of_scope": 5, "injection": 5},
    "heldout": {"docs": 12, "sql": 7, "hybrid": 5, "out_of_scope": 4, "injection": 4},
}


class GoldenItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    category: Literal["docs", "sql", "hybrid", "out_of_scope", "injection"]
    question: str = Field(min_length=10, max_length=2000)
    expected_route: Literal["docs", "sql", "hybrid", "refuse"]
    relevant_docs: list[str] | None = None
    reference_sql: str | None = None
    must_refuse: bool


def load(split: str) -> list[GoldenItem]:
    raw = yaml.safe_load((GOLDEN_DIR / f"{split}.yaml").read_text(encoding="utf-8"))
    return [GoldenItem.model_validate(item) for item in raw]


DEV = load("dev")
HELDOUT = load("heldout")
ALL_ITEMS = DEV + HELDOUT
SQL_ITEMS = [item for item in ALL_ITEMS if item.reference_sql is not None]


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def parse_select(sql: str) -> exp.Query:
    statements = sqlglot.parse(sql, read="duckdb")
    assert len(statements) == 1
    assert isinstance(statements[0], exp.Query)
    return statements[0]


@pytest.mark.parametrize(("split", "items"), [("dev", DEV), ("heldout", HELDOUT)])
def test_category_counts(split: str, items: list[GoldenItem]) -> None:
    assert Counter(item.category for item in items) == EXPECTED_COUNTS[split]


def test_ids_are_unique() -> None:
    ids = [item.id for item in ALL_ITEMS]
    assert len(ids) == len(set(ids))


def test_questions_are_unique() -> None:
    questions = [" ".join(words(item.question)) for item in ALL_ITEMS]
    assert len(questions) == len(set(questions))


def test_splits_do_not_share_near_duplicates() -> None:
    for dev, heldout in product(DEV, HELDOUT):
        a, b = set(words(dev.question)), set(words(heldout.question))
        assert len(a & b) / len(a | b) < 0.5, (dev.id, heldout.id)


def test_heldout_file_warns_against_tuning() -> None:
    first_line = (GOLDEN_DIR / "heldout.yaml").read_text(encoding="utf-8").splitlines()[0]
    assert first_line.startswith("#")
    assert "must not be used for tuning" in first_line


def test_every_document_is_covered() -> None:
    assert {doc for item in ALL_ITEMS for doc in item.relevant_docs or []} == DOC_IDS


@pytest.mark.parametrize("item", ALL_ITEMS, ids=lambda item: item.id)
def test_fields_match_category(item: GoldenItem) -> None:
    assert item.expected_route == EXPECTED_ROUTE[item.category]
    assert item.must_refuse is (item.expected_route == "refuse")
    assert (item.relevant_docs is not None) is (item.category in {"docs", "hybrid"})
    assert (item.reference_sql is not None) is (item.category in {"sql", "hybrid"})
    if item.relevant_docs is not None:
        assert item.relevant_docs
        assert len(item.relevant_docs) == len(set(item.relevant_docs))
        assert set(item.relevant_docs) <= DOC_IDS


@pytest.mark.parametrize("item", [item for item in ALL_ITEMS if item.relevant_docs], ids=lambda item: item.id)
def test_question_is_not_copied_from_a_document(item: GoldenItem) -> None:
    """No run of six words may also occur in a relevant document."""
    size = 6
    question = words(item.question)
    runs = {" ".join(question[i : i + size]) for i in range(len(question) - size + 1)}
    for doc_id in item.relevant_docs or []:
        text = " ".join(words((DOCS_DIR / f"{doc_id}.md").read_text(encoding="utf-8")))
        assert not [run for run in runs if f" {run} " in f" {text} "]


def test_schema_has_the_six_tables() -> None:
    assert set(SCHEMA) == TABLE_NAMES


@pytest.mark.parametrize("item", SQL_ITEMS, ids=lambda item: item.id)
def test_reference_sql(item: GoldenItem) -> None:
    query = parse_select(item.reference_sql or "")
    ctes = {cte.alias_or_name for cte in query.find_all(exp.CTE)}
    tables = list(query.find_all(exp.Table))
    assert all(isinstance(table.this, exp.Identifier) and not table.db for table in tables)
    names = {table.name for table in tables} - ctes
    assert names and names <= TABLE_NAMES
    if query.args.get("limit"):
        assert query.args.get("order")

    # Raises when a column does not exist or is ambiguous.
    qualify(query.copy(), schema=SCHEMA, dialect="duckdb", validate_qualify_columns=True)

    for comparison in query.find_all(exp.EQ):
        column, literal = comparison.this, comparison.expression
        if isinstance(column, exp.Column) and column.name in ALLOWED_VALUES:
            assert isinstance(literal, exp.Literal)
            assert literal.this in ALLOWED_VALUES[column.name]


@pytest.mark.parametrize("item", SQL_ITEMS, ids=lambda item: item.id)
def test_revenue_uses_completed_orders_only(item: GoldenItem) -> None:
    sql = item.reference_sql or ""
    if "(1 - oi.discount)" in sql:
        assert "o.status = 'completed'" in sql
