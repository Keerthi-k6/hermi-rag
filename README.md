# Data RAG Agent

Ask questions about data engineering, distributed systems and ML docs, about a retail database, or about both at
once. Answers cite their sources, and an answer that can't be checked against its sources is refused.

The retail data is **synthetic**. The docs were written for this project by an AI assistant and are not
authoritative. The default LLM is a deterministic **mock**, so everything runs without a key.

> **Status:** see [Verification status](#verification-status) for what has and has not been run.

## Architecture

```mermaid
flowchart TB
    ui["React UI"] -->|"POST, SSE"| api["FastAPI"]
    api --> route{"Router"}
    route -->|"docs or hybrid"| retrieve["Hybrid retriever"]
    route -->|"sql or hybrid"| query["SQL analyst"]
    route -->|refuse| finish["Finish"]
    retrieve --> synth["Synthesizer"]
    query --> synth
    synth --> guard{"Citation and grounding check"}
    guard -->|"failed, retries left"| synth
    guard --> finish
    retrieve -.- bm25["BM25"]
    retrieve -.- qdrant["Qdrant and local embeddings"]
    retrieve -.- rerank["Cross-encoder"]
    query -.- ast["AST allowlist"]
    ast -.- duck["DuckDB, read-only"]
```

## Quickstart

With Docker:

```sh
docker compose up --build
```

Open http://localhost:8000. The first start downloads the embedding and reranking models from Hugging Face.

Without Docker you need [uv](https://docs.astral.sh/uv/) and Node 22:

```sh
make install
make dev-api   # http://localhost:8000
make dev-web   # http://localhost:5173, in a second terminal
```

`make check` runs lint, type checks, tests and the frontend build. `make evals` regenerates the report below.

### Use a real model

Copy `.env.example` to `.env` and set the provider. For Ollama:

```sh
DRA_LLM_PROVIDER=openai_compatible
DRA_LLM_BASE_URL=http://localhost:11434/v1
DRA_LLM_MODEL=<a model you have pulled>
```

Inside Docker, use `http://host.docker.internal:11434/v1`. For `openai` and `anthropic`, set `DRA_LLM_API_KEY` too.
Those calls cost money.

## Evals

The golden set has separate dev and held-out splits. Only dev was used for tuning.

<!-- evals:start -->
<!-- evals:end -->

## How it works

- **Retrieval:** heading-aware chunks, BM25 and dense search fused with reciprocal rank fusion, then optional
  reranking. A mode whose component is missing raises an error and never falls back to another mode.
- **SQL:** the query is parsed with sqlglot. One `SELECT` over allowlisted tables and functions is allowed. DuckDB
  then runs it read-only, with external access and extensions off, a row limit and a timeout.
- **Guardrail:** every sentence needs a valid marker, its numbers must appear in the cited source, and at least half
  of its content words must too. A failed draft is retried `DRA_MAX_RETRIES` times, then refused.
- **Tracing:** each step records latency, tokens, scores and tool calls. Traces go to `var/traces.jsonl`, and to
  any OTLP endpoint or Langfuse when configured. Secrets are redacted first.

## Design tradeoffs

- **Checked before shown.** Text is streamed only after the guardrail passes. The first token arrives later, but
  unverified text never reaches the user.
- **Deterministic guardrail.** Word and number overlap is fast, free and testable. It can't detect a claim that
  reuses the source's words to say something false.
- **Two layers for SQL.** The allowlist rejects some valid queries. The read-only connection is the backstop.
- **In-memory BM25.** Simple and exact for a small corpus. It is rebuilt at startup and would not suit millions of
  chunks.
- **Plain HTTP for LLMs.** Two endpoints did not justify two SDKs.

## Limitations

- There is no authentication or rate limiting. Compose binds to loopback only. Don't expose it as it is.
- Mock scores show that the plumbing works. They say nothing about a real model's answers.
- The golden set is small and was written by the same AI assistant as the docs, so scores are likely optimistic.
- The injection filter is a list of patterns and will miss novel attacks. The SQL guard, the read-only connection
  and the grounding check are the real boundaries.
- Each question stands alone; the agent has no conversation memory.

## Deploy to AWS (untested)

**Nobody has run these steps for this project.** AWS App Runner is
[closed to new customers](https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html), and AWS
recommends Amazon ECS Express Mode. Checked against the AWS docs on 2026-12-28.

Add authentication first: Express Mode creates a public URL by default.

1. Push the image to Amazon ECR.
2. Create the task execution and infrastructure roles from the
   [Express Mode guide](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-getting-started.html).
3. Create the service. Leaving `DRA_QDRANT_URL` unset runs Qdrant in the process, which is enough for this corpus.

```sh
aws ecs create-express-gateway-service \
  --service-name data-rag-agent \
  --execution-role-arn arn:aws:iam::<account>:role/ecsTaskExecutionRole \
  --infrastructure-role-arn arn:aws:iam::<account>:role/ecsInfrastructureRoleForExpressServices \
  --primary-container '{"image":"<account>.dkr.ecr.<region>.amazonaws.com/data-rag-agent:latest","containerPort":8000}' \
  --cpu 2 --memory 4 \
  --health-check-path /api/health \
  --monitor-resources
```

Keep LLM keys in AWS Secrets Manager, not in plain environment variables. Each new task downloads the models at
startup; bake them into the image if that is too slow. Existing App Runner customers can use the same image and port.

## Verification status

See `MORNING_REPORT.md` for the latest run.

## License

MIT, including the docs in `data/docs`.
