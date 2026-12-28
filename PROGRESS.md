# Progress

All milestones in `PLAN.md` are done except a real Docker image build. See `MORNING_REPORT.md` for results.

## Left to do

1. On a network that allows `registry.npmjs.org` and `files.pythonhosted.org`: run `npm audit` in `frontend/`, then
   `docker compose up --build`.
2. Run the evals with a real LLM. The mock's end-to-end scores say nothing about answer quality.
3. Consider the findings listed in D15 before exposing the app.

Use `make lock` to update `uv.lock`, not `uv lock`: `make` ignores machine-wide package index settings.
