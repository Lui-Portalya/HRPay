import re
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.models_base import utcnow
from app.core.permissions import Role, is_valid_role
from app.core.security import (
    burn_password_check,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)
from app.core.tenancy import tenant_bypass
from app.modules.identity.models import (
    AuditLog,
    Company,
    Invitation,
    Membership,
    OutboxEmail,
    PasswordResetToken,
    RefreshToken,
    User,
)


# ---------------------------------------------------------------- audit / outbox
def audit(
    db: Session,
    *,
    company_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: object | None = None,
    details: dict | None = None,
    ip: str | None = None,
) -> None:
    db.add(
        AuditLog(
            company_id=company_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            details=details,
            ip=ip,
        )
    )


def enqueue_email(db: Session, to: str, subject: str, body: str) -> None:
    db.add(OutboxEmail(to_address=to, subject=subject, body=body))


# ---------------------------------------------------------------- sessions
def start_session(
    db: Session,
    settings: Settings,
    user: User,
    company_id: uuid.UUID,
    family_id: uuid.UUID | None = None,
) -> tuple[str, str, str]:
    """Returns (access_jwt, refresh_cookie_value, csrf_token)."""
    from app.core.security import create_access_token

    secret = new_token()
    rt = RefreshToken(
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_token(secret),
        active_company_id=company_id,
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
    )
    db.add(rt)
    db.flush()
    access = create_access_token(
        secret=settings.secret_key,
        user_id=str(user.id),
        company_id=str(company_id),
        minutes=settings.access_token_minutes,
    )
    return access, f"{rt.id}.{secret}", new_token()


def rotate_refresh(db: Session, settings: Settings, raw: str) -> tuple[User, uuid.UUID, tuple[str, str, str]]:
    def invalid() -> AppError:
        return AppError(401, "invalid_refresh", "Session expired, please sign in again")

    try:
        rid_s, secret = raw.split(".", 1)
        rt = db.get(RefreshToken, uuid.UUID(rid_s))
    except ValueError:
        raise invalid() from None
    if rt is None or rt.token_hash != hash_token(secret):
        raise invalid()
    now = utcnow()
    if rt.revoked_at is not None:
        # Replay of an already-rotated token: assume theft, kill the whole family.
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise invalid()
    if rt.expires_at <= now:
        raise invalid()

    user = db.get(User, rt.user_id)
    with tenant_bypass(db):
        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == rt.user_id,
                Membership.company_id == rt.active_company_id,
                Membership.status == "active",
            )
        )
    if user is None or not user.is_active or membership is None:
        raise invalid()
    if membership.company.status != "active":
        raise invalid()

    rt.revoked_at = now
    tokens = start_session(db, settings, user, rt.active_company_id, family_id=rt.family_id)
    return user, rt.active_company_id, tokens


def revoke_refresh_family(db: Session, raw: str | None) -> None:
    if not raw:
        return
    try:
        rid_s, secret = raw.split(".", 1)
        rt = db.get(RefreshToken, uuid.UUID(rid_s))
    except ValueError:
        return
    if rt is not None and rt.token_hash == hash_token(secret):
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )


def revoke_all_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


# ---------------------------------------------------------------- signup / login
def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (s or "company")[:60]


def _unique_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    slug = base
    while db.scalar(select(Company.id).where(Company.slug == slug)) is not None:
        slug = f"{base}-{secrets.token_hex(2)}"
    return slug


def signup(
    db: Session, *, company_name: str, full_name: str, email: str, password: str, ip: str | None
) -> tuple[User, Company]:
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise conflict("email_taken", "An account with this email already exists")
    company = Company(name=company_name.strip(), slug=_unique_slug(db, company_name))
    user = User(email=email, full_name=full_name.strip(), password_hash=hash_password(password))
    db.add_all([company, user])
    db.flush()
    db.add(Membership(company_id=company.id, user_id=user.id, role=Role.OWNER))
    audit(
        db,
        company_id=company.id,
        actor_user_id=user.id,
        action="company.created",
        entity_type="company",
        entity_id=company.id,
        ip=ip,
    )
    return user, company


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        burn_password_check(password)
        raise AppError(401, "invalid_credentials", "Incorrect email or password")
    if not verify_password(password, user.password_hash) or not user.is_active:
        raise AppError(401, "invalid_credentials", "Incorrect email or password")
    return user


