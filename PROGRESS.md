# Progress

Resume here. See `PLAN.md` for milestones and `DECISIONS.md` for constraints.

- [x] 1. Scaffold, contracts, offline toolchain
- [x] 2. Corpus (20 docs) and golden set (40 dev, 32 held-out)
- [ ] 3. Retrieval: BM25, chunking, fusion tested; Qdrant and FastEmbed adapters written, never run
- [ ] 4. SQL: guard and data generator tested; DuckDB executor written, never run
- [ ] 5. Agent: steps and transitions tested; LangGraph graph written, never run
- [ ] 6. API and SSE: event stream tested; FastAPI app written, never run
- [ ] 7. Frontend: unit tests, type check and build pass; not used against the real API
- [ ] 8. Evals: BM25 measured; other modes and end-to-end not measured
- [ ] 9. Packaging: compose and Dockerfile checked for syntax only; no `uv.lock`
- [ ] 10. Code and security reviews started; no screenshots, no clean install

## Blocked

`files.pythonhosted.org` and `registry.npmjs.org` reset every connection (D1). The 43 `app` tests fail with
`ModuleNotFoundError` for that reason.

## Next, once they are reachable

1. `uv lock`, `make install`, `make check`; fix what the `app` tests and mypy find.
2. `make evals`, then start the app, test it in a browser and save screenshots in `docs/`.
3. `docker compose up --build`, then a clean install in `.fresh-clone/`.
4. Write `MORNING_REPORT.md`.

`make` ignores machine-wide package index settings.
