FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH="/app/.venv/bin:$PATH"
# The glob keeps the build working before uv.lock exists; see DECISIONS.md, D1.
COPY pyproject.toml README.md uv.lock* ./
RUN uv sync --extra app --no-dev --no-install-project --no-cache
COPY src/ src/
RUN uv sync --extra app --no-dev --no-editable --no-cache
COPY data/docs/ data/docs/
COPY evals/ evals/
COPY --from=web /web/dist frontend/dist

RUN useradd --create-home app && mkdir -p var .cache/models && chown -R app:app var .cache
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=180s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"]
CMD ["uvicorn", "--factory", "data_rag_agent.api.app:create_app", "--host", "0.0.0.0", "--port", "8000"]