def default_membership(db: Session, user_id: uuid.UUID) -> Membership:
    with tenant_bypass(db):
        m = db.scalars(
            select(Membership)
            .join(Company, Company.id == Membership.company_id)
            .where(Membership.user_id == user_id, Membership.status == "active", Company.status == "active")
            .order_by(Membership.created_at)
        ).first()
        any_suspended = m is None and (
            db.scalar(
                select(Membership.id)
                .join(Company, Company.id == Membership.company_id)
                .where(
                    Membership.user_id == user_id, Membership.status == "active", Company.status != "active"
                )
            )
            is not None
        )
    if m is None:
        if any_suspended:
            raise AppError(403, "company_suspended", "Your company has been suspended")
        raise forbidden("This account has no active company membership")
    return m


def memberships_of(db: Session, user_id: uuid.UUID) -> list[Membership]:
    with tenant_bypass(db):
        return list(
            db.scalars(
                select(Membership)
                .join(Company, Company.id == Membership.company_id)
                .where(
                    Membership.user_id == user_id, Membership.status == "active", Company.status == "active"
                )
                .order_by(Membership.created_at)
            )
        )


def get_active_membership(db: Session, user_id: uuid.UUID, company_id: uuid.UUID) -> Membership:
    with tenant_bypass(db):
        m = db.scalar(
            select(Membership).where(
                Membership.user_id == user_id,
                Membership.company_id == company_id,
                Membership.status == "active",
            )
        )
    if m is None or m.company.status != "active":
        raise forbidden("You are not a member of that company")
    return m


# ---------------------------------------------------------------- password reset
def request_password_reset(db: Session, settings: Settings, email: str) -> str | None:
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is None:
        return None
    token = new_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(minutes=settings.reset_ttl_minutes),
        )
    )
    url = f"{settings.web_base_url}/reset-password?token={token}"
    enqueue_email(db, user.email, "Reset your HRPay password", f"Reset your password: {url}")
    return url


def confirm_password_reset(db: Session, token: str, new_password: str) -> None:
    prt = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token)))
    if prt is None or prt.used_at is not None or prt.expires_at <= utcnow():
        raise bad_request("invalid_token", "This reset link is invalid or has expired")
    user = db.get(User, prt.user_id)
    assert user is not None
    user.password_hash = hash_password(new_password)
    prt.used_at = utcnow()
    revoke_all_sessions(db, user.id)


# ---------------------------------------------------------------- invitations
def _assert_can_grant(actor_role: str, target_role: str) -> None:
    if not is_valid_role(target_role):
        raise bad_request("invalid_role", f"Unknown role '{target_role}'")
    if target_role == Role.OWNER and actor_role != Role.OWNER:
        raise forbidden("Only an owner can grant the owner role")


def create_invitation(
    db: Session,
    settings: Settings,
    *,
    company: Company,
    actor_id: uuid.UUID,
    actor_role: str,
    email: str,
    role: str,
    ip: str | None,
) -> tuple[Invitation, str]:
    _assert_can_grant(actor_role, role)
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        already = db.scalar(
            select(Membership.id).where(Membership.user_id == existing_user.id)
        )  # auto-scoped to the current company
        if already is not None:
            raise conflict("already_member", "This person is already a member of the company")
    # Replace any earlier pending invite for the same address.
    for old in db.scalars(
        select(Invitation).where(
            Invitation.email == email,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
    ):
        old.revoked_at = utcnow()
    token = new_token()
    inv = Invitation(
        company_id=company.id,
        email=email,
        role=role,
        token_hash=hash_token(token),
        expires_at=utcnow() + timedelta(days=settings.invite_ttl_days),
        invited_by_user_id=actor_id,
    )
    db.add(inv)
    db.flush()
    url = f"{settings.web_base_url}/accept-invite?token={token}"
    enqueue_email(db, email, f"You're invited to {company.name} on HRPay", f"Accept your invitation: {url}")
    audit(
        db,
        company_id=company.id,
        actor_user_id=actor_id,
        action="invitation.created",
        entity_type="invitation",
        entity_id=inv.id,
        details={"email": email, "role": role},
        ip=ip,
    )
    return inv, url


def _valid_invitation(db: Session, token: str) -> Invitation:
    with tenant_bypass(db):
        inv = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(token)))
    if inv is None or inv.accepted_at is not None or inv.revoked_at is not None or inv.expires_at <= utcnow():
        raise not_found("Invitation")
    return inv


