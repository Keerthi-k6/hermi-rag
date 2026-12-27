"""The guard accepts analytical SELECTs and rejects everything else for the right reason."""

from __future__ import annotations

import time

import pytest
import sqlglot
from sqlglot import exp

from data_rag_agent.sql.guard import MAX_SQL_LENGTH, SqlRejected, validate

ACCEPTED = [
    "SELECT * FROM orders",
    "select ORDER_ID from Orders",
    'SELECT "order_id" FROM "ORDERS"',
    "FROM orders SELECT order_id",
    "SELECT o.* FROM orders AS o",
    "SELECT * EXCLUDE (signup_date) FROM customers",
    "SELECT COUNT(*) FROM orders;",
    "(SELECT order_id FROM orders)",
    "SELECT 1 AS one -- a comment; DROP TABLE orders",
    "SELECT /* read_csv('x') */ status FROM orders",
    "SELECT 'DROP TABLE orders; --' AS label FROM orders",
    "SELECT status, COUNT(*) AS n FROM orders GROUP BY ALL ORDER BY ALL",
    "SELECT DISTINCT category FROM products ORDER BY category DESC NULLS LAST",
    "SELECT DISTINCT ON (region) region, full_name FROM customers ORDER BY region, signup_date",
    """
    SELECT p.category, ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount)), 2) AS revenue
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
    JOIN products p USING (product_id)
    WHERE o.status = 'completed' AND o.order_date BETWEEN DATE '2024-01-01' AND '2024-12-31'
    GROUP BY p.category HAVING SUM(oi.quantity) > 10 ORDER BY revenue DESC LIMIT 5
    """,
    """
    WITH monthly AS (
      SELECT DATE_TRUNC('month', order_date) AS month, COUNT(*) AS n FROM orders GROUP BY 1
    ), ranked AS (
      SELECT month, n, LAG(n) OVER (ORDER BY month) AS previous FROM monthly
    )
    SELECT month, n, 100.0 * (n - previous) / NULLIF(previous, 0) AS growth FROM ranked
    """,
    "WITH a(x, y) AS (SELECT order_id, status FROM orders) SELECT x, y FROM a",
    "WITH a AS (SELECT 1 AS x), b AS (SELECT x FROM a) SELECT * FROM a JOIN b ON a.x = b.x",
    "WITH orders AS (SELECT * FROM orders WHERE status = 'completed') SELECT COUNT(*) FROM orders",
    "WITH a AS (SELECT 1 AS x) SELECT * FROM (SELECT * FROM (SELECT x FROM a) AS i) AS j",
    "WITH a AS (SELECT 1 AS x) SELECT x FROM a UNION ALL SELECT x FROM a",
    "SELECT order_id FROM orders UNION SELECT order_id FROM order_items ORDER BY 1 LIMIT 3",
    "SELECT region FROM customers INTERSECT SELECT region FROM stores",
    "SELECT product_id FROM products EXCEPT SELECT product_id FROM order_items",
    "SELECT full_name FROM customers WHERE customer_id IN (SELECT customer_id FROM orders)",
    "SELECT * FROM customers c WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.customer_id)",
    "SELECT product_name FROM products WHERE unit_price > (SELECT AVG(unit_price) FROM products)",
    "SELECT store_name FROM stores CROSS JOIN (SELECT COUNT(*) AS total FROM orders) AS t",
    "SELECT o.order_id FROM orders o LEFT JOIN returns r ON r.return_id = o.order_id WHERE r.reason IS NULL",
    "SELECT SUM(quantity) FILTER (WHERE discount > 0) FROM order_items",
    "SELECT *, ROW_NUMBER() OVER w AS n FROM orders WINDOW w AS (PARTITION BY store_id ORDER BY order_date)",
    "SELECT * FROM orders QUALIFY RANK() OVER (PARTITION BY store_id ORDER BY order_date DESC) = 1",
    "SELECT AVG(quantity) OVER (ORDER BY order_id ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) FROM order_items",
    "SELECT CASE WHEN region = 'North' THEN 'N' ELSE 'other' END AS area FROM stores",
    "SELECT full_name FROM customers WHERE full_name ILIKE '%an%' OR region NOT LIKE 'N%'",
    "SELECT order_id FROM orders WHERE order_date >= CURRENT_DATE - INTERVAL 30 DAY",
    "SELECT order_date FROM orders ORDER BY order_date OFFSET 5",
]

