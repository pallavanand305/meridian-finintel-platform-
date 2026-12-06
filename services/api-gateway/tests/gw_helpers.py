def verify(role="analyst", remaining=100, tenant="tenant-a", used=0, quota=100):
    return {
        "valid": True,
        "tenant_id": tenant,
        "role": role,
        "scopes": ["query"],
        "quota": quota,
        "used": used,
        "remaining": remaining,
        "principal_id": "p1",
    }