def lookup_invitation(db: Session, token: str) -> tuple[Invitation, bool]:
    inv = _valid_invitation(db, token)
    exists = db.scalar(select(User.id).where(User.email == inv.email)) is not None
    return inv, exists


def accept_invitation(
    db: Session, *, token: str, full_name: str | None, password: str, ip: str | None
) -> tuple[User, Invitation]:
    inv = _valid_invitation(db, token)
    user = db.scalar(select(User).where(User.email == inv.email))
    if user is None:
        from app.modules.identity.schemas import PASSWORD_MIN

        if not full_name or not full_name.strip():
            raise bad_request("full_name_required", "Your name is required")
        if len(password) < PASSWORD_MIN:
            raise bad_request("weak_password", f"Password must be at least {PASSWORD_MIN} characters")
        user = User(email=inv.email, full_name=full_name.strip(), password_hash=hash_password(password))
        db.add(user)
        db.flush()
    else:
        if not verify_password(password, user.password_hash):
            raise AppError(401, "invalid_credentials", "Incorrect password for this account")
        with tenant_bypass(db):
            exists = db.scalar(
                select(Membership.id).where(
                    Membership.user_id == user.id, Membership.company_id == inv.company_id
                )
            )
        if exists is not None:
            raise conflict("already_member", "You are already a member of this company")
    db.add(Membership(company_id=inv.company_id, user_id=user.id, role=inv.role))
    inv.accepted_at = utcnow()
    audit(
        db,
        company_id=inv.company_id,
        actor_user_id=user.id,
        action="invitation.accepted",
        entity_type="invitation",
        entity_id=inv.id,
        details={"role": inv.role},
        ip=ip,
    )
    return user, inv


# ---------------------------------------------------------------- members
def _other_active_owner_exists(db: Session, excluding: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(func.count(Membership.id)).where(
                Membership.role == Role.OWNER,
                Membership.status == "active",
                Membership.id != excluding,
            )
        )
        or 0
    ) > 0


def update_member(
    db: Session,
    *,
    target: Membership,
    actor: Membership,
    role: str | None,
    status: str | None,
    ip: str | None,
) -> Membership:
    if target.id == actor.id:
        raise bad_request("self_change", "You cannot change your own role or status")
    if target.role == Role.OWNER and actor.role != Role.OWNER:
        raise forbidden("Only an owner can modify an owner")
    before = {"role": target.role, "status": target.status}
    if role is not None and role != target.role:
        _assert_can_grant(actor.role, role)
        target.role = role
    if status is not None:
        target.status = status
    if before["role"] == Role.OWNER and (target.role != Role.OWNER or target.status != "active"):
        if not _other_active_owner_exists(db, target.id):
            raise conflict("last_owner", "A company must keep at least one active owner")
    audit(
        db,
        company_id=target.company_id,
        actor_user_id=actor.user_id,
        action="member.updated",
        entity_type="membership",
        entity_id=target.id,
        details={"before": before, "after": {"role": target.role, "status": target.status}},
        ip=ip,
    )
    return target


def remove_member(db: Session, *, target: Membership, actor: Membership, ip: str | None) -> None:
    if target.id == actor.id:
        raise bad_request("self_change", "You cannot remove yourself")
    if target.role == Role.OWNER:
        if actor.role != Role.OWNER:
            raise forbidden("Only an owner can remove an owner")
        if not _other_active_owner_exists(db, target.id):
            raise conflict("last_owner", "A company must keep at least one active owner")
    audit(
        db,
        company_id=target.company_id,
        actor_user_id=actor.user_id,
        action="member.removed",
        entity_type="membership",
        entity_id=target.id,
        details={"email": target.user.email, "role": target.role},
        ip=ip,
    )
    db.delete(target)
