# Deployment runbook

## Local (dev)
```bash
cp .env.example .env
make up
make migrate && make seed
```
Verify: `curl http://localhost:8080/healthz` and `make query Q="principal risks"`.

## AWS (reference)
1. Configure remote state backend (see `infra/terraform/environments/*backend.hcl`) and mock-free real vars via secret store/CI vars.
2. `cd infra/terraform && terraform init -backend-config=environments/dev.backend.hcl && terraform plan -var-file=environments/dev.tfvars`
3. Apply via approved CI/manual gate; images come from ECR (see `.github/workflows/cd.yml`).
4. Deploy manifests: `kubectl apply -k infra/k8s/overlays/dev` or ArgoCD (`platform/gitops`).

## Azure (reference)
Use `infra/terraform/modules/aks` + `entra` with environment tfvars; deploy `infra/k8s/overlays/prod` (or env-specific overlay) with Azure Key Vault/Workload Identity for secrets.

## Rollback
- App: revert image tag / `kubectl rollout undo deploy/<svc> -n meridian`.
- Model: see `model-rollback.md`. Data: see `disaster-recovery.md`.

No real secrets in repo; all credentials via env/secret stores.
