import hmac
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cookies import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER, PLATFORM_COOKIE
from app.core.db import get_db
from app.core.errors import AppError, forbidden
from app.core.permissions import permissions_for
from app.core.security import decode_access_token, decode_platform_token
from app.core.tenancy import set_tenant, tenant_bypass
from app.modules.identity.models import Company, Membership, User

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

DbDep = Annotated[Session, Depends(get_db)]


@dataclass
class AuthContext:
    user: User
    membership: Membership
    company: Company
    permissions: frozenset[str]
    ip: str | None

    @property
    def company_id(self) -> uuid.UUID:
        return self.company.id


def _unauth() -> AppError:
    return AppError(401, "unauthenticated", "Authentication required")


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_auth(request: Request, db: DbDep) -> AuthContext:
    settings = request.app.state.settings
    token = request.cookies.get(ACCESS_COOKIE)
    via_cookie = token is not None
    if token is None:
        header = request.headers.get("authorization", "")
        if header.lower().startswith("bearer "):
            token = header[7:].strip()
    if not token:
        raise _unauth()

    payload = decode_access_token(token, settings.secret_key)
    if payload is None:
        raise _unauth()

    if via_cookie and request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        expected = request.cookies.get(CSRF_COOKIE, "")
        if not sent or not expected or not hmac.compare_digest(sent, expected):
            raise AppError(403, "csrf_failed", "Missing or invalid CSRF token")

    try:
        user_id = uuid.UUID(payload["sub"])
        company_id = uuid.UUID(payload["cid"])
    except ValueError:
        raise _unauth() from None

    with tenant_bypass(db):
        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == user_id,
                Membership.company_id == company_id,
                Membership.status == "active",
            )
        )
    if membership is None or not membership.user.is_active:
        raise _unauth()
    if membership.company.status != "active":
        raise AppError(403, "company_suspended", "This company has been suspended")

    set_tenant(db, company_id)
    return AuthContext(
        user=membership.user,
        membership=membership,
        company=membership.company,
        permissions=permissions_for(membership.role),
        ip=client_ip(request),
    )


AuthDep = Annotated[AuthContext, Depends(get_auth)]


def require(permission: str) -> Callable[[AuthContext], AuthContext]:
    def checker(auth: AuthDep) -> AuthContext:
        if permission not in auth.permissions:
            raise forbidden()
        return auth

    return checker


def get_platform_admin(request: Request, db: DbDep) -> User:
    """Authenticates a platform operator. Uses its own cookie/token type, scoped to /api/platform."""
    settings = request.app.state.settings
    token = request.cookies.get(PLATFORM_COOKIE)
    via_cookie = token is not None
    if token is None:
        header = request.headers.get("authorization", "")
        if header.lower().startswith("bearer "):
            token = header[7:].strip()
    payload = decode_platform_token(token, settings.secret_key) if token else None
    if payload is None:
        raise _unauth()
    if via_cookie and request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        expected = request.cookies.get(CSRF_COOKIE, "")
        if not sent or not expected or not hmac.compare_digest(sent, expected):
            raise AppError(403, "csrf_failed", "Missing or invalid CSRF token")
    try:
        user_id = uuid.UUID(payload["sub"])
    except ValueError:
        raise _unauth() from None
    with tenant_bypass(db):
        user = db.get(User, user_id)
    if user is None or not user.is_active or not user.is_platform_admin:
        raise _unauth()
    return user


PlatformAdminDep = Annotated[User, Depends(get_platform_admin)]
