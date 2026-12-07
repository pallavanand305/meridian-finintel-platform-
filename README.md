# Meridian FinIntel Platform

A multi-service financial research platform codebase organized as a monorepo. It includes service components for ingestion, retrieval/query, graph building, ML inference, an API gateway, an MCP server, and a control plane, plus shared libraries and infrastructure definitions.

> The project README and code describe this as an evidence-backed financial research platform. This repository contains the platform source code and supporting docs/config; it is not investment advice.

## What it does

- Provides service code for a financial research workflow (ingestion, query/retrieval, graph building, ML inference, gateway/control-plane).
- Includes shared Python libraries under `libs/` and ML/evaluation assets under `ml/`.
- Includes infrastructure and deployment-related assets under `infra/` and service-level Dockerfiles.
- Includes tests (`libs/tests`, service tests, `tests/`) and lint/type/test configuration in `pyproject.toml`.

## Tech stack

- Python 3.11+
- FastAPI / Uvicorn (service dependencies)
- PostgreSQL/SQLAlchemy, Redis, Neo4j, Qdrant (declared dependencies)
- Pydantic / pydantic-settings
- Docker / Docker Compose
- Optional ML dependencies (MLflow, Transformers, sentence-transformers, Torch)
- Optional control-plane dependencies (Django/DRF/Gunicorn)

## Project layout

- `services/` – service implementations (e.g., api-gateway, query-service, ingestion-worker, graph-builder, ml-inference, mcp-server, control-plane)
- `libs/` – shared Python packages/utilities
- `ml/` – ML-related code/assets
- `infra/` – infrastructure configuration
- `docs/` – documentation
- `tests/` – integration/e2e and other tests
- `docker-compose.yml` – local multi-service composition
- `Makefile` – common development commands (see file for targets)

## Setup

### Prerequisites

- Python 3.11+
- Docker (recommended for running the full stack via compose)
- Service dependencies as needed (Redis/Postgres/Neo4j/Qdrant) when running outside compose

### Install (Python)

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Optional extras (as needed):

```bash
pip install -e ".[ml]"
pip install -e ".[controlplane]"
```

### Configure

Copy the example env file and adjust values for your environment:

```bash
copy .env.example .env
```

## Run

### With Docker Compose

```bash
docker compose up --build
```

### Local development

Use the `Makefile` targets for project-specific workflows (lint/test/run helpers), and/or run individual services from `services/` as defined in each service.

## Usage example

After starting the stack with Docker Compose, use the service endpoints exposed by the configured compose setup (see `docker-compose.yml` and `docs/` for service ports/routes).

Example (once services are up):

```bash
curl http://localhost:8000/health
```

(Exact health/routes depend on the service configuration.)

## Tests

```bash
pytest
```

Lint/type checks (configured in `pyproject.toml`):

```bash
ruff check .
mypy .
```
