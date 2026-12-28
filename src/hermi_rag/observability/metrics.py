"""Prometheus metrics. Labels come from fixed sets only, so user input cannot grow them."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

from ..models import Answer

_SECONDS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60)

REQUESTS = Counter("hermi_requests_total", "Chat requests by outcome", ["outcome"])
LATENCY = Histogram("hermi_request_seconds", "Chat run time, without queueing", ["route"], buckets=_SECONDS)
STEP_LATENCY = Histogram("hermi_step_seconds", "Agent step time", ["step"], buckets=_SECONDS)
QUEUE_WAIT = Histogram("hermi_queue_wait_seconds", "Time spent waiting for a slot", buckets=_SECONDS)
RUNNING = Gauge("hermi_running", "Chat runs in progress")
WAITING = Gauge("hermi_waiting", "Chat requests waiting for a slot")
REJECTED = Counter("hermi_rejected_total", "Requests turned away", ["reason"])
TOKENS = Counter("hermi_llm_tokens_total", "LLM tokens", ["direction"])
SQL_WORKER_RESTARTS = Counter("hermi_sql_worker_restarts_total", "Replaced SQL workers", ["reason"])


def observe(answer: Answer) -> None:
    REQUESTS.labels(answer.refusal_reason or "answered").inc()
    LATENCY.labels(answer.route.value).observe(answer.latency_ms / 1000)
    for step in answer.trace:
        STEP_LATENCY.labels(step.name).observe(step.duration_ms / 1000)
    TOKENS.labels("input").inc(answer.usage.input_tokens)
    TOKENS.labels("output").inc(answer.usage.output_tokens)
