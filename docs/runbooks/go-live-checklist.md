# Go-live checklist

This runbook turns the platform from a green-CI demo into a live production service.
Every step is a one-time operation. None of them require code changes.

---

## Prerequisites (gather these before starting)

| Item | Where to get it | Used in step |
|---|---|---|
| AWS account ID | AWS Console → top-right menu | 2, 3 |
| IAM user or SSO role with admin access | AWS IAM | 2, 3 |
| A registered domain name | Route 53, Cloudflare, etc. | 1, 4 |
| A GitHub account with admin access to this repo | GitHub Settings | 5 |
| Terraform ≥ 1.6 installed locally | `brew install terraform` or [tfenv](https://github.com/tfutils/tfenv) | 3 |
| AWS CLI v2 configured (`aws configure`) | [AWS docs](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) | 2, 3 |

---

## Step 1 — Replace domain placeholders (2 minutes)

```bash
# Preview first — no files are written
python scripts/replace_domain.py --domain api.yourcompany.com --dry-run

# Apply when you're happy
python scripts/replace_domain.py --domain api.yourcompany.com

# Commit
git add -p
git commit -m "chore: set production domain to api.yourcompany.com"
git push origin main
```

For a staging environment also run:
```bash
python scripts/replace_domain.py \
  --domain api.yourcompany.com \
  --dev-domain api.staging.yourcompany.com
```

---

## Step 2 — Bootstrap AWS state backend (5 minutes, one-time)

The Terraform state bucket and DynamoDB lock table must exist before `terraform init`.
Run this once per AWS account:

```bash
# Create S3 bucket for state (versioning + encryption)
aws s3api create-bucket \
  --bucket meridian-terraform-state \
  --region us-east-1

aws s3api put-bucket-versioning \
  --bucket meridian-terraform-state \
  --versioning-configuration Status=Enabled

aws s3api put-bucket-encryption \
  --bucket meridian-terraform-state \
  --server-side-encryption-configuration \
    '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'

# Create DynamoDB table for state locking
aws dynamodb create-table \
  --table-name meridian-terraform-locks \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region us-east-1
```

---

## Step 3 — Provision infrastructure with Terraform (20–30 minutes)

```bash
cd infra/terraform

# Initialise — downloads providers and connects to remote state
terraform init -backend-config=environments/staging.backend.hcl   # for staging
# OR
terraform init -backend-config=environments/prod.backend.hcl      # for prod

# Edit the tfvars file to set your real domain and CIDR before this:
#   domain_name             = "api.yourcompany.com"
#   eks_public_access_cidrs = ["<your-office-vpn-cidr>/32"]

terraform plan  -var-file=environments/staging.tfvars -out=tfplan
terraform apply tfplan
```

Terraform creates:
- VPC (3 AZs, NAT gateway, flow logs)
- EKS cluster (managed node group, IRSA, EBS CSI)
- RDS PostgreSQL, ElastiCache Redis
- S3 buckets (raw filings + ML artifacts)
- KMS key (auto-rotation enabled)
- AWS Secrets Manager secret (`meridian-prod/platform`)
- ECR repositories for all 7 services
- IAM roles (least-privilege, IRSA for pods)
- Helm releases: external-secrets, ingress-nginx, Qdrant, Neo4j, Argo CD, kube-prometheus-stack

After apply, capture the outputs:
```bash
terraform output -json > /tmp/tf-outputs.json
cat /tmp/tf-outputs.json | python -m json.tool
```

---

## Step 4 — Populate AWS Secrets Manager (5 minutes)

Terraform creates the secret shell. Fill it with real values:

```bash
aws secretsmanager put-secret-value \
  --secret-id meridian-prod/platform \
  --secret-string '{
    "SECRET_KEY":          "<run: python -c \"import secrets; print(secrets.token_urlsafe(64))\">" ,
    "POSTGRES_PASSWORD":   "<strong-random-password>",
    "NEO4J_PASSWORD":      "<strong-random-password>",
    "QDRANT_API_KEY":      "<strong-random-key>",
    "JWT_SIGNING_KEY":     "<same-as-SECRET_KEY-or-separate>",
    "EDGAR_CONTACT_EMAIL": "yourname@yourcompany.com",
    "LLM_PROVIDER":        "bedrock",
    "STRIPE_API_KEY":      "sk_live_...",
    "STRIPE_WEBHOOK_SECRET": "whsec_..."
  }'
```

> Never put these values in any file. The External Secrets Operator syncs them into the cluster automatically.

---

## Step 5 — Configure GitHub Actions secrets (3 minutes)

Go to **GitHub → your repo → Settings → Secrets and variables → Actions**.

Add these:

| Name | Type | Value |
|---|---|---|
| `AWS_DEPLOY_ROLE_ARN` | Secret | `arn:aws:iam::<account-id>:role/meridian-prod-deploy` (from `terraform output`) |
| `GITOPS_TOKEN` | Secret | A GitHub PAT with `repo` scope (for the GitOps commit step) |

Add these variables (not secrets):

| Name | Type | Value |
|---|---|---|
| `ECR_REGISTRY` | Variable | `<account-id>.dkr.ecr.us-east-1.amazonaws.com` |
| `AWS_REGION` | Variable | `us-east-1` |

Once set, **the next `git push origin main` triggers the full CD pipeline** automatically — builds 7 Docker images, pushes to ECR, and updates the GitOps overlay.

---

## Step 6 — Bootstrap Argo CD (10 minutes)

```bash
# Get cluster credentials
aws eks update-kubeconfig --name meridian-prod-eks --region us-east-1

# Verify nodes are ready
kubectl get nodes

# Apply the GitOps root app — Argo CD manages everything from here
kubectl apply -f platform/gitops/

# Get Argo CD admin password
kubectl get secret argocd-initial-admin-secret \
  -n argocd -o jsonpath='{.data.password}' | base64 -d

# Port-forward to access Argo CD UI (optional)
kubectl port-forward svc/argocd-server -n argocd 8080:443
# Open: https://localhost:8080  (admin / <password-above>)
```

Argo CD syncs the `infra/k8s/overlays/prod` overlay. All 7 services start pulling the ECR images pushed by the CD pipeline.

---

## Step 7 — DNS and TLS (5 minutes)

```bash
# Get the load balancer hostname created by ingress-nginx
kubectl get svc -n ingress-nginx ingress-nginx-controller \
  -o jsonpath='{.status.loadBalancer.ingress[0].hostname}'
```

Create a DNS CNAME record:
```
api.yourcompany.com  CNAME  <load-balancer-hostname>
```

cert-manager automatically provisions a Let's Encrypt TLS certificate. It's ready within ~2 minutes of DNS propagation.

---

## Step 8 — Smoke test

```bash
# Health check
curl https://api.yourcompany.com/healthz

# Seed the demo tenant
kubectl exec -n meridian deployment/control-plane -- \
  python manage.py seed_demo

# Ingest a filing
curl -X POST https://api.yourcompany.com/v1/ingest \
  -H "X-API-Key: <key-from-seed>" \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","filing_types":["10-K"],"limit":1}'

# Wait ~60s for ingestion, then query
curl -s https://api.yourcompany.com/v1/query \
  -H "X-API-Key: <key-from-seed>" \
  -H "Content-Type: application/json" \
  -d '{"question":"What are the principal risk factors?","top_k":5}' \
  | python -m json.tool
```

---

## Step 9 — Post-launch

- [ ] Enable Grafana dashboards: `kubectl port-forward svc/kube-prometheus-stack-grafana -n observability 3000:80`
- [ ] Verify Prometheus alerts are firing to your alerting channel (`platform/observability/alerts.yaml`)
- [ ] Schedule a quarterly disaster-recovery drill (`docs/runbooks/disaster-recovery.md`)
- [ ] Schedule credential rotation every 90 days (`docs/runbooks/credential-rotation.md`)
- [ ] Replace synthetic ML eval data with real labeled financial QA before claiming model accuracy

---

## Estimated time to live

| Step | Time |
|---|---|
| 1 — Domain replace | 2 min |
| 2 — Bootstrap state backend | 5 min |
| 3 — Terraform apply | 25 min |
| 4 — Populate secrets | 5 min |
| 5 — GitHub secrets | 3 min |
| 6 — Argo CD bootstrap | 10 min |
| 7 — DNS + TLS | 5 min + propagation |
| 8 — Smoke test | 5 min |
| **Total** | **~60 min** |
