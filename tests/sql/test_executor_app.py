"""Executor tests against a real DuckDB file. They need the `app` extra and fail without it."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest

from data_rag_agent.sql import SCHEMA_PROMPT, DuckDBExecutor
from data_rag_agent.sql.generate import build_database, generate_retail_data

pytestmark = pytest.mark.app

SLOW_QUERY = """
SELECT COUNT(*) FROM order_items a, order_items b, order_items c
WHERE a.quantity * b.unit_price + c.unit_price > a.unit_price * c.quantity + b.quantity
"""


@pytest.fixture(scope="module")
def database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("retail") / "retail.duckdb"
    build_database(path)
    return path


@pytest.fixture
def executor(database: Path) -> Iterator[DuckDBExecutor]:
    instance = DuckDBExecutor(database, max_rows=20)
    yield instance
    instance.close()


async def test_revenue_matches_python(executor: DuckDBExecutor) -> None:
    data = generate_retail_data()
    completed = {order[0] for order in data["orders"] if order[4] == "completed"}
    categories = {product[0]: product[2] for product in data["products"]}
    expected: dict[str, Decimal] = defaultdict(Decimal)
    for _, order_id, product_id, quantity, unit_price, discount in data["order_items"]:
        if order_id in completed:
            expected[categories[product_id]] += quantity * unit_price * (1 - discount)

    result = await executor.execute(
        """
        SELECT p.category, SUM(oi.quantity * oi.unit_price * (1 - oi.discount)) AS revenue
        FROM order_items oi JOIN orders o USING (order_id) JOIN products p USING (product_id)
        WHERE o.status = 'completed' GROUP BY p.category ORDER BY p.category
        """
    )

    assert result.error is None
    assert result.columns == ["category", "revenue"]
    assert [row[0] for row in result.rows] == sorted(expected)
    assert [row[1] for row in result.rows] == pytest.approx([float(expected[c]) for c in sorted(expected)])


async def test_every_table_is_loaded(executor: DuckDBExecutor) -> None:
    for name, rows in generate_retail_data().items():
        result = await executor.execute(f"SELECT COUNT(*) FROM {name}")
        assert result.rows == [[len(rows)]], result.error


async def test_values_are_json_safe(executor: DuckDBExecutor) -> None:
    result = await executor.execute(
        "SELECT DATE '2024-02-29' AS d, CAST(1.25 AS DECIMAL(10, 2)) AS n, NULL AS empty, "
        "CAST('nan' AS DOUBLE) AS nan, INTERVAL 1 DAY AS i, TRUE AS b"
    )
    assert result.error is None
    assert result.rows[0][:4] == ["2024-02-29", 1.25, None, None]
    assert result.rows[0][5] is True
    json.dumps(result.rows, allow_nan=False)


async def test_row_limit_sets_truncated(executor: DuckDBExecutor) -> None:
    result = await executor.execute("SELECT order_id FROM orders ORDER BY order_id LIMIT 5000")
    assert result.error is None
    assert [row[0] for row in result.rows] == list(range(1, 21))
    assert result.row_count == 20
    assert result.truncated


async def test_exact_row_limit_is_not_truncated(executor: DuckDBExecutor) -> None:
    result = await executor.execute("SELECT order_id FROM orders LIMIT 20")
    assert result.row_count == 20
    assert not result.truncated


async def test_large_cell_is_cut(executor: DuckDBExecutor) -> None:
    result = await executor.execute("SELECT STRING_AGG(full_name, ',') FROM customers")
    assert result.error is None
    assert len(result.rows[0][0]) == 2000
    assert result.truncated


async def test_guard_rejection_is_reported(executor: DuckDBExecutor) -> None:
    result = await executor.execute("DROP TABLE orders")
    assert result.error == "Query rejected: Only SELECT statements are allowed"
    assert result.rows == []


async def test_binder_error_is_reported_without_the_path(executor: DuckDBExecutor, database: Path) -> None:
    result = await executor.execute("SELECT full_name FROM orders")
    assert result.error is not None
    assert "full_name" in result.error
    assert str(database) not in result.error


async def test_timeout_interrupts_and_executor_recovers(database: Path) -> None:
    executor = DuckDBExecutor(database, timeout_seconds=0.3)
    try:
        result = await executor.execute(SLOW_QUERY)
        assert result.error == "Query timed out"
        assert result.elapsed_ms < 5000
        assert (await executor.execute("SELECT COUNT(*) FROM stores")).rows == [[12]]
    finally:
        executor.close()


async def test_timeout_does_not_affect_other_queries(database: Path) -> None:
    executor = DuckDBExecutor(database, timeout_seconds=1.0)
    try:
        slow, *fast = await asyncio.gather(
            executor.execute(SLOW_QUERY),
            *(executor.execute(f"SELECT order_id FROM orders WHERE order_id = {i}") for i in range(1, 9)),
        )
        assert slow.error == "Query timed out"
        assert [result.rows for result in fast] == [[[i]] for i in range(1, 9)]
    finally:
        executor.close()


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "CREATE TABLE t (x INTEGER)",
        "INSERT INTO stores VALUES (99, 'x', 'North', 'online')",
    ],
)
def test_connection_is_read_only_without_the_guard(executor: DuckDBExecutor, sql: str) -> None:
    import duckdb

    with pytest.raises(duckdb.Error, match="read-only"):
        executor._connection.cursor().execute(sql)


@pytest.mark.parametrize(
    "template",
    [
        "SELECT * FROM read_csv('{path}')",
        "SELECT * FROM read_text('{path}')",
        "SELECT * FROM '{path}'",
        "COPY stores TO '{path}.out'",
        "ATTACH '{path}.duckdb' AS other",
    ],
)
def test_external_access_is_blocked_without_the_guard(
    executor: DuckDBExecutor, tmp_path: Path, template: str
) -> None:
    import duckdb

    path = tmp_path / "secret.csv"
    path.write_text("a\n1\n")
    with pytest.raises(duckdb.Error):
        executor._connection.cursor().execute(template.format(path=path)).fetchall()
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "sql",
    ["SET enable_external_access = true", "SET memory_limit = '64GB'", "SET lock_configuration = false"],
)
def test_settings_are_locked_without_the_guard(executor: DuckDBExecutor, sql: str) -> None:
    import duckdb

    with pytest.raises(duckdb.Error):
        executor._connection.cursor().execute(sql)


def test_missing_database_is_not_created(tmp_path: Path) -> None:
    import duckdb

    with pytest.raises(duckdb.Error):
        DuckDBExecutor(tmp_path / "missing.duckdb")
    assert not list(tmp_path.iterdir())


def test_schema_prompt(executor: DuckDBExecutor) -> None:
    assert executor.schema_prompt == SCHEMA_PROMPT
