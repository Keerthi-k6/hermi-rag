# Morning report

**The project is not finished.** The code is written, but the full app has never run, because this machine cannot
download packages from public PyPI or npm.

## The blocker

`files.pythonhosted.org` and `registry.npmjs.org` reset every connection. A VPN is active, so a network policy is
likely, but that was not confirmed. The brief ruled out a private registry, and nothing was done to get around the
block. Packages already cached from public PyPI and npm were used instead.

Missing: DuckDB, FastAPI, LangGraph, Qdrant client, FastEmbed and the OpenTelemetry SDK.

**To unblock:** connect to a network that allows both hosts, then run:

```sh
cd ~/oss/data-rag-agent
uv lock && make install && make check && make evals
```

`uv lock` must run without `UV_INDEX_URL` and `UV_DEFAULT_INDEX` set. Expect some fixes: the adapters are untested.

## What was run and passed

| Check | Result |
|---|---|
| Backend tests that need no missing package | 660 passed |
| Frontend tests, type check, build | 70 passed, build succeeded |
| Offline install and the same tests from a fresh clone | passed |
| Ruff lint and format | passed |
| mypy, strict | 4 errors, all from FastAPI being absent |
| `docker compose config`, `docker build --check` | passed; syntax only |

These cover chunking, BM25, rank fusion, the SQL guard, synthetic data generation, agent steps and transitions,
grounding checks, LLM request handling, redaction, the event stream, metrics and frontend state.

## Real metrics

BM25 retrieval, from `evals/report.md`:

| Split | Recall@5 | MRR@5 | n |
|---|---:|---:|---:|
| dev | 0.738 | 0.559 | 21 |
| held-out | 0.912 | 0.688 | 17 |

The samples are small, and the docs and questions came from the same AI assistant.

Not measured: dense, hybrid and reranked retrieval, routing, SQL accuracy, citation validity, refusals, latency, cost.

## Unverified

- 43 tests marked `app` **fail** with `ModuleNotFoundError`. They were not skipped or weakened.
- The DuckDB executor, Qdrant and FastEmbed adapters, LangGraph graph, FastAPI app and trace export have never run.
- The UI has not been used against the real API. There are no screenshots, because a fake backend would mislead.
- The Docker image has not been built, and the AWS steps are untested.

## Known issues

- There is no `uv.lock`, so Python installs are not reproducible yet.
- The mock LLM routes by keyword and gets some paraphrased questions wrong.
- There is no authentication or rate limiting.
- The coding tool adds a `Co-authored-by: Grok Build` line to every commit.
- Code and security reviews are in progress. Findings are not included yet.

## Run it

After unblocking: `docker compose up --build`, then open http://localhost:8000. Without Docker, see `README.md`.

## Resume bullets

Supported by results so far. Don't claim the full app works until it has run.

- Built a BM25 retriever and a reproducible eval harness over a 20-document corpus, reaching 0.91 Recall@5 on 17
  held-out questions (0.74 on 21 dev questions).
- Designed a default-deny SQL guard that parses each query and allows a single `SELECT` over allowlisted tables and
  functions, backed by an automated suite of attack queries.
- Wrote 730 passing automated tests (660 Python, 70 TypeScript) for a retrieval and SQL assistant, including checks
  that reject uncited or unsupported answers.
