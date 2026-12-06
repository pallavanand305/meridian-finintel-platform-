# Meridian Control Plane

Django/DRF control plane for tenancy, auth, quotas, usage, audit, and feedback.

## Run
```bash
python manage.py migrate --noinput
python manage.py seed_demo
gunicorn controlplane.wsgi:application -b 0.0.0.0:8000 -k uvicorn.workers.UvicornWorker
```

## Endpoints
- Auth: `/v1/auth/signup`, `/v1/auth/login`, `/v1/auth/verify`
- Tenancy: `/v1/tenants`, `/v1/memberships`, `/v1/api-keys`
- Ops: `/v1/usage`, `/v1/audit`, `/v1/feedback`, `/v1/ingest-jobs`
- `GET /healthz`, `GET /readyz`

## Config
`POSTGRES_*`, `SECRET_KEY`/JWT settings, `REDIS_URL`. Real secrets come from env/secret manager only.

## Tests
```bash
python -m pytest services/control-plane/tests -q
```
