"""The prompt describes everything the guard allows."""

from __future__ import annotations

import sqlglot
from sqlglot import exp

from data_rag_agent.sql.schema import DDL, REVENUE_EXPRESSION, SCHEMA_PROMPT, TABLES


def test_prompt_lists_every_table_column_and_value() -> None:
    for table in TABLES:
        assert f"{table.name}: " in SCHEMA_PROMPT
        for column in table.columns:
            assert f"  {column.name} {column.type}: " in SCHEMA_PROMPT
            assert all(f"'{value}'" in SCHEMA_PROMPT for value in column.values)


def test_prompt_defines_revenue() -> None:
    assert REVENUE_EXPRESSION == "quantity * unit_price * (1 - discount)"
    assert REVENUE_EXPRESSION in SCHEMA_PROMPT
    assert "status = 'completed' only" in SCHEMA_PROMPT


def test_ddl_creates_the_documented_tables() -> None:
    created = {}
    for statement in DDL:
        tree = sqlglot.parse_one(statement, read="duckdb")
        assert isinstance(tree, exp.Create)
        created[tree.this.this.name] = [column.name for column in tree.find_all(exp.ColumnDef)]
    assert created == {table.name: [column.name for column in table.columns] for table in TABLES}
