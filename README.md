# Meridian FinIntel

[![CI](https://github.com/YOUR_ORG/meridian-finintel-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_ORG/meridian-finintel-platform/actions/workflows/ci.yml)
[![Security](https://github.com/YOUR_ORG/meridian-finintel-platform/actions/workflows/security.yml/badge.svg)](https://github.com/YOUR_ORG/meridian-finintel-platform/actions/workflows/security.yml)
[![ML Gates](https://github.com/YOUR_ORG/meridian-finintel-platform/actions/workflows/ml-gates.yml/badge.svg)](https://github.com/YOUR_ORG/meridian-finintel-platform/actions/workflows/ml-gates.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

Meridian FinIntel is an open-core, evidence-backed financial research platform: ingest real SEC EDGAR filings, build a tenant-scoped vector+graph index, and answer analyst questions with verifiable citations or an explicit "insufficient evidence" refusal (never investment advice).

A production-shaped, multi-tenant RAG system for SEC filings (10-K/10-Q/8-K) with grounded answers, hybrid retrieval, knowledge graph, MLOps gates, and deployable cloud/observability scaffolding.

> **Not investment advice.** Every answer carries a disclaimer. Answers are grounded
> only in ingested filings; the service refuses when evidence is missing.

## What it does

- **Ingestion**: EDGAR fetch -> parse (HTML/PDF) -> section detection -> semantic
  chunking -> embeddings -> Qdrant + object storage, all event-driven and idempotent.
- **Knowledge graph**: rule/LLM-extractable entities (companies, people, suppliers,
  competitors, risks, regions) and relations with provenance back to source chunks.
- **Hybrid retrieval**: dense + lexical fusion (RRF), intent-aware entity anchoring,
  graph expansion, reranking, and a minimum-evidence threshold.
- **Grounded answers**: every citation is validated against retrieved chunks; prompt
  injection is screened on ingress and in retrieved context; ungrounded answers are
  replaced with an insufficient-evidence response.
- **Multi-tenancy**: tenant-scoped storage keys, mandatory payload filters, JWT/API-key
  auth, RBAC scopes, quotas, and Redis-backed distributed rate limiting.
- **MLOps**: dataset builders, hashed-logistic-regression risk model, evaluation
  gates (macro-F1, citation precision, injection detection, minimum eval cases),
  file/MLflow registry with promote/rollback, drift (PSI) and calibration (ECE).
- **Platform**: FastAPI + Django services, MCP tool server, enterprise SSO (OIDC/SAML),
  Dockerfiles, Docker Compose, Terraform (EKS/RDS/Redis/S3/KMS), Kubernetes Kustomize,
  Argo CD GitOps, OpenTelemetry, Prometheus alerts, Grafana dashboards, CI/CD.

## Quick start (local stack)

```bash
cp .env.example .env
docker compose up -d --build
# API gateway:  http://localhost:8080
# Control plane: http://localhost:8000
# Qdrant:       http://localhost:6333
# Grafana:      http://localhost:3000 (admin/admin by default)
```

Seed a demo tenant and API key:

```bash
docker compose run --rm control-plane python manage.py migrate --noinput
docker compose run --rm control-plane python manage.py seed_demo
```

Ingest and query:

```bash
docker compose run --rm ingestion-worker python -m ingestion.cli ingest --ticker AAPL --limit 2
curl -s -X POST http://localhost:8080/v1/query \
  -H 'content-type: application/json' -H 'x-api-key: <key-from-seed>' \
  -d '{"question":"What are the principal supply chain risks?","top_k":8}' | python -m json.tool
```

`make` targets mirror these commands. Docker/Make are optional for development; the
test suite runs fully in-process with deterministic in-memory adapters.

## Testing

```bash
python -m pytest              # 131 tests: unit, contract, integration, e2e
make test-unit                # libs + services + ml
make test-integration         # pipeline + OpenAPI/event contracts
make test-e2e                 # gateway -> query service with real JWT
```

The suite uses no external services: Qdrant, Neo4j, Redis, S3 and Postgres are
replaced by protocol-compatible in-memory implementations. Contract tests assert
event envelopes and required OpenAPI operations/fields; integration tests exercise
parse -> chunk -> embed -> retrieve -> cite; e2e tests run the real gateway and query
ASGI apps together.

## Reproducible dependencies

Runtime and test dependencies are pinned with SHA-256 hashes in
`requirements*.lock` (base, `controlplane`, `ml`, `dev`), generated with
`make lock` (uv). Docker images and CI install from these locks, then install
the project editable with `--no-deps`, so builds are reproducible and
tamper-evident.

## Evaluation results (offline, deterministic baselines)

| Area | Metric | Result |
| --- | --- | --- |
| Risk sentiment model | macro-F1 (held-out) | 1.00 |
| Grounded answers | citation precision / answer rate | 1.00 / 1.00 |
| Prompt injection | detection rate / false positives | 1.00 / 0.00 |
| Promotion gates | eval cases / all gates | 45 / pass |
| Multi-hop retrieval | recall@1, MRR (vector -> graph) | 0.00 -> 1.00, 0.00 -> 1.00 |

These are small synthetic datasets intended to prove the harness and gates, not to
claim production model quality. See `docs/architecture/retrieval-and-evaluation.md`.

## Repository map

```
libs/                 shared config, schemas, storage protocols, security, metrics
requirements*.lock    hashed Python dependency locks (regenerate with `make lock`)
services/
  api-gateway/        edge auth, quotas, rate limits, routing
  query-service/      hybrid retrieval, graph expansion, citations, answers
  ingestion-worker/   EDGAR -> parse -> chunk -> embed -> store
  graph-builder/      entity/relation extraction with provenance
  ml-inference/       embedding + risk/sentiment tagging (sentence-transformers / deterministic)
  mcp-server/         MCP JSON-RPC + REST tool server for agents
  control-plane/      Django tenancy, auth, billing, audit, feedback
ml/                   datasets, training, evaluation, registry, monitoring
ee/sso/               enterprise OIDC/SAML SSO
infra/docker/         per-service Dockerfiles
infra/terraform/      AWS VPC/EKS/RDS/Redis/S3/KMS/ECR/Secrets/IAM
infra/k8s/            Kustomize base + dev/prod overlays
platform/             observability + Argo CD GitOps
tests/                contract, integration, e2e, load
docs/                 architecture, ADRs, runbooks, security, API
```

## Documentation

- Architecture: `docs/architecture/overview.md`, `data-flow.md`,
  `retrieval-and-evaluation.md`, `graph-extraction.md`, `deployment.md`
- Decisions: `docs/adr/` (14 ADRs)
- Operations: `docs/runbooks/` (ingestion failure/DLQ, reindex, model rollback,
  incident response, disaster recovery, credential rotation) and `docs/operations/slos.md`
- Security: `docs/security/threat-model.md`, `data-handling.md`
- API: `docs/api/openapi.md` (full endpoint reference), `docs/api/examples.md`

## Security and compliance posture

Secrets via environment/External Secrets (never committed); `gitleaks` pre-commit and
CI; JWT with tenant/role/scopes; API-key hashing; tenant-scoped queries; prompt
injection screening; PII-minimizing logs; audit trail; least-privilege IAM; encryption
at rest/in transit; network policies; non-root containers; SAST/dependency/image
scanning in CI. See the threat model for residual risks.

## Known limitations

- Terraform/Kubernetes manifests are provided but were not applied here (no cloud or
  cluster credentials in the build environment).
- Local Compose uses MinIO/Neo4j/Qdrant containers; cloud uses managed equivalents.
- LLM providers default to a deterministic stub for tests; production adapters are
  selected via configuration.
- Synthetic evaluation datasets validate the harness, not real-world accuracy.

## Open-core

Core is Apache-2.0. Enterprise extensions live in ee/ (SSO/OIDC+SAML, advanced RBAC/audit retention, higher limits).

## CD setup (GitHub Actions)

The `cd` workflow builds and pushes images to ECR, then updates the GitOps overlay.
It activates automatically once you configure these repository-level settings:

| Setting | Type | Value |
|---|---|---|
| `ECR_REGISTRY` | Variable (`vars.*`) | Your ECR registry hostname, e.g. `123456789012.dkr.ecr.us-east-1.amazonaws.com` |
| `AWS_DEPLOY_ROLE_ARN` | Secret (`secrets.*`) | ARN of an IAM role with ECR push + Secrets Manager read permissions |
| `AWS_REGION` | Variable (optional) | Defaults to `us-east-1` |
| `GITOPS_TOKEN` | Secret (optional) | GitHub PAT for the GitOps commit; falls back to `GITHUB_TOKEN` |

Configure via **GitHub → Settings → Secrets and variables → Actions**.

Once set, every push to `main` will build all 7 Docker images, push them to ECR,
and update `infra/k8s/overlays/dev/kustomization.yaml` with the new SHA tag.
Argo CD picks up the change and rolls out automatically.

> Replace `api.meridian.example.com` and `api.dev.meridian.example.com` with your
> real domain in `infra/k8s/base/ingress.yaml`, `infra/k8s/base/configmap.yaml`,
> and both `infra/terraform/environments/*.tfvars` before deploying.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
