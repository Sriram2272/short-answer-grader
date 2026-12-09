# Developer commands. On Windows run them from Git Bash (or WSL); `make help` lists them.
PY      ?= python
VENV    ?= .venv
BIN     := $(VENV)/bin
ifeq ($(OS),Windows_NT)
BIN     := $(VENV)/Scripts
endif
PIP     := $(BIN)/python -m pip

.DEFAULT_GOAL := help
.PHONY: help install data train dev api web test cov lint format typecheck eval eval-llm migrate docker up down clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

install: ## Create the virtualenv and install backend + dev tools + pre-commit hooks
	$(PY) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[api,ml,llm,dev]"
	$(BIN)/pre-commit install
	cd frontend && npm ci

data: ## Download the Mohler dataset (checksum-verified)
	$(BIN)/python -c "from grader.evaluation.data import download_mohler; print(download_mohler())"

train: data ## Train the classical model + learned fusion into artifacts/
	$(BIN)/python -m grader.train --out artifacts

dev: ## Run API (reload) and web UI together
	$(MAKE) -j2 api web

api: ## Run the API with auto-reload on :8000
	$(BIN)/uvicorn grader.api.main:app --reload --port 8000

web: ## Run the web UI dev server on :5173
	cd frontend && npm run dev

test: ## Run backend and frontend tests
	$(BIN)/python -m pytest
	cd frontend && npm test -- --run

cov: ## Backend tests with a coverage report
	$(BIN)/python -m pytest --cov --cov-report=term-missing --cov-report=xml

lint: ## Lint and format-check backend and frontend
	$(BIN)/ruff check src tests alembic
	$(BIN)/black --check src tests alembic
	cd frontend && npm run lint

format: ## Auto-format the backend
	$(BIN)/ruff check src tests alembic --fix
	$(BIN)/black src tests alembic

typecheck: ## Type-check backend (mypy, strict on core) and frontend (tsc)
	$(BIN)/mypy
	cd frontend && npm run typecheck

eval: data ## Evaluate every grader and ablation on Mohler -> reports/
	$(BIN)/python -m grader.evaluation.harness

eval-llm: data ## Same, plus the LLM judge on a 300-answer sample (needs LLM_PROVIDER + key; costs money)
	$(BIN)/python -m grader.evaluation.harness --llm-sample 300

migrate: ## Apply database migrations (DATABASE_URL)
	$(BIN)/alembic upgrade head

docker: ## Build the API image
	docker build -t short-answer-grader:local .

up: ## Start the full stack (api, db, redis, web) with Docker Compose
	docker compose up --build

down: ## Stop the stack
	docker compose down

clean: ## Remove caches and build outputs
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov coverage.xml .coverage frontend/dist
