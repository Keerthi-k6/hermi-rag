# Progress

All milestones in `PLAN.md` are done. See `MORNING_REPORT.md` for results.

## Left to do

1. Run the evals with a real LLM. The mock's end-to-end scores say nothing about answer quality.
2. Consider the findings listed in D15 before exposing the app.

Use `make lock` to update `uv.lock`, not `uv lock`: `make` ignores machine-wide package index settings.

## Scaling pass

Done: SQL worker processes, admission control, API keys, rate limits, metrics, shared versioned index, replica load tests,
real-model evals. Open: SQL accuracy on a real model, reranker throughput, a real deployment, and the rest of D15.
