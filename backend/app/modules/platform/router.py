"""Platform console: cross-company operations for the people who run HRPay itself.

Deliberately narrow. It exposes companies, their member *accounts* and aggregate counts,
never employee records, salaries or documents. Everything here uses ``tenant_bypass`` on
purpose and every state change is written to the affected company's audit log.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import func, select

from app.core.cookies import clear_platform_cookies, set_platform_cookies
from app.core.deps import DbDep, PlatformAdminDep, client_ip
from app.core.errors import AppError, not_found
from app.core.models_base import utcnow
from app.core.security import create_platform_token, new_token
from app.core.tenancy import tenant_bypass
from app.modules.employees.models import Employee
from app.modules.identity import service
from app.modules.identity.models import Company, Membership, User
from app.modules.platform.schemas import (
    CompanyStatusIn,
    Page,
    PlatformCompanyDetail,
    PlatformCompanyOut,
    PlatformLoginIn,
    PlatformMemberOut,
    PlatformMeOut,
    PlatformStatsOut,
)

router = APIRouter(prefix="/api/platform", tags=["platform"])


def _me(user: User) -> PlatformMeOut:
    return PlatformMeOut(id=user.id, email=user.email, full_name=user.full_name)


@router.post("/auth/login", response_model=PlatformMeOut)
def login(body: PlatformLoginIn, request: Request, response: Response, db: DbDep):
    throttle = request.app.state.throttle
    key = f"platform|{body.email}|{client_ip(request)}"
    if throttle.blocked(key):
        raise AppError(429, "too_many_attempts", "Too many failed attempts, try again later")
    try:
        user = service.authenticate(db, body.email, body.password)
        if not user.is_platform_admin:
            # Same message as a wrong password: do not reveal which accounts are operators.
            raise AppError(401, "invalid_credentials", "Incorrect email or password")
    except AppError:
        throttle.record_failure(key)
        raise
    throttle.reset(key)
    settings = request.app.state.settings
    user.last_login_at = utcnow()
    token = create_platform_token(
        secret=settings.secret_key, user_id=str(user.id), minutes=settings.platform_session_minutes
    )
    set_platform_cookies(response, settings, token=token, csrf=new_token())
    return _me(user)


@router.post("/auth/logout", status_code=204)
def logout(response: Response):
    clear_platform_cookies(response)


@router.get("/me", response_model=PlatformMeOut)
def me(admin: PlatformAdminDep):
    return _me(admin)


@router.get("/stats", response_model=PlatformStatsOut)
def stats(admin: PlatformAdminDep, db: DbDep):
    with tenant_bypass(db):
        statuses = dict(
            db.execute(select(Company.status, func.count(Company.id)).group_by(Company.status)).all()
        )
        users = db.scalar(select(func.count(User.id))) or 0
        employees = db.scalar(select(func.count(Employee.id))) or 0
    return PlatformStatsOut(
        companies=sum(statuses.values()),
        active_companies=statuses.get("active", 0),
        suspended_companies=statuses.get("suspended", 0),
        users=users,
        employees=employees,
    )


def _counts(db, ids: list[uuid.UUID]) -> tuple[dict, dict]:
    members = dict(
        db.execute(
            select(Membership.company_id, func.count(Membership.id))
            .where(Membership.company_id.in_(ids))
            .group_by(Membership.company_id)
        ).all()
    )
    employees = dict(
        db.execute(
            select(Employee.company_id, func.count(Employee.id))
            .where(Employee.company_id.in_(ids))
            .group_by(Employee.company_id)
        ).all()
    )
    return members, employees


def _company_out(c: Company, members: dict, employees: dict) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "slug": c.slug,
        "status": c.status,
        "created_at": c.created_at,
        "member_count": members.get(c.id, 0),
        "employee_count": employees.get(c.id, 0),
    }


@router.get("/companies", response_model=Page[PlatformCompanyOut])
def list_companies(
    admin: PlatformAdminDep,
    db: DbDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(pattern=r"^(active|suspended)$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    with tenant_bypass(db):
        stmt = select(Company)
        if q:
            like = f"%{q.strip().lower()}%"
            stmt = stmt.where(func.lower(Company.name).like(like) | func.lower(Company.slug).like(like))
        if status:
            stmt = stmt.where(Company.status == status)
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = list(db.scalars(stmt.order_by(Company.created_at, Company.name).limit(limit).offset(offset)))
        members, employees = _counts(db, [c.id for c in rows])
    return Page(
        items=[_company_out(c, members, employees) for c in rows], total=total, limit=limit, offset=offset
    )


def _detail(db, company: Company) -> PlatformCompanyDetail:
    with tenant_bypass(db):
        members, employees = _counts(db, [company.id])
        ms = list(
            db.scalars(
                select(Membership).where(Membership.company_id == company.id).order_by(Membership.created_at)
            )
        )
    return PlatformCompanyDetail(
        **_company_out(company, members, employees),
        locale=company.locale,
        timezone=company.timezone,
        currency=company.currency,
        suspended_at=company.suspended_at,
        suspended_reason=company.suspended_reason,
        members=[
            PlatformMemberOut(
                user_id=m.user_id,
                email=m.user.email,
                full_name=m.user.full_name,
                role=m.role,
                status=m.status,
                last_login_at=m.user.last_login_at,
            )
            for m in ms
        ],
    )


def _get_company(db, company_id: uuid.UUID) -> Company:
    with tenant_bypass(db):
        company = db.get(Company, company_id)
    if company is None:
        raise not_found("Company")
    return company


@router.get("/companies/{company_id}", response_model=PlatformCompanyDetail)
def get_company(company_id: uuid.UUID, admin: PlatformAdminDep, db: DbDep):
    return _detail(db, _get_company(db, company_id))


@router.patch("/companies/{company_id}/status", response_model=PlatformCompanyDetail)
def set_company_status(
    company_id: uuid.UUID, body: CompanyStatusIn, request: Request, admin: PlatformAdminDep, db: DbDep
):
    company = _get_company(db, company_id)
    if company.status != body.status:
        suspending = body.status == "suspended"
        company.status = body.status
        company.suspended_at = utcnow() if suspending else None
        company.suspended_reason = (body.reason or None) if suspending else None
        with tenant_bypass(db):
            service.audit(
                db,
                company_id=company.id,
                actor_user_id=admin.id,
                action="platform.company_suspended" if suspending else "platform.company_reactivated",
                entity_type="company",
                entity_id=company.id,
                details={"reason": body.reason} if suspending and body.reason else None,
                ip=client_ip(request),
            )
            db.flush()
    return _detail(db, company)
