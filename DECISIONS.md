# Decisions

## D1. Public package downloads are blocked on the build machine

**Observed:** `registry.npmjs.org` and `files.pythonhosted.org` reset the TLS connection on every attempt.
`pypi.org` (index only), GitHub, Hugging Face and Docker Hub respond. A VPN is active, so this looks like a
network policy, though that was not confirmed.

**Choice:** do not bypass it. No VPN changes, third-party mirrors or tunnels, and no private registry, since the
project brief excludes one. Instead:

- Install offline from packages already in the local uv and npm caches that were fetched from public PyPI and npm.
- Poll both hosts and run the full install if they become reachable.
- Keep core logic free of the missing packages, with thin adapters around them.

**Consequence:** FastAPI, LangGraph, Qdrant client, DuckDB, FastEmbed and NumPy are not in the public cache. Code
that needs them is unverified until a public install works. Their tests are not faked or silently skipped.

## D2. One Python package at the repo root

`src/data_rag_agent` with a single `pyproject.toml`. There is one deployable backend, so a workspace adds nothing.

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

## D9. No lockfile for Python yet

`uv lock` needs package metadata from `files.pythonhosted.org`, which is blocked (D1). Run `uv lock` and commit the
result once it is reachable. CI and the Dockerfile resolve versions at build time until then.

## D10. No image build on this machine

`docker build` would fetch packages from the blocked hosts by another network path. Only `docker build --check` and
`docker compose config` were run.

## D11. The mock is tuned on dev only

Its keyword lists were widened once after looking at dev results. The held-out questions were not read.
