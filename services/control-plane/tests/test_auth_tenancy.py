from cp_helpers import auth_headers, signup
from django.contrib.auth import get_user_model

User = get_user_model()


def test_signup_login_and_me(api):
    data = signup(api)
    assert data["role"] == "owner"
    assert data["access_token"]

    dup = api.post(
        "/api/v1/auth/signup",
        {"email": "owner@acme.test", "password": "supersecret1", "tenant_name": "Other"},
        format="json",
    )
    assert dup.status_code == 409

    bad = api.post(
        "/api/v1/auth/login", {"email": "owner@acme.test", "password": "wrong"}, format="json"
    )
    assert bad.status_code == 401

    login = api.post(
        "/api/v1/auth/login",
        {"email": "owner@acme.test", "password": "supersecret1"},
        format="json",
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = api.get("/api/v1/auth/me", **auth_headers(token))
    assert me.status_code == 200
    assert me.json()["role"] == "owner"
    assert "not investment advice" in me.json()["disclaimer"].lower()

    refreshed = api.post(
        "/api/v1/auth/refresh", {"refresh_token": data["refresh_token"]}, format="json"
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]


def test_verify_jwt(api):
    data = signup(api)
    resp = api.post("/api/v1/auth/verify", **auth_headers(data["access_token"]))
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is True
    assert body["role"] == "owner"
    assert body["quota"] > 0
    assert body["remaining"] >= 0


def test_verify_rejects_bad_credentials(api):
    resp = api.post("/api/v1/auth/verify", HTTP_AUTHORIZATION="Bearer garbage")
    assert resp.status_code == 401
    assert resp.json()["valid"] is False
    resp = api.post("/api/v1/auth/verify", HTTP_X_API_KEY="mfi_wrong")
    assert resp.status_code == 401


def test_api_keys_scoped_and_revocable(api):
    data = signup(api)
    headers = auth_headers(data["access_token"])
    created = api.post(
        "/api/v1/api-keys",
        {"name": "CI key", "scopes": ["query", "ingest"]},
        format="json",
        **headers,
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["key"].startswith("mfi_")
    assert body["prefix"] == body["key"][:12]
    key_id = body["id"]

    verify = api.post("/api/v1/auth/verify", HTTP_X_API_KEY=body["key"])
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    assert verify.json()["tenant_id"] == data["tenant"]["id"]
    assert verify.json()["role"] == "analyst"

    revoked = api.delete(f"/api/v1/api-keys/{key_id}", **headers)
    assert revoked.status_code == 204
    verify2 = api.post("/api/v1/auth/verify", HTTP_X_API_KEY=body["key"])
    assert verify2.status_code == 401

    listed = api.get("/api/v1/api-keys", **headers).json()["api_keys"]
    assert listed[0]["revoked_at"] is not None


def test_role_enforcement_for_keys(api):
    data = signup(api)
    owner_headers = auth_headers(data["access_token"])
    resp = api.post(
        "/api/v1/members",
        {"email": "analyst@acme.test", "role": "analyst"},
        format="json",
        **owner_headers,
    )
    assert resp.status_code == 201
    analyst = User.objects.get(username="analyst@acme.test")
    analyst.set_password("supersecret1")
    analyst.save()

    login = api.post(
        "/api/v1/auth/login",
        {"email": "analyst@acme.test", "password": "supersecret1"},
        format="json",
    )
    analyst_headers = auth_headers(login.json()["access_token"])
    denied = api.post("/api/v1/api-keys", {"name": "nope"}, format="json", **analyst_headers)
    assert denied.status_code == 403


def test_tenant_isolation_across_resources(api):
    a = signup(api, email="a@one.test", tenant_name="One Advisors")
    b = signup(api, email="b@two.test", tenant_name="Two Advisors")
    a_headers = auth_headers(a["access_token"])
    b_headers = auth_headers(b["access_token"])

    api.post(
        "/api/v1/ingestion-jobs",
        {"ticker": "AAPL", "filing_types": ["10-K"]},
        format="json",
        **a_headers,
    )
    api.post("/api/v1/api-keys", {"name": "A key"}, format="json", **a_headers)

    b_jobs = api.get("/api/v1/ingestion-jobs", **b_headers).json()["jobs"]
    assert b_jobs == []
    b_keys = api.get("/api/v1/api-keys", **b_headers).json()["api_keys"]
    assert b_keys == []
    b_audit = api.get("/api/v1/audit", **b_headers).json()["events"]
    assert all(e["action"] != "api_key.created" for e in b_audit)

    b_tenant = api.get("/api/v1/tenants/current", **b_headers).json()["tenant"]
    assert b_tenant["id"] == b["tenant"]["id"]
    assert b_tenant["id"] != a["tenant"]["id"]


def test_member_lifecycle_and_last_owner_protection(api):
    data = signup(api)
    headers = auth_headers(data["access_token"])
    created = api.post(
        "/api/v1/members", {"email": "view@acme.test", "role": "viewer"}, format="json", **headers
    )
    membership_id = created.json()["id"]
    patched = api.patch(
        f"/api/v1/members/{membership_id}", {"role": "analyst"}, format="json", **headers
    )
    assert patched.json()["role"] == "analyst"
    deleted = api.delete(f"/api/v1/members/{membership_id}", **headers)
    assert deleted.status_code == 204

    members = api.get("/api/v1/members", **headers).json()["members"]
    owner_id = members[0]["id"]
    cannot = api.delete(f"/api/v1/members/{owner_id}", **headers)
    assert cannot.status_code == 400


def test_audit_and_usage(api):
    data = signup(api)
    headers = auth_headers(data["access_token"])
    api.post("/api/v1/api-keys", {"name": "k"}, format="json", **headers)
    audit = api.get("/api/v1/audit", **headers).json()["events"]
    actions = {e["action"] for e in audit}
    assert "tenant.signup" in actions
    assert "api_key.created" in actions

    record = api.post(
        "/api/v1/usage/record",
        {"tenant_id": data["tenant"]["id"], "kind": "query", "quantity": 3},
        format="json",
    )
    assert record.status_code == 201
    usage = api.get("/api/v1/usage", **headers).json()
    assert usage["used"] >= 3
    assert usage["remaining"] == usage["quota"] - usage["used"]


def test_billing_and_feedback_and_jobs(api):
    data = signup(api)
    headers = auth_headers(data["access_token"])
    sub = api.get("/api/v1/billing/subscription", **headers)
    assert sub.json()["provider"] == "mock"
    patched = api.patch("/api/v1/billing/subscription", {"plan": "pro"}, format="json", **headers)
    assert patched.json()["plan"] == "pro"

    job = api.post("/api/v1/ingestion-jobs", {"ticker": "MSFT"}, format="json", **headers)
    assert job.status_code == 201
    assert job.json()["status"] == "queued"

    fb = api.post(
        "/api/v1/feedback",
        {"request_id": "r1", "rating": 1, "reason": "good"},
        format="json",
        **headers,
    )
    assert fb.status_code == 201
