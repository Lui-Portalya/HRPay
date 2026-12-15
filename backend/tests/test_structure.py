"""Structural guards: new tables/routes can't silently skip tenancy or auth."""

from fastapi.routing import APIRoute

from app.core.deps import get_auth, get_platform_admin
from app.core.models_base import TenantMixin
from app.models import Base

# Tables that deliberately have no company_id (global identity, auth plumbing).
GLOBAL_TABLES = {"companies", "users", "refresh_tokens", "password_reset_tokens", "outbox_emails"}

# Routes that are intentionally reachable without a session.
PUBLIC_ROUTES = {
    ("POST", "/api/auth/signup"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/refresh"),  # authenticated by refresh cookie + CSRF, checked in handler
    ("POST", "/api/auth/logout"),
    ("POST", "/api/auth/accept-invite"),
    ("GET", "/api/auth/invitation"),
    ("POST", "/api/auth/password-reset/request"),
    ("POST", "/api/auth/password-reset/confirm"),
    ("POST", "/api/platform/auth/login"),  # platform operators only; throttled
    ("POST", "/api/platform/auth/logout"),  # just clears cookies
    ("GET", "/api/health"),
}


def test_every_table_is_tenant_scoped_or_explicitly_global():
    for table in Base.metadata.sorted_tables:
        mapper = next(m for m in Base.registry.mappers if m.local_table is table)
        is_tenant = issubclass(mapper.class_, TenantMixin)
        has_company_col = "company_id" in table.c
        assert is_tenant == has_company_col, f"{table.name}: company_id column vs TenantMixin mismatch"
        if not is_tenant:
            assert table.name in GLOBAL_TABLES, (
                f"{table.name} is neither tenant-scoped nor whitelisted global"
            )


def _depends_on_auth(dependant) -> bool:
    return any(
        d.call in (get_auth, get_platform_admin) or _depends_on_auth(d) for d in dependant.dependencies
    )


def test_every_route_requires_auth_unless_public():
    for route in (r for r in _app().routes if isinstance(r, APIRoute)):
        for method in route.methods - {"HEAD", "OPTIONS"}:
            if (method, route.path) in PUBLIC_ROUTES:
                continue
            assert _depends_on_auth(route.dependant), f"{method} {route.path} is not authenticated"


def _app():
    from app.core.config import Settings
    from app.main import create_app

    return create_app(Settings(env="test", database_url="sqlite:///:memory:"))