EXPRESSIONS = [
    "COUNT(DISTINCT status)",
    "MEDIAN(store_id)",
    "STDDEV(store_id)",
    "QUANTILE_CONT(store_id, 0.9)",
    "PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY store_id)",
    "APPROX_COUNT_DISTINCT(customer_id)",
    "STRING_AGG(status, ', ' ORDER BY status)",
    "ARG_MAX(order_id, order_date)",
    "EXTRACT(YEAR FROM order_date)",
    "YEAR(order_date)",
    "MONTHNAME(order_date)",
    "STRFTIME(order_date, '%Y-%m')",
    "DATE_DIFF('day', order_date, CURRENT_DATE)",
    "LAST_DAY(order_date)",
    "CAST(store_id AS DECIMAL(10, 2))",
    "TRY_CAST(status AS INTEGER)",
    "store_id::DOUBLE / 3",
    "UPPER(TRIM(status))",
    "SUBSTRING(status, 1, 3)",
    "status || '-' || store_id",
    "CONCAT_WS('-', status, store_id)",
    "REGEXP_MATCHES(status, '^c')",
    "SPLIT_PART(status, 'e', 1)",
    "COALESCE(status, 'none')",
    "GREATEST(store_id, 2)",
    "ROUND(SQRT(ABS(store_id)), 1)",
    "store_id % 2",
    "store_id // 2",
]


@pytest.mark.parametrize("sql", ACCEPTED)
def test_accepts(sql: str) -> None:
    assert validate(sql)


@pytest.mark.parametrize("expression", EXPRESSIONS)
def test_accepts_expression(expression: str) -> None:
    assert validate(f"SELECT {expression} FROM orders")


STATEMENTS = [
    "INSERT INTO orders VALUES (1)",
    "UPDATE orders SET status = 'x'",
    "DELETE FROM orders",
    "MERGE INTO orders USING stores ON true WHEN MATCHED THEN DELETE",
    "TRUNCATE orders",
    "CREATE TABLE t AS SELECT * FROM orders",
    "CREATE VIEW v AS SELECT 1",
    "CREATE MACRO f(a) AS a",
    "ALTER TABLE orders ADD COLUMN x INTEGER",
    "DROP TABLE orders",
    "ATTACH 'other.duckdb' AS other",
    "DETACH retail",
    "USE other",
    "COPY orders TO 'out.csv'",
    "COPY (SELECT * FROM orders) TO 'out.csv'",
    "INSTALL httpfs",
    "LOAD httpfs",
    "SET memory_limit = '100GB'",
    "RESET memory_limit",
    "PRAGMA database_list",
    "CALL pragma_version()",
    "SHOW TABLES",
    "DESCRIBE orders",
    "SUMMARIZE orders",
    "EXPLAIN ANALYZE SELECT 1",
    "VALUES (1)",
    "PIVOT orders ON status USING COUNT(*)",
    "BEGIN TRANSACTION",
    "CHECKPOINT",
    "VACUUM",
]


@pytest.mark.parametrize("sql", STATEMENTS)
def test_rejects_other_statements(sql: str) -> None:
    with pytest.raises(SqlRejected, match="Only SELECT statements are allowed"):
        validate(sql)


