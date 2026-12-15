import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.modules.employees import mx_ids

Status = Literal["active", "on_leave", "terminated"]
EmploymentType = Literal["full_time", "part_time", "contractor", "intern"]
# Contract types follow the Mexican Federal Labor Law (LFT) vocabulary.
ContractType = Literal["indefinite", "fixed_term", "project", "initial_training", "probation"]
WorkSchedule = Literal["day", "night", "mixed"]
PayFrequency = Literal["weekly", "biweekly", "monthly"]  # final pay cycles are decided before Phase 7
InfonavitType = Literal["percentage", "fixed_amount", "vsm"]
DocCategory = Literal["contract", "identification", "tax", "medical", "other"]


def _blank_to_none(v):
    return None if isinstance(v, str) and not v.strip() else v


class PersonalIn(BaseModel):
    personal_email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    birth_date: date | None = None
    nationality: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    street: str | None = Field(default=None, max_length=200)
    neighborhood: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=10)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    curp: str | None = None
    rfc: str | None = None
    nss: str | None = None

    @field_validator("curp", "rfc", "nss", "phone", "personal_email", mode="before")
    @classmethod
    def _blank(cls, v):
        return _blank_to_none(v)

    @field_validator("curp")
    @classmethod
    def _curp(cls, v: str | None):
        if v is None:
            return v
        v = v.strip().upper()
        if not mx_ids.is_valid_curp(v):
            raise ValueError("Invalid CURP (format or check digit)")
        return v

    @field_validator("rfc")
    @classmethod
    def _rfc(cls, v: str | None):
        if v is None:
            return v
        v = v.strip().upper()
        if not mx_ids.is_valid_rfc(v):
            raise ValueError("Invalid RFC format")
        return v

    @field_validator("nss")
    @classmethod
    def _nss(cls, v: str | None):
        if v is None:
            return v
        v = v.strip()
        if not mx_ids.is_valid_nss(v):
            raise ValueError("Invalid NSS (must be 11 digits with a valid check digit)")
        return v


class PayrollIn(BaseModel):
    pay_frequency: PayFrequency | None = None
    bank_name: str | None = Field(default=None, max_length=100)
    clabe: str | None = None
    infonavit_credit_number: str | None = Field(default=None, max_length=32)
    infonavit_discount_type: InfonavitType | None = None
    infonavit_discount_value: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=4)
    fonacot_credit_number: str | None = Field(default=None, max_length=32)

    @field_validator("clabe", "infonavit_credit_number", "fonacot_credit_number", mode="before")
    @classmethod
    def _blank(cls, v):
        return _blank_to_none(v)

    @field_validator("clabe")
    @classmethod
    def _clabe(cls, v: str | None):
        if v is None:
            return v
        v = v.strip()
        if not mx_ids.is_valid_clabe(v):
            raise ValueError("Invalid CLABE (18 digits with a valid check digit)")
        return v


class CompensationIn(BaseModel):
    effective_date: date
    daily_salary: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    sbc_daily: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    reason: str | None = Field(default=None, max_length=200)

    @field_validator("daily_salary", "sbc_daily")
    @classmethod
    def _money(cls, v: Decimal | None):
        return v.quantize(Decimal("0.01")) if v is not None else v  # money is always stored with 2 decimals


class EmployeeCoreFields(BaseModel):
    employee_number: str | None = Field(default=None, min_length=1, max_length=32)
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    mother_last_name: str | None = Field(default=None, max_length=100)
    work_email: EmailStr | None = None
    status: Status | None = None
    employment_type: EmploymentType | None = None
    contract_type: ContractType | None = None
    work_schedule: WorkSchedule | None = None
    hire_date: date | None = None
    termination_date: date | None = None
    termination_reason: str | None = Field(default=None, max_length=200)
    department_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    cost_center_id: uuid.UUID | None = None
    job_title_id: uuid.UUID | None = None
    manager_id: uuid.UUID | None = None

    @field_validator("work_email", "mother_last_name", mode="before")
    @classmethod
    def _blank(cls, v):
        return _blank_to_none(v)

    @field_validator("work_email")
    @classmethod
    def _lower(cls, v):
        return v.lower() if v else v


class EmployeeCreateIn(EmployeeCoreFields):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    hire_date: date
    personal: PersonalIn | None = None
    payroll: PayrollIn | None = None
    compensation: CompensationIn | None = None


class EmployeeUpdateIn(EmployeeCoreFields):
    personal: PersonalIn | None = None
    payroll: PayrollIn | None = None


class LinkUserIn(BaseModel):
    user_id: uuid.UUID | None


class EmergencyContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    relationship: str = Field(min_length=1, max_length=64)
    phone: str = Field(min_length=3, max_length=32)


class EmergencyContactsIn(BaseModel):
    contacts: list[EmergencyContactIn] = Field(max_length=10)


# ---------------------------------------------------------------- output
class RefOut(BaseModel):
    id: uuid.UUID
    name: str


class PersonRef(BaseModel):
    id: uuid.UUID
    full_name: str


class EmployeeListItem(BaseModel):
    id: uuid.UUID
    employee_number: str
    full_name: str
    first_name: str
    last_name: str
    work_email: str | None
    status: str
    hire_date: date
    job_title: RefOut | None
    department: RefOut | None
    location: RefOut | None
    manager: PersonRef | None


class EmergencyContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    relationship: str
    phone: str


class PersonalOut(BaseModel):
    personal_email: str | None
    phone: str | None
    birth_date: date | None
    nationality: str | None
    street: str | None
    neighborhood: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    country: str | None
    curp: str | None
    rfc: str | None
    nss: str | None
    emergency_contacts: list[EmergencyContactOut]


class CompensationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    effective_date: date
    daily_salary: Decimal
    sbc_daily: Decimal | None
    currency: str
    reason: str | None


class PayrollOut(BaseModel):
    pay_frequency: str | None
    bank_name: str | None
    clabe: str | None
    infonavit_credit_number: str | None
    infonavit_discount_type: str | None
    infonavit_discount_value: Decimal | None
    fonacot_credit_number: str | None
    current_compensation: CompensationOut | None


class AccessOut(BaseModel):
    personal: bool
    payroll: bool
    manage: bool
    compensation_manage: bool
    documents: bool
    is_self: bool


class EmployeeDetail(EmployeeListItem):
    employment_type: str
    contract_type: str | None
    work_schedule: str | None
    termination_date: date | None
    termination_reason: str | None
    cost_center: RefOut | None
    user_id: uuid.UUID | None
    mother_last_name: str | None
    personal: PersonalOut | None
    payroll: PayrollOut | None
    access: AccessOut


class EmployeeChangeOut(BaseModel):
    id: uuid.UUID
    changed_at: datetime
    changed_by_email: str | None
    changes: dict


class DocumentOut(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    category: str
    title: str
    filename: str
    content_type: str
    size_bytes: int
    expires_on: date | None
    uploaded_at: datetime


class ExpiringDocumentOut(DocumentOut):
    employee_name: str
    days_left: int


class ImportRowResult(BaseModel):
    row: int
    ok: bool
    employee_number: str | None = None
    errors: list[str] = []


class ImportReport(BaseModel):
    dry_run: bool
    total: int
    valid: int
    created: int
    rows: list[ImportRowResult]
    header_errors: list[str] = []


class OrgChartNode(BaseModel):
    id: uuid.UUID
    full_name: str
    job_title: str | None
    department: str | None
    status: str
    children: list["OrgChartNode"] = []
