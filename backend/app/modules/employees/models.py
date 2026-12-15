import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.crypto import EncryptedDecimal, EncryptedString
from app.core.models_base import Base, IdMixin, TenantMixin, TimestampMixin, UTCDateTime, utcnow


class Employee(IdMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("company_id", "employee_number"),
        UniqueConstraint("company_id", "user_id"),
        UniqueConstraint("company_id", "curp_idx"),
        UniqueConstraint("company_id", "nss_idx"),
        Index("ix_employees_company_lastname", "company_id", "last_name", "first_name"),
    )

    employee_number: Mapped[str] = mapped_column(String(32), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # --- core (visible in the directory)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    mother_last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    work_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    employment_type: Mapped[str] = mapped_column(String(16), default="full_time", nullable=False)
    contract_type: Mapped[str | None] = mapped_column(String(24), nullable=True)
    work_schedule: Mapped[str | None] = mapped_column(String(8), nullable=True)
    hire_date: Mapped[date] = mapped_column(Date, nullable=False)
    termination_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    termination_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("locations.id", ondelete="RESTRICT"), nullable=True
    )
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cost_centers.id", ondelete="RESTRICT"), nullable=True
    )
    job_title_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("job_titles.id", ondelete="RESTRICT"), nullable=True
    )
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("employees.id", ondelete="SET NULL"), nullable=True
    )

    department = relationship("Department", lazy="joined")
    location = relationship("Location", lazy="joined")
    cost_center = relationship("CostCenter", lazy="joined")
    job_title = relationship("JobTitle", lazy="joined")
    manager = relationship("Employee", remote_side="Employee.id", lazy="selectin")

    # --- personal (employees:read_sensitive, or the employee themselves)
    personal_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    nationality: Mapped[str | None] = mapped_column(String(2), nullable=True)
    street: Mapped[str | None] = mapped_column(String(200), nullable=True)
    neighborhood: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    curp: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    curp_idx: Mapped[str | None] = mapped_column(String(64), nullable=True)  # blind index
    rfc: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    nss: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    nss_idx: Mapped[str | None] = mapped_column(String(64), nullable=True)  # blind index

    # --- payroll data (compensation:read, or the employee themselves)
    pay_frequency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    clabe: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    infonavit_credit_number: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    infonavit_discount_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    infonavit_discount_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    fonacot_credit_number: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)


class CompensationRecord(IdMixin, TenantMixin, Base):
    """Salary history. Current salary = latest record with effective_date <= today."""

    __tablename__ = "compensation_records"
    __table_args__ = (Index("ix_comp_employee_effective", "employee_id", "effective_date"),)

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False
    )
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    daily_salary: Mapped[Decimal] = mapped_column(EncryptedDecimal, nullable=False)
    sbc_daily: Mapped[Decimal | None] = mapped_column(EncryptedDecimal, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="MXN", nullable=False)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class EmergencyContact(IdMixin, TenantMixin, Base):
    __tablename__ = "emergency_contacts"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("employees.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    relationship_: Mapped[str] = mapped_column("relationship", String(64), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)


class EmployeeChange(IdMixin, TenantMixin, Base):
    """Who changed what on an employee record. Sensitive values are never stored here."""

    __tablename__ = "employee_changes"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("employees.id", ondelete="CASCADE"), index=True, nullable=False
    )
    changed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    changes: Mapped[dict] = mapped_column(JSON, nullable=False)


class Document(IdMixin, TenantMixin, Base):
    __tablename__ = "documents"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("employees.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(200), nullable=False)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