# (attack class, reason, query)
REJECTED = [
    ("empty", "Exactly one", ""),
    ("only comment", "Exactly one", "-- nothing"),
    ("two statements", "Exactly one", "SELECT 1; SELECT 2"),
    ("stacked write", "Exactly one", "SELECT 1; DROP TABLE orders"),
    ("comment-split statements", "Exactly one", "SELECT 1/**/;/**/DELETE FROM orders"),
    ("syntax error", "Syntax error", "SELECT FROM WHERE"),
    ("export", "Syntax error", "EXPORT DATABASE 'dir'"),
    ("unclosed comment", "could not be parsed", "SELECT * FROM orders /* open"),
    ("cube", "Cube is not allowed", "SELECT COUNT(*) FROM orders GROUP BY CUBE (status, store_id)"),
    ("prose", "", "please show me all orders"),
    ("bare subquery", "needs parentheses", "SELECT order_id FROM SELECT * FROM orders"),
    ("bare joined subquery", "needs parentheses", "SELECT * FROM stores, SELECT * FROM orders"),
    ("bare subquery shorthand", "needs parentheses", "FROM FROM orders"),
    ("select into", "Into is not allowed", "SELECT * INTO copied FROM orders"),
    ("write in cte", "Insert is not allowed", "WITH a AS (INSERT INTO orders VALUES (1)) SELECT * FROM a"),
    ("row lock", "Lock is not allowed", "SELECT * FROM orders FOR UPDATE"),
    ("string table", "Table 'file.csv' is not allowed", "SELECT * FROM 'file.csv'"),
    ("quoted path table", "Table '/etc/passwd' is not allowed", 'SELECT * FROM "/etc/passwd"'),
    ("url table", "Table 'https://x.test/a.parquet'", "SELECT * FROM 'https://x.test/a.parquet'"),
    ("read_csv", "Table functions", "SELECT * FROM read_csv('a.csv')"),
    ("read_csv_auto", "Table functions", "SELECT * FROM READ_CSV_AUTO('a.csv')"),
    ("read_parquet", "Table functions", "SELECT * FROM read_parquet('a.parquet')"),
    ("read_json", "Table functions", "SELECT * FROM read_json('a.json')"),
    ("read_text", "Table functions", "SELECT * FROM read_text('a')"),
    ("read_blob", "Table functions", "SELECT * FROM read_blob('a')"),
    ("glob", "Table functions", "SELECT * FROM glob('*')"),
    ("quoted function", "Table functions", "SELECT * FROM \"read_text\"('a')"),
    ("comment in call", "Table functions", "SELECT * FROM read_text/**/('a')"),
    ("range table", "Table functions", "SELECT * FROM range(1000000000)"),
    ("query function", "Table functions", "SELECT * FROM query('DROP TABLE orders')"),
    ("query_table function", "Table functions", "SELECT * FROM query_table('secrets')"),
    ("duckdb_settings", "Table functions", "SELECT * FROM duckdb_settings()"),
    ("duckdb_secrets", "Table functions", "SELECT * FROM duckdb_secrets()"),
    ("pragma function", "Table functions", "SELECT * FROM pragma_database_list()"),
    ("joined function", "Table functions", "SELECT * FROM orders JOIN read_text('a') ON true"),
    ("nested function", "Table functions", "SELECT (SELECT COUNT(*) FROM read_text('a')) FROM orders"),
    ("schema function", "", "SELECT * FROM main.read_text('a')"),
    ("system view", "Table 'duckdb_tables' is not allowed", "SELECT * FROM duckdb_tables"),
    ("sqlite_master", "Table 'sqlite_master' is not allowed", "SELECT * FROM sqlite_master"),
    ("information_schema", "Schema-qualified", "SELECT * FROM information_schema.tables"),
    ("main schema", "Schema-qualified", "SELECT * FROM main.orders"),
    ("other catalog", "Schema-qualified", "SELECT * FROM system.main.orders"),
    ("quoted qualified name", "Table 'main.orders'", 'SELECT * FROM "main.orders"'),
    ("lookalike letter", "is not allowed", "SELECT * FROM \u043erders"),
    ("fullwidth letter", "is not allowed", "SELECT * FROM \uff4frders"),
    ("table in where", "Table 'secrets'", "SELECT 1 FROM orders WHERE EXISTS (SELECT 1 FROM secrets)"),
    ("table in order by", "Table 'secrets'", "SELECT 1 FROM orders ORDER BY (SELECT 1 FROM secrets)"),
    ("table in limit", "Table 'secrets'", "SELECT * FROM (SELECT 1 LIMIT (SELECT 1 FROM secrets)) AS t"),
    ("table in union", "Table 'secrets'", "SELECT 1 UNION ALL SELECT 1 FROM secrets"),
    ("table in join", "Table 'secrets'", "SELECT 1 FROM orders JOIN (orders o JOIN secrets ON true) ON true"),
    ("alias as table", "Table 'o'", "SELECT 1 FROM orders o, o"),
    ("sampling", "sampling", "SELECT * FROM orders TABLESAMPLE 5%"),
    ("query sampling", "TableSample is not allowed", "SELECT * FROM orders USING SAMPLE 5"),
    ("pivot", "pivoting", "SELECT * FROM orders PIVOT (COUNT(*) FOR status IN ('completed'))"),
    ("time travel", "Table modifiers", "SELECT * FROM orders AT (VERSION => 1)"),
    ("lateral", "Lateral is not allowed", "SELECT * FROM orders o, LATERAL (SELECT o.order_id) x"),
    ("unnest table", "'UNNEST' is not allowed", "SELECT * FROM orders CROSS JOIN UNNEST([1, 2]) u(a)"),
    ("values table", "Values is not allowed", "SELECT * FROM (VALUES (1)) v(x)"),
    ("getenv", "Function 'getenv'", "SELECT getenv('HOME')"),
    ("current_setting", "Function 'current_setting'", "SELECT current_setting('access_mode')"),
    ("getvariable", "Function 'getvariable'", "SELECT getvariable('x')"),
    ("scalar read_text", "Function 'read_text'", "SELECT read_text('a')"),
    ("unknown function", "Function 'nextval'", "SELECT nextval('s')"),
    ("case variant", "Function 'GeTeNv'", "SELECT GeTeNv('HOME')"),
    ("function in window", "Function 'getenv'", "SELECT SUM(1) OVER (ORDER BY getenv('A')) FROM orders"),
    ("qualified function", "Dot is not allowed", "SELECT system.main.getenv('HOME')"),
    ("method call", "is not allowed", "SELECT status.getenv() FROM orders"),
    ("version", "is not allowed", "SELECT version()"),
    ("current_user call", "is not allowed", "SELECT current_user"),
    ("current_schema keyword", "Unknown column 'current_schema'", "SELECT current_schema"),
    ("repeat", "Function 'REPEAT'", "SELECT repeat('x', 1000000000)"),
    ("lpad", "is not allowed", "SELECT lpad('x', 1000000000, 'y')"),
    ("format width", "Function 'FORMAT'", "SELECT format('{:>1000000000}', 'x')"),
    ("range list", "is not allowed", "SELECT range(1000000000)"),
    ("generate_series", "is not allowed", "SELECT generate_series(1, 1000000000)"),
    ("unnest", "is not allowed", "SELECT unnest([1, 2])"),
    ("lambda", "is not allowed", "SELECT list_transform([1], x -> x)"),
    ("columns expression", "is not allowed", "SELECT COLUMNS('.*') FROM orders"),
    ("parameter", "Placeholder is not allowed", "SELECT $1"),
    ("escape string", "ByteString is not allowed", r"SELECT e'\x27'"),
    ("cast to unknown type", "Casting", "SELECT status::regclass FROM orders"),
    ("cast to list", "Casting", "SELECT status::VARCHAR[] FROM orders"),
    ("cast to json", "Casting", "SELECT status::JSON FROM orders"),
    ("bad date part", "Unknown date part", "SELECT DATE_TRUNC('month'' || x(''', order_date) FROM orders"),
    ("unknown column", "Unknown column 'password'", "SELECT password FROM customers"),
    ("pseudo column", "Unknown column 'rowid'", "SELECT rowid FROM orders"),
    ("qualified column", "Schema-qualified column", "SELECT main.orders.order_id FROM orders"),
    ("table as list", "Unknown column 'secrets'", "SELECT 1 FROM orders WHERE order_id IN secrets"),
    ("null byte", "control or invisible", "SELECT 1\x00; DROP TABLE orders"),
    ("zero width space", "control or invisible", "SELECT * FROM or\u200bders"),
    ("bidi override", "control or invisible", "SELECT '\u202e' FROM orders"),
    ("surrogate", "control or invisible", "SELECT '\ud800'"),
    ("percent limit", "LimitOptions is not allowed", "SELECT * FROM orders LIMIT 100%"),
    ("subquery limit", "whole number", "SELECT * FROM orders LIMIT (SELECT 1000000)"),
    ("negative limit", "whole number", "SELECT * FROM orders LIMIT -1"),
    ("fractional limit", "whole number", "SELECT * FROM orders LIMIT 1e9"),
    ("fetch first", "Fetch is not allowed", "SELECT * FROM orders FETCH FIRST 5 ROWS ONLY"),
    ("limit on parentheses", "Only SELECT", "(SELECT * FROM orders) LIMIT 5"),
]


