import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


class PlatformLoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email", mode="after")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()


class PlatformMeOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str


class PlatformCompanyOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    status: str
    created_at: datetime
    member_count: int
    employee_count: int


class PlatformMemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    status: str
    last_login_at: datetime | None


class PlatformCompanyDetail(PlatformCompanyOut):
    locale: str
    timezone: str
    currency: str
    suspended_at: datetime | None
    suspended_reason: str | None
    members: list[PlatformMemberOut]


class CompanyStatusIn(BaseModel):
    status: str = Field(pattern=r"^(active|suspended)$")
    reason: str | None = Field(default=None, max_length=500)


class PlatformStatsOut(BaseModel):
    companies: int
    active_companies: int
    suspended_companies: int
    users: int
    employees: int


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
