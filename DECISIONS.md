# Decisions

## D1. Public package downloads were blocked for part of the build

**Observed:** `registry.npmjs.org` and `files.pythonhosted.org` reset every connection on the first network used.

**Choice:** do not bypass it with mirrors, tunnels or a private registry. Core logic was built and tested from packages
already in the local public caches, with thin adapters around the missing ones.

**Outcome:** both hosts worked later on another network. The full install, all tests and the evals then ran.

## D2. One Python package at the repo root

`src/hermi_rag` with a single `pyproject.toml`. There is one deployable backend, so a workspace adds nothing.

## D3. BM25 is implemented in the repo

It is small, deterministic and testable without NumPy. The corpus is a few hundred chunks, so speed is not a concern.

## D4. The mock LLM is extractive and deterministic

It is the default so that tests and evals need no key. Its scores say nothing about real answer quality, and every
response and report labels it.

## D5. Text is streamed only after the grounding check

The first token arrives later, but text that fails the check never reaches the user.

## D6. LLM providers are called with `httpx`

Two endpoints did not justify two SDKs, and the calls can be tested without a key.

## D7. Langfuse receives traces over OTLP

Langfuse documents an OTLP endpoint, so its SDK is not needed.

## D8. ECS Express Mode instead of App Runner

App Runner is closed to new customers, and AWS recommends ECS Express Mode. Checked on 2026-12-28.

## D9. `uv.lock` comes from public PyPI

The package hosts became reachable on another network, and the lockfile and full install were made then.

## D10. The Docker image was built last

The package hosts were blocked when the Dockerfile was written, so it was only checked for syntax at first. The image
was built and the Compose stack tested once they were reachable.

## D11. The mock is tuned on dev only

Its keyword lists were widened once after looking at dev results. The held-out questions were not read.

## D12. SQL scoring fixed after the first full run

The first run scored SQL at 0.429 on dev (n=14) and 0.000 on held-out (n=12). Reading the dev failures showed two
correct answers marked wrong. The scorer now requires row order only when the reference has a `LIMIT`, and ignores
`_id` columns that the answer left out. This loosens the metric, so later scores are not comparable with that run.
Held-out failures were not inspected.

## D13. `citation_validity` redefined after review

It used to rerun the guardrail on answers that had just passed it, so it was always 1.000. It now compares citations
with the golden labels. Scores before and after are not comparable. SQL scoring was tightened at the same time: values
below 1 are compared to four decimals, because two decimals accepted a wrong return rate.

## D14. The mock lists up to 12 SQL rows

It listed 5, which silently dropped the sixth product category from an answer.

## D15. Review findings not fixed

SQL isolation and rate and concurrency limits were fixed later (D16). Still left out for size: trace file rotation, image digests and commit-pinned CI actions, and partial eval reports after a provider error.

Smaller ones, also open: the OpenAI request sets no output limit, the event queue is unbounded, `/openapi.json` is
public, the UI has no error boundary, Qdrant has no API key inside Compose, plain `http://` provider URLs give no
warning, model downloads are not pinned to a revision, and the grounding check misses amounts written as words or
joined to a currency code.

## D16. Scaling

- **SQL worker processes, not threads.** A thread cannot be killed when the parser or DuckDB hangs.
- **Admission control before a cache or a queue service.** Without it, 50 users pushed reranking p95 to 9 s, and
  latency would keep growing with more users.
- **One collection per content hash.** Every replica used to delete and rebuild a shared collection at startup, which
  broke searches on the others.
- **In-process rate limits.** Redis would make them exact across replicas, at the cost of another service.
- **Rerank 15 candidates, not 30.** On dev this was faster and scored slightly better.

## D17. Prompts tuned on a real model

The first real-model run answered 30% of answerable dev questions, which the mock had hidden. Three prompt rounds on dev
followed. One made things worse, because the model copied a placeholder from the prompt, and was reverted. The guard now
also drops unsupported sentences after the last retry instead of refusing the whole answer. Dev has 40 questions, so
differences of a few points are noise.
