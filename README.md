# Meridian FinIntel

[![CI](https://github.com/pallavanand305/meridian-finintel-platform-/actions/workflows/ci.yml/badge.svg)](https://github.com/pallavanand305/meridian-finintel-platform-/actions/workflows/ci.yml)
[![Security](https://github.com/pallavanand305/meridian-finintel-platform-/actions/workflows/security.yml/badge.svg)](https://github.com/pallavanand305/meridian-finintel-platform-/actions/workflows/security.yml)
[![ML Gates](https://github.com/pallavanand305/meridian-finintel-platform-/actions/workflows/ml-gates.yml/badge.svg)](https://github.com/pallavanand305/meridian-finintel-platform-/actions/workflows/ml-gates.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

**An open-core, multi-tenant financial research platform.** Ingest real SEC EDGAR filings (10-K / 10-Q / 8-K), build a tenant-scoped vector + knowledge-graph index, and answer analyst questions with verifiable citations — or an explicit "insufficient evidence" refusal. Never investment advice.

---

## Why Meridian FinIntel

Financial analysts spend hours reading filings to find one risk factor or revenue trend. Meridian turns that into a sub-second, citation-verified answer grounded in the actual text. Every answer traces back to a chunk, a section, and an accession number. If the evidence isn't in the index, the system says so rather than guessing.

| Capability | Detail |
|---|---|
| **Grounded answers** | Every citation validated against retrieved chunks; hallucinations replaced with an evidence-refusal response |
| **Hybrid retrieval** | Dense + lexical RRF fusion, knowledge-graph entity anchoring, section-aware reranking |
| **Prompt injection defence** | Control-char stripping, pattern neutralisation, untrusted-data delimiters on all context passages |
| **Multi-tenancy** | Storage-layer payload filters, mandatory `tenant_id` on every read path, isolated audit trail |
| **MLOps gates** | macro-F1, citation precision, injection detection thresholds block model promotion |
| **Enterprise SSO** | OIDC + SAML 2.0 providers in `ee/sso/` |
| **Production infra** | Terraform (EKS/RDS/Redis/S3/KMS), Kustomize, Argo CD GitOps, OTel, Prometheus, Grafana |

> **Not investment advice.** Every response carries a mandatory disclaimer. Answers are grounded only in ingested filings.

---

## Quick start (local stack)

```bash
cp .env.example .env
docker compose up -d --build
# API gateway:   http://localhost:8080
# Control plane: http://localhost:8000
# Qdrant UI:     http://localhost:6333
# Grafana:       http://localhost:3000  (admin / admin)
```

Seed a demo tenant, then ingest and query:

```bash
docker compose run --rm control-plane python manage.py migrate --noinput
docker compose run --rm control-plane python manage.py seed_demo

docker compose run --rm ingestion-worker python -m ingestion.cli ingest --ticker AAPL --limit 2

curl -s -X POST http://localhost:8080/v1/query \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: <key-from-seed>' \
  -d '{"question":"What are the principal supply chain risks?","top_k":8}' \
  | python -m json.tool
```

`make help` lists all available targets. Docker is optional — the full test suite runs in-process with deterministic in-memory adapters.

---

## Testing

```bash
python -m pytest              # 131 tests: unit, contract, integration, e2e
make test-unit                # libs + services + ml only
make test-integration         # pipeline + OpenAPI / event-schema contracts
make test-e2e                 # gateway → query service with real JWT
make coverage                 # coverage report with 80 % minimum on libs/
```

No external services required. Qdrant, Neo4j, Redis, S3, and Postgres are replaced by protocol-compatible in-memory implementations. The suite exercises the full parse → chunk → embed → retrieve → cite path and verifies tenant isolation end-to-end.

---

## Reproducible, tamper-evident dependencies

All runtime and test dependencies are pinned with SHA-256 hashes in four lockfiles:

| File | Surface |
|---|---|
| `requirements.lock` | Base runtime (all services) |
| `requirements-controlplane.lock` | Base + Django / DRF / gunicorn |
| `requirements-dev.lock` | Base + test, lint, type-check tools |
| `requirements-ml.lock` | Base + PyTorch / transformers / MLflow |

Generated with `make lock` (requires `uv`). CI and all Docker images install exclusively from these locks. See [ADR-014](docs/adr/014-dependency-pinning.md) for the rationale.

---

## Evaluation results (deterministic baselines)

| Area | Metric | Result |
|---|---|---|
| Risk sentiment model | macro-F1 (held-out) | 1.00 |
| Grounded answers | citation precision / answer rate | 1.00 / 1.00 |
| Prompt injection | detection rate / false positives | 1.00 / 0.00 |
| Promotion gates | eval cases / all gates pass | 45 / ✅ |
| Multi-hop retrieval | recall@1, MRR (vector → graph) | 0.00 → 1.00 / 0.00 → 1.00 |

These use small synthetic datasets to prove the harness and gates, not to claim production model quality. See [`docs/architecture/retrieval-and-evaluation.md`](docs/architecture/retrieval-and-evaluation.md).

---

## Repository map

```
libs/                 shared config, schemas, storage protocols, security, metrics
requirements*.lock    hashed Python dependency locks (regenerate with make lock)
services/
  api-gateway/        edge auth, quotas, rate limits, routing
  query-service/      hybrid retrieval, graph expansion, citations, answers
  ingestion-worker/   EDGAR → parse → chunk → embed → store
  graph-builder/      entity/relation extraction with provenance
  ml-inference/       embedding + risk/sentiment tagging
  mcp-server/         MCP JSON-RPC + REST tool server for agents
  control-plane/      Django tenancy, auth, billing, audit, feedback
ml/                   datasets, training, evaluation, registry, monitoring
ee/sso/               enterprise OIDC/SAML SSO (open-core EE)
infra/docker/         per-service Dockerfiles
infra/terraform/      AWS VPC/EKS/RDS/Redis/S3/KMS/ECR/Secrets/IAM
infra/k8s/            Kustomize base + dev/prod overlays
platform/             observability + Argo CD GitOps
tests/                contract, integration, e2e, load
docs/                 architecture, ADRs, runbooks, security, API
```

---

## Documentation

- **Architecture**: [`docs/architecture/overview.md`](docs/architecture/overview.md), [`data-flow.md`](docs/architecture/data-flow.md), [`retrieval-and-evaluation.md`](docs/architecture/retrieval-and-evaluation.md), [`graph-extraction.md`](docs/architecture/graph-extraction.md)
- **Decisions**: [`docs/adr/`](docs/adr/) — 14 ADRs covering retrieval design, tenant isolation, MLOps, infra choices, dependency strategy
- **Operations**: [`docs/runbooks/`](docs/runbooks/) — deploy, incident response, disaster recovery, model rollback, ingestion failure, reindex, credential rotation; [`docs/operations/slos.md`](docs/operations/slos.md)
- **Security**: [`docs/security/threat-model.md`](docs/security/threat-model.md) (STRIDE analysis), [`data-handling.md`](docs/security/data-handling.md)
- **API**: [`docs/api/openapi.md`](docs/api/openapi.md) — full endpoint reference with curl examples

---

## Security and compliance posture

- Secrets never committed — environment variables or AWS Secrets Manager / External Secrets Operator
- `gitleaks` v8.30.1 in pre-commit and CI (every push)
- `bandit` SAST gate (medium+) in CI
- `pip-audit` dependency scan in CI — reports CVEs in the installed environment; hard blocks are at the source (maintained packages, no abandoned deps)
- Trivy filesystem scan (CRITICAL/HIGH, fixable only) in CI
- JWT with tenant/role/scope claims; API keys stored as HMAC-SHA256 hashes only
- Tenant-scoped storage filters enforced at the storage layer on every read path
- Prompt injection screening on query ingress and in every retrieved passage
- PII-minimising structured logs; full audit trail with tenant + principal + request IDs
- Non-root containers, read-only rootfs, capabilities drop ALL, seccomp RuntimeDefault
- NetworkPolicies: default-deny ingress, IMDS blocked in egress
- Least-privilege IAM/IRSA; KMS encryption at rest; TLS everywhere
- HSTS (1 year, subdomains, preload), `X-Frame-Options: DENY`, `nosniff`, secure cookies

See [`docs/security/threat-model.md`](docs/security/threat-model.md) for residual risks and the full STRIDE mapping.

---

## Known limitations

- Terraform/Kubernetes manifests are provided but were not applied here (no cloud credentials in the build environment).
- LLM providers default to a deterministic stub for tests; production adapters are selected via `LLM_PROVIDER` env var.
- Evaluation metrics are on synthetic datasets — they prove the harness, not real-world accuracy.
- Stripe billing is a mock stub; real payment integration is a deployment step.
- Domain placeholders (`meridian.example.com`) must be replaced before deploying (see CD setup below).

---

## Open-core model

Core platform is **Apache-2.0**. Enterprise extensions live in `ee/`:

| Feature | Core (Apache-2.0) | Enterprise (`ee/`) |
|---|---|---|
| Multi-tenant RAG + citations | ✅ | — |
| JWT + API key auth | ✅ | — |
| RBAC (owner/admin/analyst/viewer) | ✅ | — |
| OIDC SSO | — | ✅ |
| SAML 2.0 SSO | — | ✅ |
| Advanced audit retention | — | ✅ |
| Higher rate / quota limits | — | ✅ |

---

## CD setup (GitHub Actions)

The `cd` workflow builds and pushes Docker images to ECR, then commits updated image tags to the GitOps overlay so Argo CD can roll out. It activates automatically once you configure these in **GitHub → Settings → Secrets and variables → Actions**:

| Setting | Type | Value |
|---|---|---|
| `ECR_REGISTRY` | Variable | ECR hostname, e.g. `123456789012.dkr.ecr.us-east-1.amazonaws.com` |
| `AWS_DEPLOY_ROLE_ARN` | Secret | IAM role ARN with ECR push + Secrets Manager read |
| `AWS_REGION` | Variable | Region (default `us-east-1`) |
| `GITOPS_TOKEN` | Secret (optional) | GitHub PAT for the GitOps commit; falls back to `GITHUB_TOKEN` |

Before deploying, replace all `meridian.example.com` placeholders with your real domain in:
- `infra/k8s/base/ingress.yaml`
- `infra/k8s/base/configmap.yaml`
- `infra/terraform/environments/prod.tfvars`

---

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
