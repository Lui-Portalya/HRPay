import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select

from app.core import permissions as P
from app.core.cookies import (
    CSRF_COOKIE,
    CSRF_HEADER,
    REFRESH_COOKIE,
    clear_session_cookies,
    set_session_cookies,
)
from app.core.deps import AuthContext, AuthDep, DbDep, client_ip, require
from app.core.errors import AppError, not_found
from app.core.permissions import permissions_for
from app.modules.identity import service
from app.modules.identity.models import AuditLog, Invitation, Membership
from app.modules.identity.schemas import (
    AcceptInviteIn,
    AuditLogOut,
    CompanyOut,
    CompanyUpdateIn,
    InvitationCreateIn,
    InvitationLookupOut,
    InvitationOut,
    LoginIn,
    MemberOut,
    MembershipSummary,
    MemberUpdateIn,
    MeOut,
    Page,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    ResetLinkOut,
    SignupIn,
    SwitchCompanyIn,
    UserOut,
)

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
company_router = APIRouter(prefix="/api/company", tags=["company"])
users_router = APIRouter(prefix="/api/users", tags=["users"])
invitations_router = APIRouter(prefix="/api/invitations", tags=["invitations"])
audit_router = APIRouter(prefix="/api/audit-logs", tags=["audit"])

LimitQ = Annotated[int, Query(ge=1, le=200)]
OffsetQ = Annotated[int, Query(ge=0)]


def _me(db, auth: AuthContext) -> MeOut:
    from app.modules.employees.models import Employee

    employee_id = db.scalar(select(Employee.id).where(Employee.user_id == auth.user.id))
    return MeOut(
        employee_id=employee_id,
        user=UserOut.model_validate(auth.user),
        company=CompanyOut.model_validate(auth.company),
        role=auth.membership.role,
        permissions=sorted(auth.permissions),
        memberships=[
            MembershipSummary(company_id=m.company_id, company_name=m.company.name, role=m.role)
            for m in service.memberships_of(db, auth.user.id)
        ],
    )


def _login_response(db, request: Request, response: Response, user, company_id) -> MeOut:
    settings = request.app.state.settings
    access, refresh, csrf = service.start_session(db, settings, user, company_id)
    set_session_cookies(response, settings, access=access, refresh=refresh, csrf=csrf)
    membership = service.get_active_membership(db, user.id, company_id)
    auth = AuthContext(
        user=user,
        membership=membership,
        company=membership.company,
        permissions=permissions_for(membership.role),
        ip=client_ip(request),
    )
    return _me(db, auth)


# ------------------------------------------------------------------ auth
@auth_router.post("/signup", response_model=MeOut, status_code=201)
def signup(body: SignupIn, request: Request, response: Response, db: DbDep):
    user, company = service.signup(
        db,
        company_name=body.company_name,
        full_name=body.full_name,
        email=body.email,
        password=body.password,
        ip=client_ip(request),
    )
    return _login_response(db, request, response, user, company.id)


@auth_router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: DbDep):
    throttle = request.app.state.throttle
    key = f"{body.email}|{client_ip(request)}"
    if throttle.blocked(key):
        raise AppError(429, "too_many_attempts", "Too many failed attempts, try again later")
    try:
        user = service.authenticate(db, body.email, body.password)
    except AppError:
        throttle.record_failure(key)
        raise
    throttle.reset(key)
    membership = service.default_membership(db, user.id)
    from app.core.models_base import utcnow

    user.last_login_at = utcnow()
    out = _login_response(db, request, response, user, membership.company_id)
    service.audit(
        db,
        company_id=membership.company_id,
        actor_user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        ip=client_ip(request),
    )
    return out


@auth_router.post("/refresh", response_model=MeOut)
def refresh(request: Request, response: Response, db: DbDep):
    import hmac

    from app.core.deps import SAFE_METHODS  # noqa: F401  (documented: refresh is cookie-auth)

    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise AppError(401, "invalid_refresh", "Session expired, please sign in again")
    sent, expected = request.headers.get(CSRF_HEADER, ""), request.cookies.get(CSRF_COOKIE, "")
    if not sent or not expected or not hmac.compare_digest(sent, expected):
        raise AppError(403, "csrf_failed", "Missing or invalid CSRF token")
    settings = request.app.state.settings
    user, company_id, (access, new_refresh, csrf) = service.rotate_refresh(db, settings, raw)
    set_session_cookies(response, settings, access=access, refresh=new_refresh, csrf=csrf)
    membership = service.get_active_membership(db, user.id, company_id)
    auth = AuthContext(
        user=user,
        membership=membership,
        company=membership.company,
        permissions=permissions_for(membership.role),
        ip=client_ip(request),
    )
    return _me(db, auth)


