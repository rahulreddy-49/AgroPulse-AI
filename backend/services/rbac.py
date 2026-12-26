"""
Capability-based Role-Based Access Control (RBAC) across the 7 canonical AgroPulse roles.
Permissions must be evaluated via Permission checks rather than ad-hoc role comparisons.
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, FrozenSet, List


class Role(str, Enum):
    FARMER = "FARMER"
    TRADER = "TRADER"
    FPO = "FPO"
    AGRICULTURAL_BUSINESS = "AGRICULTURAL_BUSINESS"
    RESEARCHER = "RESEARCHER"
    AGRICULTURAL_ADVISOR = "AGRICULTURAL_ADVISOR"
    PLATFORM_ADMIN = "PLATFORM_ADMIN"


class Permission(str, Enum):
    PUBLIC_MARKET_READ = "PUBLIC_MARKET_READ"
    AUTHENTICATED_READ = "AUTHENTICATED_READ"
    OWN_PREFERENCES_READ = "OWN_PREFERENCES_READ"
    OWN_PREFERENCES_WRITE = "OWN_PREFERENCES_WRITE"
    MARKET_PREP_WORKFLOW = "MARKET_PREP_WORKFLOW"
    RESEARCH_DATA_EXPORT = "RESEARCH_DATA_EXPORT"
    ADVISORY_WORKFLOW = "ADVISORY_WORKFLOW"
    ADMIN_INGEST_SOURCE = "ADMIN_INGEST_SOURCE"
    ADMIN_ML_UPLOAD = "ADMIN_ML_UPLOAD"
    ADMIN_USER_MANAGE = "ADMIN_USER_MANAGE"
    ADMIN_AUDIT_READ = "ADMIN_AUDIT_READ"
    ADMIN_SECURITY_MANAGE = "ADMIN_SECURITY_MANAGE"


_BASE_AUTHENTICATED: FrozenSet[Permission] = frozenset(
    {
        Permission.PUBLIC_MARKET_READ,
        Permission.AUTHENTICATED_READ,
        Permission.OWN_PREFERENCES_READ,
        Permission.OWN_PREFERENCES_WRITE,
    }
)

ROLE_PERMISSIONS: Dict[Role, FrozenSet[Permission]] = {
    Role.FARMER: _BASE_AUTHENTICATED
    | frozenset(
        {
            Permission.MARKET_PREP_WORKFLOW,
        }
    ),
    Role.TRADER: _BASE_AUTHENTICATED
    | frozenset(
        {
            Permission.MARKET_PREP_WORKFLOW,
        }
    ),
    Role.FPO: _BASE_AUTHENTICATED
    | frozenset(
        {
            Permission.MARKET_PREP_WORKFLOW,
        }
    ),
    Role.AGRICULTURAL_BUSINESS: _BASE_AUTHENTICATED
    | frozenset(
        {
            Permission.RESEARCH_DATA_EXPORT,
        }
    ),
    Role.RESEARCHER: _BASE_AUTHENTICATED
    | frozenset(
        {
            Permission.RESEARCH_DATA_EXPORT,
        }
    ),
    Role.AGRICULTURAL_ADVISOR: _BASE_AUTHENTICATED
    | frozenset(
        {
            Permission.ADVISORY_WORKFLOW,
        }
    ),
    Role.PLATFORM_ADMIN: _BASE_AUTHENTICATED
    | frozenset(
        {
            Permission.MARKET_PREP_WORKFLOW,
            Permission.RESEARCH_DATA_EXPORT,
            Permission.ADVISORY_WORKFLOW,
            Permission.ADMIN_INGEST_SOURCE,
            Permission.ADMIN_ML_UPLOAD,
            Permission.ADMIN_USER_MANAGE,
            Permission.ADMIN_AUDIT_READ,
            Permission.ADMIN_SECURITY_MANAGE,
        }
    ),
}


def parse_role(raw_role: str | Role) -> Role:
    if isinstance(raw_role, Role):
        return raw_role
    cleaned = str(raw_role or "").strip().upper()
    return Role(cleaned)


def has_permission(role: str | Role, permission: Permission) -> bool:
    try:
        resolved = parse_role(role)
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS.get(resolved, frozenset())


def permissions_for_role(role: str | Role) -> List[str]:
    try:
        resolved = parse_role(role)
    except ValueError:
        return []
    return sorted(p.value for p in ROLE_PERMISSIONS.get(resolved, frozenset()))
