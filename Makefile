SHELL := /bin/bash
COMPOSE := docker compose
PY := python

.PHONY: help up down logs ps restart build test test-unit test-integration test-e2e coverage lint fmt typecheck \
        ingest query evaluate evaluate-retrieval migrate seed clean dlq-replay secret-scan sast lock changelog check-domain

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

up: ## Start the full local stack (one command)
	cp -n .env.example .env 2>/dev/null || true
	$(COMPOSE) up -d --build
	@echo "Stack starting. Qdrant http://localhost:6333, API http://localhost:8080, Control plane http://localhost:8000"

down: ## Stop the stack (keep volumes)
	$(COMPOSE) down

reset: ## Stop the stack and remove volumes
	$(COMPOSE) down -v

logs: ## Tail logs
	$(COMPOSE) logs -f --tail=100

ps: ## Show service status
	$(COMPOSE) ps

build: ## Build all images
	$(COMPOSE) build

test: ## Unit + integration tests
	$(PY) -m pytest

test-unit: ## Unit tests only
	$(PY) -m pytest libs/tests services tests/ml

test-integration: ## Integration + contract tests
	$(PY) -m pytest tests/integration tests/contract

test-e2e: ## End-to-end gateway -> query flow
	$(PY) -m pytest tests/e2e

coverage: ## Test with coverage (enforces 80% minimum on libs)
	$(PY) -m pytest --cov=libs --cov-report=term-missing --cov-fail-under=80

lint: ## Ruff lint
	ruff check libs services ml tests

fmt: ## Auto-format
	ruff check --fix libs services ml tests
	ruff format libs services ml tests

typecheck: ## mypy
	mypy libs services

lock: ## Regenerate hashed dependency locks (requires uv)
	uv pip compile pyproject.toml --universal --generate-hashes --python-version 3.11 -o requirements.lock
	uv pip compile pyproject.toml --extra controlplane --universal --generate-hashes --python-version 3.11 -o requirements-controlplane.lock
	uv pip compile pyproject.toml --extra dev --universal --generate-hashes --python-version 3.11 -o requirements-dev.lock
	uv pip compile pyproject.toml --extra ml --python-platform linux --generate-hashes --python-version 3.11 -o requirements-ml.lock

ingest: ## make ingest TICKER=AAPL
	@if [ -z "$(TICKER)" ]; then echo "Usage: make ingest TICKER=<ticker>"; exit 1; fi
	$(COMPOSE) run --rm ingestion-worker python -m ingestion.cli ingest --ticker $(TICKER) $(if $(LIMIT),--limit $(LIMIT),)

query: ## make query Q="what are the main risk factors?"
	@if [ -z "$(Q)" ]; then echo "Usage: make query Q=\"...\""; exit 1; fi
	curl -s -X POST http://localhost:8080/v1/query -H 'content-type: application/json' \
	  -H 'x-api-key: mock-dev-key' \
	  -d '{"question": "$(Q)"}' | $(PY) -m json.tool

evaluate: ## Train, evaluate and enforce model promotion gates
	$(PY) -m ml.training.train --report artifacts/evaluation/report.json

evaluate-retrieval: ## Compare vector-only vs graph-expanded retrieval
	$(PY) -m ml.evaluation.retrieval_eval

migrate: ## Apply control-plane migrations
	$(COMPOSE) run --rm control-plane python manage.py migrate --noinput

seed: ## Seed demo tenant, user and api key
	$(COMPOSE) run --rm control-plane python manage.py seed_demo

dlq-replay: ## Replay dead-letter queue (scripts/replay_dlq.py)
	$(PY) scripts/replay_dlq.py

secret-scan: ## gitleaks scan (must be installed)
	gitleaks detect --source . --redact -v --exit-code 2

sast: ## Bandit static application security scan
	bandit -r libs services ml -ll

changelog: ## Reminder to update CHANGELOG.md before tagging a release
	@echo "⚠  Remember to update CHANGELOG.md before tagging a new version."
	@echo "   Move items from [Unreleased] to a new [X.Y.Z] section."
	@echo "   Then: git tag vX.Y.Z && git push origin vX.Y.Z"

check-domain: ## Warn if placeholder domains are still present in the codebase
	@echo "Scanning for meridian.example.com placeholders..."
	@grep -r --include="*.yaml" --include="*.tf" --include="*.hcl" --include="*.md" \
	  "meridian.example.com" . | grep -v ".git" | grep -v "progress.md" || true
	@echo "Replace all occurrences above with your real domain before deploying."

clean: ## Remove caches
	find . -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage
