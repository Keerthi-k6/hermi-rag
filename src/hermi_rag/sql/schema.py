"""The retail tables and columns that queries may use. Everything else is denied.

The data described here is synthetic; see `generate.py`.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

REGIONS = ("North", "South", "East", "West")
SEGMENTS = ("consumer", "small_business", "corporate")
CATEGORIES = ("Electronics", "Home", "Clothing", "Grocery", "Toys", "Sports")
CHANNELS = ("in_store", "online")
STATUSES = ("completed", "pending", "cancelled")
RETURN_REASONS = ("changed_mind", "defective", "not_as_described", "wrong_item")

REVENUE_EXPRESSION = "quantity * unit_price * (1 - discount)"


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    description: str
    values: tuple[str, ...] = ()


@dataclass(frozen=True)
class Table:
    """The first column is the primary key."""

    name: str
    description: str
    columns: tuple[Column, ...]


TABLES = (
    Table(
        "customers",
        "One row per customer",
        (
            Column("customer_id", "INTEGER", "primary key"),
            Column("full_name", "VARCHAR", "invented name"),
            Column("region", "VARCHAR", "home region", REGIONS),
            Column("segment", "VARCHAR", "customer segment", SEGMENTS),
            Column("signup_date", "DATE", "date the account was opened"),
        ),
    ),
    Table(
        "products",
        "One row per product",
        (
            Column("product_id", "INTEGER", "primary key"),
            Column("product_name", "VARCHAR", "display name"),
            Column("category", "VARCHAR", "product category", CATEGORIES),
            Column("unit_price", "DECIMAL(10,2)", "current list price"),
        ),
    ),
    Table(
        "stores",
        "One row per physical store or online storefront",
        (
            Column("store_id", "INTEGER", "primary key"),
            Column("store_name", "VARCHAR", "display name"),
            Column("region", "VARCHAR", "store region", REGIONS),
            Column("channel", "VARCHAR", "sales channel", CHANNELS),
        ),
    ),
    Table(
        "orders",
        "One row per order, placed in 2024 or 2025",
        (
            Column("order_id", "INTEGER", "primary key"),
            Column("customer_id", "INTEGER", "references customers.customer_id"),
            Column("store_id", "INTEGER", "references stores.store_id"),
            Column("order_date", "DATE", "date the order was placed"),
            Column("status", "VARCHAR", "order status", STATUSES),
        ),
    ),
    Table(
        "order_items",
        "One row per product in an order",
        (
            Column("order_item_id", "INTEGER", "primary key"),
            Column("order_id", "INTEGER", "references orders.order_id"),
            Column("product_id", "INTEGER", "references products.product_id"),
            Column("quantity", "INTEGER", "units ordered"),
            Column("unit_price", "DECIMAL(10,2)", "price charged per unit; use this for revenue"),
            Column("discount", "DECIMAL(4,2)", "fraction taken off, 0.10 means 10%"),
        ),
    ),
    Table(
        "returns",
        "One row per returned order item; only items of completed orders are returned",
        (
            Column("return_id", "INTEGER", "primary key"),
            Column("order_item_id", "INTEGER", "references order_items.order_item_id"),
            Column("return_date", "DATE", "date of the return"),
            Column("reason", "VARCHAR", "return reason", RETURN_REASONS),
        ),
    ),
)

TABLE_NAMES = frozenset(table.name for table in TABLES)
COLUMN_NAMES = frozenset(column.name for table in TABLES for column in table.columns)


def _create_table(table: Table) -> str:
    columns = ",\n".join(f"  {column.name} {column.type} NOT NULL" for column in table.columns)
    return f"CREATE TABLE {table.name} (\n{columns},\n  PRIMARY KEY ({table.columns[0].name})\n)"


DDL = tuple(_create_table(table) for table in TABLES)


def _describe_column(column: Column) -> str:
    text = f"  {column.name} {column.type}: {column.description}"
    if column.values:
        text += "; one of " + ", ".join(f"'{value}'" for value in column.values)
    return text


def _describe_table(table: Table) -> str:
    return "\n".join([f"{table.name}: {table.description}", *map(_describe_column, table.columns)])


_INTRO = "Synthetic retail data in DuckDB. Only these tables and columns exist:"
_NOTES = "\n\n".join(
    [
        "Revenue is SUM("
        + REVENUE_EXPRESSION
        + ") over order_items, joined to orders, for orders with status = 'completed' only. "
        "It is not reduced by returns unless the question asks for that.",
        "Write one DuckDB SELECT statement. CTEs, subqueries, joins, set operations and window functions are "
        "allowed. Do not use schema-qualified table names, table functions, recursive CTEs, or any statement "
        "other than SELECT. For date parts use EXTRACT(YEAR FROM order_date) or DATE_TRUNC('month', "
        "order_date), not DATE_PART. An outer LIMIT must be a whole number.",
    ]
)
SCHEMA_PROMPT = "\n\n".join([_INTRO, *map(_describe_table, TABLES), _NOTES])


def linked_schema(selected: Mapping[str, Collection[str]]) -> str:
    """Describe only the selected tables and columns. Keys are always kept, because joins need them.

    Returns the whole schema when nothing valid was selected.
    """
    parts = []
    for table in TABLES:
        if table.name in selected:
            wanted = set(selected[table.name])
            columns = tuple(c for c in table.columns if c.name in wanted or c.name.endswith("_id"))
            parts.append(_describe_table(Table(table.name, table.description, columns)))
    return "\n\n".join([_INTRO, *parts, _NOTES]) if parts else SCHEMA_PROMPT
