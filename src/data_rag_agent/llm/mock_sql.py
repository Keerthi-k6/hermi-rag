"""Template SQL for the mock LLM: one metric, at most one grouping, and simple filters."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..agent.prompts import CANNOT_ANSWER
from ..sql.schema import CATEGORIES, REGIONS, RETURN_REASONS, SEGMENTS, STATUSES

_REVENUE = "SUM(oi.quantity * oi.unit_price * (1 - oi.discount))"


@dataclass(frozen=True)
class Metric:
    name: str
    pattern: str
    expression: str
    base: str
    completed_only: bool = False


# First match wins, so specific phrases come before general ones.
METRICS = (
    Metric("return_rate", r"return rate|(share|fraction|percent\w*) of .*(returned|sent back)",
           "COUNT(DISTINCT rt.return_id) * 1.0 / COUNT(DISTINCT oi.order_item_id)", "items", True),
    Metric("average_order_value", r"average order (value|size)|average value of .*order|\baov\b"
           r"|revenue per order",
           f"{_REVENUE} / COUNT(DISTINCT o.order_id)", "items", True),
    Metric("average_discount", r"(average|avg|mean) discount", "AVG(oi.discount)", "items"),
    Metric("return_count", r"\breturn(s|ed)?\b", "COUNT(DISTINCT rt.return_id)", "returns"),
    Metric("revenue", r"revenue|sales|turnover|earn|spen[dt]|money|brought in", _REVENUE, "items", True),
    Metric("units_sold", r"units|quantity|items sold|best.?sell|sold", "SUM(oi.quantity)", "items", True),
    Metric("order_count", r"\borders?\b|purchases", "COUNT(DISTINCT o.order_id)", "orders"),
    Metric("average_price", r"(average|avg|mean) .*price", "AVG(p.unit_price)", "products"),
    Metric(
        "customer_count", r"customers?|shoppers?|sign.?ups?", "COUNT(DISTINCT c.customer_id)", "customers"
    ),
    Metric("product_count", r"products?", "COUNT(DISTINCT p.product_id)", "products"),
    Metric("store_count", r"stores?", "COUNT(DISTINCT s.store_id)", "stores"),
)  # fmt: skip

_ITEMS = (
    "order_items AS oi JOIN orders AS o ON o.order_id = oi.order_id "
    "JOIN products AS p ON p.product_id = oi.product_id "
    "JOIN customers AS c ON c.customer_id = o.customer_id JOIN stores AS s ON s.store_id = o.store_id"
)
BASES = {
    "items": f"{_ITEMS} LEFT JOIN returns AS rt ON rt.order_item_id = oi.order_item_id",
    "returns": f"{_ITEMS} JOIN returns AS rt ON rt.order_item_id = oi.order_item_id",
    "orders": "orders AS o JOIN customers AS c ON c.customer_id = o.customer_id "
    "JOIN stores AS s ON s.store_id = o.store_id",
    "customers": "customers AS c",
    "products": "products AS p",
    "stores": "stores AS s",
}
ALIASES = {
    "items": {"oi", "o", "p", "c", "s"},
    "returns": {"oi", "o", "p", "c", "s", "rt"},
    "orders": {"o", "c", "s"},
    "customers": {"c"},
    "products": {"p"},
    "stores": {"s"},
}
DATES = {
    "items": "o.order_date",
    "orders": "o.order_date",
    "returns": "rt.return_date",
    "customers": "c.signup_date",
}

# Column expression and the words that ask for a breakdown by it.
GROUPINGS = (
    ("p.category", r"categor(y|ies)"),
    ("c.segment", r"segments?"),
    ("s.channel", r"channels?"),
    ("rt.reason", r"reasons?"),
    ("o.status", r"status(es)?"),
    ("s.store_name", r"stores?"),
    ("p.product_name", r"products?"),
    ("c.full_name", r"customers?|buyers?|shoppers?"),
    ("region", r"regions?"),
    ("month", r"months?|monthly"),
    ("quarter", r"quarters?|quarterly"),
    ("year", r"years?|yearly|annual\w*"),
)
_RANKED = re.compile(r"\b(top|highest|most|best|largest|biggest|lowest|least|fewest|worst|smallest)\b", re.I)
_ASCENDING = re.compile(r"\b(lowest|least|fewest|worst|smallest)\b", re.I)
_WORD_NUMBERS = {
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


def write_sql(question: str) -> str:
    text = question.lower()
    metric = next((m for m in METRICS if re.search(m.pattern, text)), None)
    if metric is None:
        return CANNOT_ANSWER
    group = _grouping(text, metric)
    where = _filters(text, metric)
    both_channels = {"s.channel = 'online'", "s.channel = 'in_store'"}
    if both_channels <= set(where):
        # Naming both channels asks for a comparison, not for rows that match both.
        group = group or "s.channel"
        where = [condition for condition in where if condition not in both_channels]
    value = f"{metric.expression} AS {metric.name}"
    # Built from the constants above and matched keywords; question text is never inserted.
    sql = f"SELECT {f'{group} AS {_label(group)}, ' if group else ''}{value} FROM {BASES[metric.base]}"  # noqa: S608
    if where:
        sql += " WHERE " + " AND ".join(where)
    if not group:
        return sql
    sql += f" GROUP BY {group}"
    ranked = _RANKED.search(text)
    if not ranked:
        return f"{sql} ORDER BY {_label(group)}"
    direction = "ASC" if _ASCENDING.search(text) else "DESC"
    return f"{sql} ORDER BY {metric.name} {direction}, {_label(group)} LIMIT {_limit(text)}"


def _grouping(text: str, metric: Metric) -> str | None:
    for expression, words in GROUPINGS:
        asks = rf"\b(by|per|each|every|which|what|who|top|across|for each)\s+(\w+\s+){{0,2}}({words})\b"
        if not re.search(asks, text):
            continue
        if expression in ("month", "quarter", "year"):
            date = DATES.get(metric.base)
            return f"DATE_TRUNC('{expression}', {date})" if date else None
        if expression == "region":
            expression = "s.region" if "store" in text or metric.base == "stores" else "c.region"
        if expression.split(".")[0] in ALIASES[metric.base]:
            return expression
    return None


def _filters(text: str, metric: Metric) -> list[str]:
    aliases, where = ALIASES[metric.base], []
    if metric.completed_only:
        where.append("o.status = 'completed'")
    elif "o" in aliases:
        where += [f"o.status = '{s}'" for s in STATUSES if re.search(rf"\b{s}\b", text)][:1]
    if "p" in aliases:
        where += _one_of("p.category", CATEGORIES, text)
    if "c" in aliases:
        where += _one_of("c.segment", SEGMENTS, text)
    if "rt" in aliases:
        where += _one_of("rt.reason", RETURN_REASONS, text)
    if "s" in aliases and re.search(r"\bonline\b", text):
        where.append("s.channel = 'online'")
    if "s" in aliases and re.search(r"\bin[- ]?store\b|\bphysical\b", text):
        where.append("s.channel = 'in_store'")
    if aliases & {"s", "c"}:
        where += _one_of("s.region" if "store" in text and "s" in aliases else "c.region", REGIONS, text)
    if date := DATES.get(metric.base):
        years = sorted(set(re.findall(r"\b20\d\d\b", text)))
        if years:
            where.append(f"EXTRACT(YEAR FROM {date}) IN ({', '.join(years)})")
        if quarter := re.search(r"\bq([1-4])\b", text):
            where.append(f"EXTRACT(QUARTER FROM {date}) = {quarter.group(1)}")
    return where


def _one_of(column: str, values: tuple[str, ...], text: str) -> list[str]:
    found = [v for v in values if re.search(rf"\b{v.lower().replace('_', '[ _-]')}\b", text)]
    return [f"{column} IN ({', '.join(repr(v) for v in found)})"] if found else []


def _limit(text: str) -> int:
    match = re.search(
        r"\b(?:top|best|worst|highest|lowest|first)\s+(\d+|" + "|".join(_WORD_NUMBERS) + r")\b", text
    )
    if match is None:
        match = re.search(
            r"\b(\d{1,2}|"
            + "|".join(_WORD_NUMBERS)
            + r")\s+(?:best|top|worst|highest|lowest|most|products|stores|customers|categories)",
            text,
        )
    if match is None:
        return 1
    return _WORD_NUMBERS.get(match.group(1)) or max(1, min(int(match.group(1)), 100))


def _label(group: str) -> str:
    if group.startswith("DATE_TRUNC"):
        return group.split("'")[1]
    return group.split(".")[1]
