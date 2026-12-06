# ADR-009: EKS, Terraform and GitOps delivery

## Context
We need reproducible infrastructure, least-privilege cloud access, and auditable
deployments.

## Decision
Provision AWS with Terraform (VPC/EKS/RDS/Redis/S3/KMS/ECR/Secrets/IAM, add-ons) and
deploy workloads with Kustomize into EKS via Argo CD app-of-apps. CI builds/scans images
and updates overlay image tags; Argo reconciles. Secrets are synced from Secrets
Manager via External Secrets and IRSA.

## Consequences
- Reproducible environments and Git as the deployment source of truth.
- Requires Terraform state management, IRSA wiring and GitOps repo discipline.
- These artifacts were not applied in this environment; validate before production.

## Alternatives
ClickOps (unauditable), custom scripts (drift), Helm-only (fine, but Kustomize chosen
for simple overlays here).