@auth_router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DbDep):
    service.revoke_refresh_family(db, request.cookies.get(REFRESH_COOKIE))
    clear_session_cookies(response)
    response.status_code = 204


@auth_router.get("/me", response_model=MeOut)
def me(auth: AuthDep, db: DbDep):
    return _me(db, auth)


@auth_router.post("/switch-company", response_model=MeOut)
def switch_company(body: SwitchCompanyIn, request: Request, response: Response, auth: AuthDep, db: DbDep):
    service.get_active_membership(db, auth.user.id, body.company_id)  # 403 if not a member
    service.revoke_refresh_family(db, request.cookies.get(REFRESH_COOKIE))
    return _login_response(db, request, response, auth.user, body.company_id)


@auth_router.post("/accept-invite", response_model=MeOut)
def accept_invite(body: AcceptInviteIn, request: Request, response: Response, db: DbDep):
    throttle = request.app.state.throttle
    key = f"invite|{client_ip(request)}"
    if throttle.blocked(key):
        raise AppError(429, "too_many_attempts", "Too many failed attempts, try again later")
    try:
        user, inv = service.accept_invitation(
            db,
            token=body.token,
            full_name=body.full_name,
            password=body.password,
            ip=client_ip(request),
        )
    except AppError as e:
        if e.status in (401, 404):
            throttle.record_failure(key)
        raise
    return _login_response(db, request, response, user, inv.company_id)


@auth_router.get("/invitation", response_model=InvitationLookupOut)
def lookup_invitation(token: Annotated[str, Query(min_length=10, max_length=200)], db: DbDep):
    inv, exists = service.lookup_invitation(db, token)
    return InvitationLookupOut(
        email=inv.email, company_name=inv.company.name, role=inv.role, user_exists=exists
    )


@auth_router.post("/password-reset/request", response_model=ResetLinkOut)
def password_reset_request(body: PasswordResetRequestIn, request: Request, db: DbDep):
    settings = request.app.state.settings
    url = service.request_password_reset(db, settings, body.email)
    return ResetLinkOut(reset_url=url if settings.expose_links else None)


@auth_router.post("/password-reset/confirm", status_code=204)
def password_reset_confirm(body: PasswordResetConfirmIn, db: DbDep):
    service.confirm_password_reset(db, body.token, body.password)


# ------------------------------------------------------------------ company
@company_router.get("", response_model=CompanyOut)
def get_company(auth: Annotated[AuthContext, Depends(require(P.COMPANY_READ))]):
    return auth.company


@company_router.patch("", response_model=CompanyOut)
def update_company(
    body: CompanyUpdateIn,
    auth: Annotated[AuthContext, Depends(require(P.COMPANY_UPDATE))],
    db: DbDep,
):
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    before = {k: getattr(auth.company, k) for k in changes}
    for k, v in changes.items():
        setattr(auth.company, k, v)
    service.audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="company.updated",
        entity_type="company",
        entity_id=auth.company_id,
        details={"before": before, "after": changes},
        ip=auth.ip,
    )
    return auth.company


# ------------------------------------------------------------------ users / members
def _member_out(m: Membership) -> MemberOut:
    return MemberOut(
        id=m.id,
        user_id=m.user_id,
        email=m.user.email,
        full_name=m.user.full_name,
        role=m.role,
        status=m.status,
        created_at=m.created_at,
    )


@users_router.get("", response_model=Page[MemberOut])
def list_members(
    auth: Annotated[AuthContext, Depends(require(P.USERS_READ))],
    db: DbDep,
    limit: LimitQ = 50,
    offset: OffsetQ = 0,
):
    total = db.scalar(select(func.count(Membership.id))) or 0
    rows = db.scalars(
        select(Membership).order_by(Membership.created_at, Membership.id).limit(limit).offset(offset)
    ).unique()
    return Page[MemberOut](items=[_member_out(m) for m in rows], total=total, limit=limit, offset=offset)


