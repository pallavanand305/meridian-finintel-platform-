def signup(api, email="owner@acme.test", tenant_name="Acme Capital"):
    resp = api.post(
        "/api/v1/auth/signup",
        {"email": email, "password": "supersecret1", "tenant_name": tenant_name},
        format="json",
    )
    assert resp.status_code == 201, resp.content
    return resp.json()


def auth_headers(token):
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}
