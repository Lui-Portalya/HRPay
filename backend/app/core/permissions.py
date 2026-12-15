"""Role -> permission map. Enforced on the server only (UI hiding is cosmetic)."""

from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    HR_ADMIN = "hr_admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"
    PAYROLL = "payroll"
    AUDITOR = "auditor"


COMPANY_READ = "company:read"
COMPANY_UPDATE = "company:update"
USERS_READ = "users:read"
USERS_MANAGE = "users:manage"
INVITATIONS_MANAGE = "invitations:manage"
AUDIT_READ = "audit:read"
# Phase 2: core HR
ORG_READ = "org:read"
ORG_MANAGE = "org:manage"
EMPLOYEES_READ = "employees:read"  # directory-level fields
EMPLOYEES_MANAGE = "employees:manage"
EMPLOYEES_READ_SENSITIVE = "employees:read_sensitive"  # personal data, CURP/RFC/NSS, addresses
COMPENSATION_READ = "compensation:read"  # salary, SBC, bank, Infonavit/FONACOT
COMPENSATION_MANAGE = "compensation:manage"
DOCUMENTS_READ = "documents:read"
DOCUMENTS_MANAGE = "documents:manage"

ALL_PERMISSIONS = frozenset(
    {
        COMPANY_READ,
        COMPANY_UPDATE,
        USERS_READ,
        USERS_MANAGE,
        INVITATIONS_MANAGE,
        AUDIT_READ,
        ORG_READ,
        ORG_MANAGE,
        EMPLOYEES_READ,
        EMPLOYEES_MANAGE,
        EMPLOYEES_READ_SENSITIVE,
        COMPENSATION_READ,
        COMPENSATION_MANAGE,
        DOCUMENTS_READ,
        DOCUMENTS_MANAGE,
    }
)

_BASIC = {COMPANY_READ, ORG_READ, EMPLOYEES_READ}

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    Role.OWNER: ALL_PERMISSIONS,
    Role.HR_ADMIN: ALL_PERMISSIONS,
    Role.MANAGER: frozenset(_BASIC | {USERS_READ}),
    Role.EMPLOYEE: frozenset(_BASIC),
    Role.PAYROLL: frozenset(
        _BASIC
        | {USERS_READ, EMPLOYEES_READ_SENSITIVE, COMPENSATION_READ, COMPENSATION_MANAGE, DOCUMENTS_READ}
    ),
    Role.AUDITOR: frozenset(_BASIC | {USERS_READ, AUDIT_READ}),
}


def permissions_for(role: str) -> frozenset[str]:
    return ROLE_PERMISSIONS.get(role, frozenset())


def is_valid_role(role: str) -> bool:
    return role in {r.value for r in Role}
