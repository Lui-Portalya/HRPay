import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

PASSWORD_MIN = 10


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


def _norm_email(v: str) -> str:
    return v.strip().lower()


class _Email(BaseModel):
    email: EmailStr

    @field_validator("email", mode="after")
    @classmethod
    def _lower(cls, v: str) -> str:
        return _norm_email(v)


class SignupIn(_Email):
    company_name: str = Field(min_length=2, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=PASSWORD_MIN, max_length=200)


class LoginIn(_Email):
    password: str = Field(min_length=1, max_length=200)


class SwitchCompanyIn(BaseModel):
    company_id: uuid.UUID


class AcceptInviteIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    full_name: str | None = Field(default=None, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class PasswordResetRequestIn(_Email):
    pass


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=PASSWORD_MIN, max_length=200)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    slug: str
    locale: str
    timezone: str
    currency: str


class CompanyUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    locale: str | None = Field(default=None, pattern=r"^(en|es-MX)$")
    timezone: str | None = Field(default=None, max_length=64)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class MembershipSummary(BaseModel):
    company_id: uuid.UUID
    company_name: str
    role: str


class MeOut(BaseModel):
    user: UserOut
    company: CompanyOut
    role: str
    permissions: list[str]
    memberships: list[MembershipSummary]
    employee_id: uuid.UUID | None = None


class MemberOut(BaseModel):
    id: uuid.UUID  # membership id
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    status: str
    created_at: datetime


class MemberUpdateIn(BaseModel):
    role: str | None = None
    status: str | None = Field(default=None, pattern=r"^(active|suspended)$")


class InvitationCreateIn(_Email):
    role: str


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    expires_at: datetime
    created_at: datetime
    accept_url: str | None = None  # only when HRPAY_EXPOSE_LINKS is on (dev/e2e)


class InvitationLookupOut(BaseModel):
    email: str
    company_name: str
    role: str
    user_exists: bool


class ResetLinkOut(BaseModel):
    ok: bool = True
    reset_url: str | None = None  # only when HRPAY_EXPOSE_LINKS is on (dev/e2e)


class AuditLogOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    actor_email: str | None
    action: str
    entity_type: str
    entity_id: str | None
    details: dict | None
    ip: str | None