def _get_member(db, membership_id: uuid.UUID) -> Membership:
    m = db.scalar(select(Membership).where(Membership.id == membership_id))
    if m is None:
        raise not_found("Member")
    return m


@users_router.patch("/{membership_id}", response_model=MemberOut)
def update_member(
    membership_id: uuid.UUID,
    body: MemberUpdateIn,
    auth: Annotated[AuthContext, Depends(require(P.USERS_MANAGE))],
    db: DbDep,
):
    target = _get_member(db, membership_id)
    service.update_member(
        db, target=target, actor=auth.membership, role=body.role, status=body.status, ip=auth.ip
    )
    return _member_out(target)


@users_router.delete("/{membership_id}", status_code=204)
def remove_member(
    membership_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(require(P.USERS_MANAGE))],
    db: DbDep,
):
    target = _get_member(db, membership_id)
    service.remove_member(db, target=target, actor=auth.membership, ip=auth.ip)


# ------------------------------------------------------------------ invitations
def _inv_out(inv: Invitation, url: str | None = None) -> InvitationOut:
    return InvitationOut(
        id=inv.id,
        email=inv.email,
        role=inv.role,
        expires_at=inv.expires_at,
        created_at=inv.created_at,
        accept_url=url,
    )


@invitations_router.post("", response_model=InvitationOut, status_code=201)
def create_invitation(
    body: InvitationCreateIn,
    request: Request,
    auth: Annotated[AuthContext, Depends(require(P.INVITATIONS_MANAGE))],
    db: DbDep,
):
    settings = request.app.state.settings
    inv, url = service.create_invitation(
        db,
        settings,
        company=auth.company,
        actor_id=auth.user.id,
        actor_role=auth.membership.role,
        email=body.email,
        role=body.role,
        ip=auth.ip,
    )
    return _inv_out(inv, url if settings.expose_links else None)


@invitations_router.get("", response_model=list[InvitationOut])
def list_invitations(auth: Annotated[AuthContext, Depends(require(P.INVITATIONS_MANAGE))], db: DbDep):
    from app.core.models_base import utcnow

    rows = db.scalars(
        select(Invitation)
        .where(
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > utcnow(),
        )
        .order_by(Invitation.created_at.desc())
    )
    return [_inv_out(i) for i in rows]


@invitations_router.delete("/{invitation_id}", status_code=204)
def revoke_invitation(
    invitation_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(require(P.INVITATIONS_MANAGE))],
    db: DbDep,
):
    from app.core.models_base import utcnow

    inv = db.scalar(select(Invitation).where(Invitation.id == invitation_id))
    if inv is None or inv.accepted_at is not None or inv.revoked_at is not None:
        raise not_found("Invitation")
    inv.revoked_at = utcnow()
    service.audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="invitation.revoked",
        entity_type="invitation",
        entity_id=inv.id,
        details={"email": inv.email},
        ip=auth.ip,
    )


# ------------------------------------------------------------------ audit log
@audit_router.get("", response_model=Page[AuditLogOut])
def list_audit_logs(
    auth: Annotated[AuthContext, Depends(require(P.AUDIT_READ))],
    db: DbDep,
    action: Annotated[str | None, Query(max_length=64)] = None,
    limit: LimitQ = 50,
    offset: OffsetQ = 0,
):
    q = select(AuditLog)
    cq = select(func.count(AuditLog.id))
    if action:
        q, cq = q.where(AuditLog.action == action), cq.where(AuditLog.action == action)
    total = db.scalar(cq) or 0
    rows = db.scalars(
        q.order_by(AuditLog.created_at.desc(), AuditLog.id).limit(limit).offset(offset)
    ).unique()
    items = [
        AuditLogOut(
            id=r.id,
            created_at=r.created_at,
            actor_email=r.actor.email if r.actor else None,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            details=r.details,
            ip=r.ip,
        )
        for r in rows
    ]
    return Page[AuditLogOut](items=items, total=total, limit=limit, offset=offset)
