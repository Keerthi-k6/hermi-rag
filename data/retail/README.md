# Synthetic retail data

All of this data is synthetic. A seeded random generator invents every customer, product, store, order and
return. It does not describe real people or sales, and it should not be used to draw business conclusions.

The database file is not committed. Build it from the repo root:

```sh
python -m data_rag_agent.sql.generate var/retail.duckdb
```

Use `--seed` for a different dataset and `--force` to replace an existing file. This needs the `app` extra,
which includes DuckDB.

| Table | Rows (seed 42) |
|---|---|
| `customers` | 500 |
| `products` | 60 |
| `stores` | 12 |
| `orders` | 5000 |
| `order_items` | 11144 |
| `returns` | 634 |

Orders run from 2024-01-01 to 2025-12-31. Returns can fall in January 2026.

Revenue is `quantity * unit_price * (1 - discount)` from `order_items`, for completed orders only. Columns and
allowed values are defined in `src/data_rag_agent/sql/schema.py`.