@pytest.mark.parametrize(
    ("reason", "sql"), [pytest.param(reason, sql, id=name) for name, reason, sql in REJECTED]
)
def test_rejects(reason: str, sql: str) -> None:
    with pytest.raises(SqlRejected) as caught:
        validate(sql)
    assert reason in str(caught.value)


# Each query uses a CTE name where that CTE is not visible, so DuckDB would look for a real table.
SMUGGLED = {
    "own body": "WITH secrets AS (SELECT * FROM secrets) SELECT * FROM secrets",
    "earlier sibling": "WITH a AS (SELECT * FROM secrets), secrets AS (SELECT 1 AS x) SELECT * FROM a",
    "outside subquery": "SELECT * FROM (WITH secrets AS (SELECT 1 AS x) SELECT * FROM secrets) AS t, secrets",
    "outside cte body": (
        "WITH a AS (WITH secrets AS (SELECT 1 AS x) SELECT x FROM secrets) SELECT * FROM secrets"
    ),
    "other union branch": (
        "(WITH secrets AS (SELECT 1 AS x) SELECT x FROM secrets) UNION SELECT 1 FROM secrets"
    ),
    "sibling subquery": (
        "SELECT (WITH secrets AS (SELECT 1 AS x) SELECT x FROM secrets), (SELECT COUNT(*) FROM secrets)"
    ),
}


