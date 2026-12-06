"""Role-based access control shared by control-plane and api-gateway."""

from __future__ import annotations

from enum import StrEnum

from libs.common.errors import AuthorizationError


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class Permission(StrEnum):
    QUERY = "query"
    INGEST = "ingest"
    MANAGE_MEMBERS = "manage_members"
    MANAGE_KEYS = "manage_keys"
    MANAGE_BILLING = "manage_billing"
    VIEW_AUDIT = "view_audit"
    ADMIN_TENANT = "admin_tenant"


_ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.OWNER: set(Permission),
    Role.ADMIN: {
        Permission.QUERY,
        Permission.INGEST,
        Permission.MANAGE_MEMBERS,
        Permission.MANAGE_KEYS,
        Permission.VIEW_AUDIT,
    },
    Role.ANALYST: {Permission.QUERY, Permission.INGEST},
    Role.VIEWER: {Permission.QUERY},
}


def role_permissions(role: str | Role) -> set[Permission]:
    try:
        return set(_ROLE_PERMISSIONS[Role(role)])
    except (ValueError, KeyError):
        return set()


def has_permission(role: str | Role, permission: str | Permission) -> bool:
    try:
        perm = Permission(permission)
    except ValueError:
        return False
    return perm in role_permissions(role)


def require_permission(role: str | Role, permission: str | Permission) -> None:
    if not has_permission(role, permission):
        raise AuthorizationError(f"role '{role}' lacks permission '{permission}'")
