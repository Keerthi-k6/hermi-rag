"""Generate the SYNTHETIC retail dataset.

Every name, price and order is invented by a seeded random generator. Nothing here describes real people,
products or sales. The same seed always gives the same rows.

Build the database file with `python -m hermi_rag.sql.generate <path>.duckdb`.
"""

from __future__ import annotations

import argparse
import os
import uuid
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from random import Random
from typing import Any

from .schema import (
    CATEGORIES,
    CHANNELS,
    DDL,
    REGIONS,
    RETURN_REASONS,
    SEGMENTS,
    TABLES,
)

DEFAULT_SEED = 42
CUSTOMER_COUNT = 500
ORDER_COUNT = 5000
FIRST_ORDER_DATE = date(2024, 1, 1)
LAST_ORDER_DATE = date(2025, 12, 31)

Row = tuple[Any, ...]
# Table name to rows. Values follow the column order in `schema.TABLES`.
RetailData = dict[str, list[Row]]

_INSERT_BATCH = 500
_CENT = Decimal("0.01")

_FIRST_NAMES = (
    "Ada",
    "Ben",
    "Chloe",
    "Diego",
    "Elif",
    "Femi",
    "Grace",
    "Hugo",
    "Ines",
    "Jonas",
    "Kavya",
    "Leo",
    "Maya",
    "Nikhil",
    "Olga",
    "Priya",
    "Quinn",
    "Rosa",
    "Sami",
    "Tara",
)
_LAST_NAMES = (
    "Abbott",
    "Banerjee",
    "Castillo",
    "Dubois",
    "Eriksen",
    "Fischer",
    "Garcia",
    "Haddad",
    "Ivanov",
    "Jensen",
    "Kowalski",
    "Lindgren",
    "Mbeki",
    "Nakamura",
    "Okafor",
    "Patel",
    "Quist",
    "Rossi",
    "Silva",
    "Turner",
)

# Product nouns with a typical price. Each noun is sold in two variants, giving ten products per category.
_CATALOG: dict[str, tuple[tuple[str, int], ...]] = {
    "Electronics": (("Headphones", 90), ("Tablet", 320), ("Speaker", 70), ("Monitor", 240), ("Charger", 25)),
    "Home": (("Lamp", 45), ("Kettle", 35), ("Blanket", 40), ("Chair", 110), ("Mirror", 60)),
    "Clothing": (("Jacket", 95), ("T-Shirt", 18), ("Jeans", 55), ("Sweater", 48), ("Scarf", 22)),
    "Grocery": (("Coffee", 12), ("Olive Oil", 14), ("Granola", 7), ("Tea", 6), ("Pasta", 4)),
    "Toys": (("Puzzle", 19), ("Building Set", 49), ("Board Game", 34), ("Plush Bear", 21), ("Kite", 16)),
    "Sports": (("Yoga Mat", 28), ("Dumbbells", 62), ("Backpack", 75), ("Bottle", 17), ("Tent", 180)),
}
_VARIANTS = (("Classic", "0.90"), ("Premium", "1.45"))
_CATEGORY_WEIGHTS = {"Electronics": 5, "Home": 4, "Clothing": 6, "Grocery": 8, "Toys": 3, "Sports": 3}

_ONLINE_STORES = 3
_STORES_PER_REGION = 3
# January to December, with a peak at the end of the year.
_MONTH_WEIGHTS = (7, 6, 7, 7, 8, 8, 8, 8, 8, 9, 13, 15)


def generate_retail_data(seed: int = DEFAULT_SEED) -> RetailData:
    """Return synthetic rows for every table."""
    rng = Random(seed)  # noqa: S311 - reproducible sample data, not security
    customers = _customers(rng)
    products = _products(rng)
    stores = _stores()
    orders = _orders(rng, customers, stores)
    order_items = _order_items(rng, orders, products)
    return {
        "customers": customers,
        "products": products,
        "stores": stores,
        "orders": orders,
        "order_items": order_items,
        "returns": _returns(rng, orders, order_items),
    }


def _random_date(rng: Random, start: date, end: date) -> date:
    return start + timedelta(days=rng.randint(0, (end - start).days))


def _customers(rng: Random) -> list[Row]:
    return [
        (
            customer_id,
            f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}",
            rng.choices(REGIONS, weights=(30, 20, 28, 22))[0],
            rng.choices(SEGMENTS, weights=(70, 20, 10))[0],
            _random_date(rng, date(2022, 1, 1), date(2025, 6, 30)),
        )
        for customer_id in range(1, CUSTOMER_COUNT + 1)
    ]


def _products(rng: Random) -> list[Row]:
    rows: list[Row] = []
    for category in CATEGORIES:
        for noun, typical_price in _CATALOG[category]:
            for variant, factor in _VARIANTS:
                jitter = Decimal(rng.randint(92, 108)) / 100
                price = (typical_price * Decimal(factor) * jitter).quantize(_CENT)
                rows.append((len(rows) + 1, f"{variant} {noun}", category, price))
    return rows


def _stores() -> list[Row]:
    in_store, online = CHANNELS
    rows: list[Row] = []
    for index in range(len(REGIONS) * _STORES_PER_REGION):
        region = REGIONS[index % len(REGIONS)]
        channel = online if index < _ONLINE_STORES else in_store
        label = "Online" if channel == online else f"Store {index // len(REGIONS) + 1}"
        rows.append((index + 1, f"{region} {label}", region, channel))
    return rows


def _order_date(rng: Random, signup_date: date, days: Sequence[date], weights: Sequence[int]) -> date:
    """Draw a seasonal date that is not before the customer signed up."""
    while True:
        day = rng.choices(days, cum_weights=weights)[0]
        if day >= signup_date:
            return day


