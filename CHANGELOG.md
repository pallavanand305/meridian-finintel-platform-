# Changelog

All notable changes to Meridian FinIntel are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versions follow [Semantic Versioning](https://semver.org/).

---

## [Unreleased]

---

## [0.1.0] — 2026-12-06

### Added
- **Multi-tenant RAG platform** for SEC EDGAR filings (10-K, 10-Q, 8-K).
- **API Gateway** (FastAPI): JWT/API-key auth, per-tenant rate limiting, quota enforcement, CORS, request-ID propagation, ModSecurity/OWASP annotations.
- **Query Service** (FastAPI): hybrid dense+lexical retrieval (RRF), knowledge-graph expansion, reranking, citation-verified grounded answers, insufficient-evidence refusal, streaming SSE.
- **Ingestion Worker**: EDGAR fetch → HTML/PDF parse → section detection → semantic chunking → embedding → Qdrant + S3, event-driven and idempotent.
- **Graph Builder**: entity/relation extraction with Neo4j provenance back to source chunks.
- **ML Inference**: batched embedding API + logistic-regression risk/sentiment tagger with MLOps promotion gates.
- **MCP Server**: JSON-RPC + REST tool interface for AI agents.
- **Control Plane** (Django 5 + DRF): multi-tenant auth, RBAC (owner/admin/analyst/viewer), API keys, usage quotas, billing stubs, audit log, ingestion jobs, feedback.
- **Enterprise SSO** (`ee/sso/`): OIDC and SAML 2.0 providers.
- **ML pipeline**: synthetic dataset builder, hashed-logistic-regression `RiskClassifier`, macro-F1/citation-precision/injection-detection promotion gates, `FileModelRegistry` with promote/archive/rollback, PSI drift and ECE calibration monitoring.
- **Prompt injection defence**: control-character stripping, pattern neutralisation, untrusted-data delimiters on all retrieved passages.
- **Tenant isolation**: storage-layer payload filters (Qdrant), mandatory `tenant_id` on every read path, cross-tenant isolation tests.
- **Infrastructure**: Terraform (AWS EKS/VPC/RDS/Redis/S3/KMS/ECR/Secrets Manager/IAM), Kubernetes Kustomize (base + dev/prod overlays), Argo CD GitOps, Helm releases for external-secrets, ingress-nginx, Qdrant, Neo4j, kube-prometheus-stack.
- **Observability**: OpenTelemetry tracing, Prometheus metrics, Grafana dashboards, alert rules, SLO definitions.
- **CI/CD**: GitHub Actions — lint+test+typecheck, 7-image Docker build, security (gitleaks, pip-audit, bandit, Trivy), ML gates, CD to ECR+Argo.
- **Security hardening**: HSTS, SSL redirect, secure cookies, CSRF trusted origins, X-Frame-Options DENY, non-root containers, read-only rootfs, capabilities drop ALL, NetworkPolicies, least-privilege IAM/IRSA.
- **Documentation**: architecture overview, C4 diagrams, data-flow sequences, 14 ADRs, 7 runbooks, threat model, data-handling policy, SLO definitions, API examples.
- **Developer tooling**: hashed lockfiles (`requirements*.lock`), pre-commit hooks (gitleaks, ruff, commitizen), Makefile with 20+ targets, Docker Compose full local stack.

### Security
- Hashed dependency lockfiles with SHA-256 for tamper-evident builds.
- `gitleaks` v8.30.1 in pre-commit and CI.
- `bandit` SAST gate (medium+) in CI.
- `pip-audit` dependency vulnerability scan in CI.
- Trivy filesystem scan (CRITICAL/HIGH) in CI.
- Fail-fast: Django raises `ImproperlyConfigured` and `Settings` raises `ValueError` when started with mock secrets outside local/test.

### Known limitations (v0.1.0)
- Evaluation metrics are on small synthetic datasets — not real-world quality claims.
- LLM provider defaults to a deterministic stub; production adapters configured via env.
- Terraform/K8s manifests were validated in CI but not applied to a live cluster.
- CD pipeline activates only when `ECR_REGISTRY` and `AWS_DEPLOY_ROLE_ARN` are configured.
- Stripe billing integration is a mock provider stub.
- Domain placeholders (`meridian.example.com`) must be replaced before deployment.

[Unreleased]: https://github.com/YOUR_ORG/meridian-finintel-platform/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/YOUR_ORG/meridian-finintel-platform/releases/tag/v0.1.0
