"""The generated rows are deterministic, consistent and use only documented values."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from data_rag_agent.sql.generate import RetailData, generate_retail_data, main
from data_rag_agent.sql.schema import TABLES

COLUMN_INDEX = {table.name: {c.name: i for i, c in enumerate(table.columns)} for table in TABLES}


@pytest.fixture(scope="module")
def data() -> RetailData:
    return generate_retail_data()


def column(data: RetailData, table: str, name: str) -> list[Any]:
    index = COLUMN_INDEX[table][name]
    return [row[index] for row in data[table]]


def test_same_seed_gives_same_rows(data: RetailData) -> None:
    assert generate_retail_data() == data


def test_different_seed_gives_different_rows(data: RetailData) -> None:
    assert generate_retail_data(seed=7) != data


def test_row_counts_and_widths(data: RetailData) -> None:
    counts = {name: len(rows) for name, rows in data.items()}
    assert counts["customers"] == 500
    assert counts["products"] == 60
    assert counts["stores"] == 12
    assert counts["orders"] == 5000
    assert counts["order_items"] > 5000
    assert counts["returns"] > 100
    for table in TABLES:
        assert {len(row) for row in data[table.name]} == {len(table.columns)}


@pytest.mark.parametrize("table", TABLES, ids=lambda table: table.name)
def test_primary_keys_are_unique(data: RetailData, table: Any) -> None:
    keys = [row[0] for row in data[table.name]]
    assert len(set(keys)) == len(keys)


@pytest.mark.parametrize(
    ("child", "parent", "key"),
    [
        ("orders", "customers", "customer_id"),
        ("orders", "stores", "store_id"),
        ("order_items", "orders", "order_id"),
        ("order_items", "products", "product_id"),
        ("returns", "order_items", "order_item_id"),
    ],
)
def test_foreign_keys_resolve(data: RetailData, child: str, parent: str, key: str) -> None:
    assert set(column(data, child, key)) <= set(column(data, parent, key))


def value_sets() -> Iterator[Any]:
    for table in TABLES:
        for item in table.columns:
            if item.values:
                yield pytest.param(table.name, item.name, item.values, id=f"{table.name}.{item.name}")


@pytest.mark.parametrize(("table", "name", "values"), list(value_sets()))
def test_every_documented_value_is_used_and_no_other(
    data: RetailData, table: str, name: str, values: tuple[str, ...]
) -> None:
    assert set(column(data, table, name)) == set(values)


def test_amounts_are_in_range(data: RetailData) -> None:
    assert all(price > 0 for price in column(data, "products", "unit_price"))
    assert all(price > 0 for price in column(data, "order_items", "unit_price"))
    assert all(quantity >= 1 for quantity in column(data, "order_items", "quantity"))
    assert all(Decimal(0) <= value < 1 for value in column(data, "order_items", "discount"))


def test_dates_are_consistent(data: RetailData) -> None:
    signup = dict(
        zip(column(data, "customers", "customer_id"), column(data, "customers", "signup_date"), strict=True)
    )
    for _, customer_id, _, order_date, _ in data["orders"]:
        assert date(2024, 1, 1) <= order_date <= date(2025, 12, 31)
        assert order_date >= signup[customer_id]


def test_returns_follow_completed_orders(data: RetailData) -> None:
    orders = {row[0]: row for row in data["orders"]}
    items = {row[0]: row for row in data["order_items"]}
    returned = column(data, "returns", "order_item_id")
    assert len(set(returned)) == len(returned)
    for _, item_id, return_date, _ in data["returns"]:
        order = orders[items[item_id][1]]
        assert order[4] == "completed"
        assert return_date > order[3]


def test_activity_is_skewed(data: RetailData) -> None:
    per_customer = sorted(Counter(column(data, "orders", "customer_id")).values(), reverse=True)
    assert sum(per_customer[:100]) > 0.4 * len(data["orders"])


@pytest.mark.parametrize("name", ["retail.db", "retail.duckdb.txt", "retail"])
def test_command_rejects_other_file_types(tmp_path: Path, name: str) -> None:
    with pytest.raises(SystemExit):
        main([str(tmp_path / name)])
    assert not list(tmp_path.iterdir())


def test_command_keeps_an_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "retail.duckdb"
    path.write_text("keep")
    with pytest.raises(SystemExit):
        main([str(path)])
    assert path.read_text() == "keep"