def _status(rng: Random, order_date: date) -> str:
    if order_date > LAST_ORDER_DATE - timedelta(days=14) and rng.random() < 0.6:
        return "pending"
    return "cancelled" if rng.random() < 0.07 else "completed"


def _orders(rng: Random, customers: list[Row], stores: list[Row]) -> list[Row]:
    day_count = (LAST_ORDER_DATE - FIRST_ORDER_DATE).days + 1
    days = [FIRST_ORDER_DATE + timedelta(days=offset) for offset in range(day_count)]
    cumulative: list[int] = []
    for day in days:
        cumulative.append((cumulative[-1] if cumulative else 0) + _MONTH_WEIGHTS[day.month - 1])
    # A Pareto weight makes a minority of customers place most of the orders.
    activity = [min(rng.paretovariate(1.3), 25.0) for _ in customers]

    drafts = []
    for customer in rng.choices(customers, weights=activity, k=ORDER_COUNT):
        customer_id, _, region, _, signup_date = customer
        near = [8 if store[2] == region else 1 for store in stores]
        store = rng.choices(stores, weights=near)[0]
        drafts.append((_order_date(rng, signup_date, days, cumulative), customer_id, store[0]))
    drafts.sort()
    return [
        (order_id, customer_id, store_id, order_date, _status(rng, order_date))
        for order_id, (order_date, customer_id, store_id) in enumerate(drafts, start=1)
    ]


def _order_items(rng: Random, orders: list[Row], products: list[Row]) -> list[Row]:
    popularity = [_CATEGORY_WEIGHTS[product[2]] * min(rng.paretovariate(1.5), 10.0) for product in products]
    rows: list[Row] = []
    for order_id, _, _, order_date, _ in orders:
        size = rng.choices((1, 2, 3, 4, 5), weights=(35, 28, 19, 11, 7))[0]
        # A dict drops repeated products and keeps the draw order.
        basket = dict.fromkeys(rng.choices(range(len(products)), weights=popularity, k=size))
        for index in basket:
            product_id, _, _, list_price = products[index]
            # Prices rose in 2025, so the charged price can differ from the current list price.
            price = (list_price * Decimal("0.95")).quantize(_CENT) if order_date.year == 2024 else list_price
            quantity = rng.choices((1, 2, 3, 4, 6), weights=(60, 22, 10, 5, 3))[0]
            discount = Decimal(rng.choices(("0.00", "0.05", "0.10", "0.20"), weights=(65, 15, 13, 7))[0])
            rows.append((len(rows) + 1, order_id, product_id, quantity, price, discount))
    return rows


def _returns(rng: Random, orders: list[Row], order_items: list[Row]) -> list[Row]:
    completed = {order[0]: order[3] for order in orders if order[4] == "completed"}
    rows: list[Row] = []
    for item in order_items:
        order_date = completed.get(item[1])
        if order_date is None or rng.random() >= 0.06:
            continue
        return_date = order_date + timedelta(days=rng.randint(2, 30))
        reason = rng.choices(RETURN_REASONS, weights=(45, 20, 20, 15))[0]
        rows.append((len(rows) + 1, item[0], return_date, reason))
    return rows


def build_database(path: Path, seed: int = DEFAULT_SEED, *, overwrite: bool = False) -> None:
    """Write the synthetic data to a new DuckDB file at `path`, which must come from a trusted caller."""
    import duckdb  # type: ignore[import-not-found,unused-ignore]

    if path.exists() and not overwrite:
        raise FileExistsError(f"{path} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Build next to the target and rename, so a failed run never leaves a partial database behind. The unique
    # name lets replicas that share a volume start together.
    partial = path.with_name(f"{path.name}.{uuid.uuid4().hex}.partial")
    partial.unlink(missing_ok=True)
    try:
        with duckdb.connect(str(partial)) as connection:
            _load(connection, generate_retail_data(seed))
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)


def ensure_database(path: Path) -> Path:
    """Build the database if it does not exist yet."""
    if not path.exists():
        build_database(path)
    return path


def _load(connection: Any, data: RetailData) -> None:
    for statement in DDL:
        connection.execute(statement)
    for table in TABLES:
        rows = data[table.name]
        row_marker = "(" + ", ".join("?" * len(table.columns)) + ")"
        for start in range(0, len(rows), _INSERT_BATCH):
            batch = rows[start : start + _INSERT_BATCH]
            markers = ", ".join([row_marker] * len(batch))
            connection.execute(
                f"INSERT INTO {table.name} VALUES {markers}",  # noqa: S608 - name comes from schema.py
                [value for row in batch for value in row],
            )


def _database_path(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if path.suffix != ".duckdb":
        raise argparse.ArgumentTypeError("the path must end in .duckdb")
    return path


def main(argv: Sequence[str] | None = None) -> None:
    """Command line entry point."""
    parser = argparse.ArgumentParser(description="Build the synthetic retail DuckDB file.")
    # Security note: this path comes from the command line. It is typed by the operator, who already has
    # file access, and is limited to .duckdb files. Never pass a path from a request or an LLM.
    parser.add_argument("path", type=_database_path, help="output file, ending in .duckdb")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--force", action="store_true", help="replace an existing file")
    args = parser.parse_args(argv)
    if args.path.exists() and not args.force:
        parser.error("the file already exists; pass --force to replace it")
    build_database(args.path, args.seed, overwrite=args.force)
    print(f"Wrote synthetic retail data to {args.path}")


if __name__ == "__main__":
    main()
