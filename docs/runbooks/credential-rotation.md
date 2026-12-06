# Runbook: Credential rotation

Run this procedure whenever a secret is exposed, suspected compromised, or as part of
a scheduled rotation (recommended: every 90 days for JWT signing keys and DB passwords,
every 180 days for API keys).

---

## 1. JWT signing key (`SECRET_KEY`)

**Impact:** All existing JWTs are immediately invalidated; users must re-login.
Plan for a brief maintenance window or a rolling-key strategy.

```bash
# 1. Generate a new high-entropy key
python -c "import secrets; print(secrets.token_urlsafe(64))"

# 2. Update the secret in AWS Secrets Manager
aws secretsmanager update-secret \
  --secret-id meridian-prod/platform \
  --secret-string '{"SECRET_KEY":"<new-value>", ...}'

# 3. External Secrets Operator refreshes automatically within the
#    configured refresh interval (1h). Force an immediate refresh:
kubectl annotate externalsecret meridian-platform-secret \
  force-sync=$(date +%s) -n meridian

# 4. Rolling-restart all services to pick up the new secret:
for svc in api-gateway query-service control-plane ingestion-worker ml-inference graph-builder mcp-server; do
  kubectl rollout restart deployment/$svc -n meridian
done

# 5. Verify auth still works after rollout:
kubectl rollout status deployment/control-plane -n meridian
curl -s https://api.meridian.example.com/healthz
```

---

## 2. Database password (`POSTGRES_PASSWORD`)

**Impact:** All services lose DB connectivity during the window; plan a maintenance window.

```bash
# 1. Generate a new password
python -c "import secrets; print(secrets.token_urlsafe(32))"

# 2. Update in RDS (console or CLI)
aws rds modify-db-instance \
  --db-instance-identifier meridian-prod-postgres \
  --master-user-password "<new-password>" \
  --apply-immediately

# 3. Update Secrets Manager with new POSTGRES_PASSWORD
aws secretsmanager update-secret \
  --secret-id meridian-prod/platform \
  --secret-string '{"POSTGRES_PASSWORD":"<new-value>", ...}'

# 4. Force External Secrets sync + rolling restart (same as step 3-4 above)

# 5. Run a health check query:
kubectl exec -n meridian deployment/control-plane -- \
  python manage.py check --database default
```

---

## 3. API keys (tenant-issued `mfi_*` keys)

Tenant API keys are stored only as HMAC-SHA256 hashes; there is no recovery path —
only revoke and re-issue.

```bash
# Via Control Plane API (or Django admin):
# 1. Revoke the exposed key:
curl -X DELETE https://api.meridian.example.com/api/v1/api-keys/<key-id> \
  -H "Authorization: Bearer <owner-jwt>"

# 2. Issue a new key (tenant self-service or admin):
curl -X POST https://api.meridian.example.com/api/v1/api-keys \
  -H "Authorization: Bearer <owner-jwt>" \
  -H "Content-Type: application/json" \
  -d '{"name":"Replacement key","scopes":["query","ingest"]}'
```

---

## 4. Redis / Qdrant / Neo4j passwords

Same pattern as the DB password:
1. Generate new value.
2. Update in Secrets Manager.
3. Update the service (console / CLI) to accept the new password.
4. Force External Secrets sync.
5. Rolling-restart affected pods.
6. Smoke-test affected paths (cache read/write, vector search, graph query).

---

## 5. AWS IAM / IRSA credentials

IRSA (IAM Roles for Service Accounts) uses ephemeral tokens; no manual rotation
is needed for pod identity. If a human IAM user key is compromised:

```bash
# Deactivate old key immediately:
aws iam update-access-key --access-key-id <old-key-id> --status Inactive

# Create replacement:
aws iam create-access-key --user-name <user>

# Update GitHub repo secrets if used in CD:
# GitHub UI → Settings → Secrets → Actions → update AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY

# Delete old key once replacement is confirmed working:
aws iam delete-access-key --access-key-id <old-key-id>
```

---

## 6. After any rotation

- Write an entry in the incident log / audit trail.
- Verify no affected secret appears in `git log` with `make secret-scan`.
- Update the rotation schedule (next rotation date).
- Notify affected teams/tenants if the rotation caused user-visible disruption.
- Review `docs/security/threat-model.md` to check if the rotation surface changes any residual risk.