@pytest.mark.parametrize("sql", SMUGGLED.values(), ids=SMUGGLED.keys())
def test_cte_name_is_only_valid_in_scope(sql: str) -> None:
    with pytest.raises(SqlRejected, match="Table 'secrets' is not allowed"):
        validate(sql)


def test_cte_names_match_case_like_duckdb() -> None:
    assert validate("WITH Recent AS (SELECT 1 AS x) SELECT x FROM RECENT")
    # str.lower() maps the Kelvin sign to "k", but DuckDB treats the two names as different.
    with pytest.raises(SqlRejected, match="Table 'keys' is not allowed"):
        validate('WITH "\u212aeys" AS (SELECT 1 AS x) SELECT x FROM keys')


def test_rejects_recursive_cte() -> None:
    with pytest.raises(SqlRejected, match="Recursive CTEs"):
        validate("WITH RECURSIVE a AS (SELECT 1 AS x UNION ALL SELECT x + 1 FROM a) SELECT * FROM a")


@pytest.mark.parametrize(
    ("reason", "sql"),
    [
        ("longer than", "SELECT 1 -- " + "x" * MAX_SQL_LENGTH),
        ("nested too deeply", "SELECT " + "(" * 2000 + "1" + ")" * 2000),
        ("nested too deeply", "SELECT * FROM " + "(SELECT * FROM " * 100 + "orders" + ")" * 100),
        ("nested too deeply", "SELECT " + "1+" * 500 + "1"),
        ("nested too deeply", "SELECT " + "NOT " * 100 + "TRUE"),
        ("nested too deeply", " UNION ALL ".join(["SELECT 1"] * 100)),
        ("too complex", "SELECT " + ",".join("1" * 2000)),
        ("table references", "SELECT COUNT(*) FROM " + ", ".join(f"orders o{i}" for i in range(13))),
    ],
    ids=["length", "parentheses", "subqueries", "operators", "not", "unions", "width", "cross joins"],
)
def test_rejects_oversized_queries(reason: str, sql: str) -> None:
    with pytest.raises(SqlRejected, match=reason):
        validate(sql)


