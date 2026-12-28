# Ignore machine-wide package indexes so that installs always use public PyPI and npm.
unexport UV_INDEX_URL
unexport UV_DEFAULT_INDEX
unexport UV_EXTRA_INDEX_URL
unexport PIP_INDEX_URL
unexport PIP_EXTRA_INDEX_URL
export UV_CACHE_DIR ?= $(CURDIR)/.cache/uv
export npm_config_cache ?= $(CURDIR)/.cache/npm
export npm_config_registry = https://registry.npmjs.org/

.PHONY: install lock dev-api dev-web test lint typecheck evals evals-real load scale web up down check

install:
	uv sync --extra app
	cd frontend && npm ci

# Use this instead of `uv lock`, which would follow machine-wide index settings into the lockfile.
lock:
	uv lock

dev-api:
	uv run --extra app uvicorn --factory hermi_rag.api.app:create_app --reload --port 8000

dev-web:
	cd frontend && npm run dev

test:
	uv run --extra app pytest
	cd frontend && npm test

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run --extra app mypy
	cd frontend && npm run typecheck

web:
	cd frontend && npm run build

evals:
	uv run --extra app python -m hermi_rag.evals.runner

# Needs a running model; set DRA_LLM_* first. Writes its own report, so mock and real scores never mix.
evals-real:
	DRA_REPORT_PATH=evals/reports/real.json uv run --extra app python -m hermi_rag.evals.runner --no-readme

# Needs a running server, such as `make scale`.
load:
	uv run --extra app python load/run.py --label "local" --out load/results/local

scale:
	docker compose -f docker-compose.yml -f docker-compose.scale.yml up --build --scale app=2

check: lint typecheck test web

up:
	docker compose up --build

down:
	docker compose down
