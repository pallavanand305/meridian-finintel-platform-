# Deployment

## Local

`docker-compose.yml` runs the seven services plus Qdrant, Neo4j, Postgres, Redis,
MinIO, MLflow, OpenTelemetry Collector, Prometheus and Grafana. Configuration comes
from `.env` (see `.env.example`). Each service image is built from
`infra/docker/<service>.Dockerfile` as a non-root user with a healthcheck.

## Cloud target

```
Route53 + ACM -> AWS ALB / ingress-nginx
                     |
              EKS (private subnets)
   gateway, query, ingestion, graph, ml, mcp, control-plane
                     |
   RDS Postgres | ElastiCache Redis | S3 (SSE-KMS) | Qdrant | Neo4j
                     |
        Secrets Manager + External Secrets Operator
```

- **Terraform** (`infra/terraform`): VPC with private/public subnets, EKS, KMS, RDS,
  ElastiCache, versioned/encrypted S3 with public access blocked, ECR, Secrets Manager,
  least-privilege IAM/IRSA, and add-ons (External Secrets, ingress-nginx, Qdrant,
  Neo4j, Argo CD, kube-prometheus-stack). Remote state uses an encrypted, versioned S3
  bucket with locking; a partial backend is configured by environment.
- **Kubernetes** (`infra/k8s`): Kustomize base (namespace, config, service accounts,
  ExternalSecrets, deployments, services, ingress, HPA, PDB, NetworkPolicy) plus `dev`
  and `prod` overlays.
- **GitOps** (`platform/gitops`): Argo CD project and root app with dev/prod app-of-apps
  and an observability app. CI updates image tags in overlays; Argo reconciles.

## Environments

| | dev | prod |
| --- | --- | --- |
| Replicas | 1 | 2+ with HPA |
| DB | smaller RDS, backups 7d | Multi-AZ, backups 35d |
| Ingress | dev host | prod host + WAF |
| Promotion | auto-sync | auto-sync after CI gates + manual approve |

## CI/CD

- `ci.yml`: lint (ruff), typecheck (mypy, non-blocking where configured), full pytest,
  Dockerfile build matrix.
- `security.yml`: gitleaks, pip-audit, Trivy filesystem/image scans.
- `ml-gates.yml`: training + evaluation gates; blocks model promotion on failure.
- `cd.yml`: build/push images to ECR, update Kustomize image tags, commit to GitOps.

Required checks on the default branch: lint, tests, security, model gates.

## Configuration

All runtime config is environment-driven through `libs/common/config.py`. Secrets are
never baked into images; in Kubernetes they are synced from Secrets Manager by
External Secrets into per-service secrets referenced via `envFrom`.

## Backups and DR

RDS automated backups + PITR; S3 versioning + lifecycle; Qdrant snapshots to S3; Neo4j
backups to S3; Redis is treated as ephemeral (cache/rate-limit/queue durability
covered by stream persistence and replay). Targets: RPO <= 15 min, RTO <= 2 h. See
`docs/runbooks/disaster-recovery.md`.

## Manual validation still required

Terraform, Kubernetes and Helm artifacts were authored but not applied in this
environment (no cluster/cloud credentials). Run `terraform fmt/validate/plan` and
`kustomize build` in a sandbox, then a non-prod cluster, before production.