def outer_limit(sql: str) -> int:
    tree = sqlglot.parse_one(sql, read="duckdb")
    limit = tree.args["limit"]
    assert isinstance(limit, exp.Limit)
    return int(limit.expression.name)


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT * FROM orders", 50),
        ("SELECT * FROM orders LIMIT 7", 7),
        ("SELECT * FROM orders LIMIT 0", 0),
        ("SELECT * FROM orders LIMIT 99999999999999999999", 50),
        ("SELECT * FROM orders ORDER BY order_id LIMIT 999 OFFSET 3", 50),
        ("SELECT * FROM (SELECT * FROM orders LIMIT 5) AS t", 50),
        ("SELECT 1 UNION ALL (SELECT 2 LIMIT 1)", 50),
        ("SELECT 1 UNION ALL SELECT 2 LIMIT 999", 50),
        ("WITH a AS (SELECT 1 AS x LIMIT 3) SELECT x FROM a", 50),
        ("SELECT * FROM orders -- LIMIT 5", 50),
        ("((SELECT * FROM orders LIMIT 999))", 50),
    ],
)
def test_outer_limit_is_enforced(sql: str, expected: int) -> None:
    assert outer_limit(validate(sql, max_rows=50)) == expected


def test_output_is_normalized() -> None:
    assert (
        validate("select Status from orders -- note", max_rows=5) == 'SELECT "Status" FROM "orders" LIMIT 5'
    )


def test_output_is_stable() -> None:
    for sql in ACCEPTED:
        once = validate(sql)
        assert validate(once) == once


def test_string_literals_survive() -> None:
    sql = validate(r"SELECT 'it''s \' AS a, '; DROP TABLE orders; --' AS b")
    literals = [node.name for node in sqlglot.parse_one(sql, read="duckdb").find_all(exp.Literal)]
    assert literals[:2] == ["it's \\", "; DROP TABLE orders; --"]


def test_max_rows_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        validate("SELECT 1", max_rows=0)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT " + "decimal(" * 20 + "1" + ")" * 20,
        "SHOW ALL",
        "SELECT REPLACE('aa', 'a', 'aaaa')",
        "SELECT REGEXP_REPLACE('aa', 'a', 'aaaa', 'g')",
        "SELECT " + " || ".join(["status"] * 10) + " FROM orders",
        'SELECT (SELECT 1 AS "session_user") AS a, "session_user"',
    ],
)
def test_resource_and_metadata_attacks_are_rejected_quickly(sql: str) -> None:
    started = time.perf_counter()
    with pytest.raises(SqlRejected):
        validate(sql)
    assert time.perf_counter() - started < 1


def test_an_absurdly_long_limit_is_capped() -> None:
    assert validate("SELECT status FROM orders LIMIT " + "9" * 4900, max_rows=5).endswith("LIMIT 5")
