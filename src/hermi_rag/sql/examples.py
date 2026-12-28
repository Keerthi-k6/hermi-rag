"""Worked examples for the SQL prompt. None of them is an evaluation question."""

from __future__ import annotations

from ..text import content_tokens

EXAMPLES = (
    (
        "What is the largest number of units in any one online order?",
        "SELECT MAX(units) AS largest_order_units FROM (SELECT o.order_id, SUM(oi.quantity) AS units "
        "FROM orders AS o JOIN order_items AS oi ON oi.order_id = o.order_id "
        "JOIN stores AS s ON s.store_id = o.store_id WHERE o.status = 'completed' AND s.channel = 'online' "
        "GROUP BY o.order_id) AS order_units",
    ),
    (
        "Which four corporate customers spent the most?",
        "SELECT c.customer_id, c.full_name, SUM(oi.quantity * oi.unit_price * (1 - oi.discount)) AS revenue "
        "FROM customers AS c JOIN orders AS o ON o.customer_id = c.customer_id "
        "JOIN order_items AS oi ON oi.order_id = o.order_id WHERE o.status = 'completed' "
        "AND c.segment = 'corporate' GROUP BY c.customer_id, c.full_name "
        "ORDER BY revenue DESC, c.customer_id LIMIT 4",
    ),
    (
        "What is the return rate of Electronics order lines by store channel?",
        "SELECT s.channel, COUNT(DISTINCT r.order_item_id) * 1.0 / COUNT(DISTINCT oi.order_item_id) "
        "AS return_rate FROM order_items AS oi JOIN orders AS o ON o.order_id = oi.order_id "
        "JOIN stores AS s ON s.store_id = o.store_id JOIN products AS p ON p.product_id = oi.product_id "
        "LEFT JOIN returns AS r ON r.order_item_id = oi.order_item_id "
        "WHERE o.status = 'completed' AND p.category = 'Electronics' GROUP BY s.channel",
    ),
    (
        "How many orders did in-store shops take on each day of March 2024?",
        "SELECT o.order_date, COUNT(*) AS order_count FROM orders AS o "
        "JOIN stores AS s ON s.store_id = o.store_id WHERE s.channel = 'in_store' "
        "AND o.order_date >= DATE '2024-03-01' AND o.order_date < DATE '2024-04-01' "
        "GROUP BY o.order_date ORDER BY o.order_date",
    ),
    (
        "Which stores sold no Toys during February 2025?",
        "SELECT s.store_id, s.store_name FROM stores AS s WHERE NOT EXISTS (SELECT 1 FROM orders AS o "
        "JOIN order_items AS oi ON oi.order_id = o.order_id JOIN products AS p "
        "ON p.product_id = oi.product_id WHERE o.store_id = s.store_id AND p.category = 'Toys' "
        "AND o.order_date >= DATE '2025-02-01' AND o.order_date < DATE '2025-03-01') ORDER BY s.store_id",
    ),
    (
        "What percentage of small business orders is still pending?",
        "SELECT COUNT(*) FILTER (WHERE o.status = 'pending') * 100.0 / COUNT(*) AS pending_percent "
        "FROM orders AS o JOIN customers AS c ON c.customer_id = o.customer_id "
        "WHERE c.segment = 'small_business'",
    ),
)


def similar_examples(question: str, count: int) -> str:
    """The examples that share the most words with the question."""
    words = set(content_tokens(question))

    def overlap(example: tuple[str, str]) -> float:
        other = set(content_tokens(example[0]))
        return len(words & other) / len(words | other) if words | other else 0.0

    ranked = sorted(EXAMPLES, key=overlap, reverse=True)[:count]
    return "\n\n".join(f"Question: {text}\nSQL: {sql}" for text, sql in ranked)
