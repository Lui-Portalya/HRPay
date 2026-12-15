import uuid
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.core.crypto import blind_index
from app.core.deps import AuthContext
from app.core.errors import AppError, bad_request, conflict, forbidden
from app.core.queries import ref_or_422
from app.modules.employees import schemas as S
from app.modules.employees.models import (
    CompensationRecord,
    Employee,
    EmployeeChange,
)
from app.modules.identity.models import Membership
from app.modules.identity.service import audit
from app.modules.org.models import CostCenter, Department, JobTitle, Location

CORE_FIELDS = (
    "employee_number first_name last_name mother_last_name work_email status employment_type "
    "contract_type work_schedule hire_date termination_date termination_reason department_id "
    "location_id cost_center_id job_title_id manager_id"
).split()
PERSONAL_FIELDS = (
    "personal_email phone birth_date nationality street neighborhood city state postal_code country "
    "curp rfc nss"
).split()
PAYROLL_FIELDS = (
    "pay_frequency bank_name clabe infonavit_credit_number infonavit_discount_type "
    "infonavit_discount_value fonacot_credit_number"
).split()
REQUIRED = {"first_name", "last_name", "hire_date", "employee_number", "status", "employment_type"}
REFS = {
    "department_id": (Department, "department"),
    "location_id": (Location, "location"),
    "cost_center_id": (CostCenter, "cost_center"),
    "job_title_id": (JobTitle, "job_title"),
    "manager_id": (Employee, "manager"),
}


def full_name(e: Employee) -> str:
    return " ".join(p for p in (e.first_name, e.last_name, e.mother_last_name) if p)


def _ref(obj) -> S.RefOut | None:
    return S.RefOut(id=obj.id, name=getattr(obj, "name", None) or obj.code) if obj else None


def to_list_item(e: Employee) -> S.EmployeeListItem:
    return S.EmployeeListItem(
        id=e.id,
        employee_number=e.employee_number,
        full_name=full_name(e),
        first_name=e.first_name,
        last_name=e.last_name,
        work_email=e.work_email,
        status=e.status,
        hire_date=e.hire_date,
        job_title=_ref(e.job_title),
        department=_ref(e.department),
        location=_ref(e.location),
        manager=S.PersonRef(id=e.manager.id, full_name=full_name(e.manager)) if e.manager else None,
    )


def current_compensation(db: Session, employee_id: uuid.UUID) -> CompensationRecord | None:
    return db.scalars(
        select(CompensationRecord)
        .where(
            CompensationRecord.employee_id == employee_id, CompensationRecord.effective_date <= date.today()
        )
        .order_by(CompensationRecord.effective_date.desc(), CompensationRecord.id)
        .limit(1)
    ).first()


def access_for(auth: AuthContext, e: Employee) -> S.AccessOut:
    is_self = e.user_id is not None and e.user_id == auth.user.id
    perms = auth.permissions
    return S.AccessOut(
        personal=is_self or P.EMPLOYEES_READ_SENSITIVE in perms,
        payroll=is_self or P.COMPENSATION_READ in perms,
        manage=P.EMPLOYEES_MANAGE in perms,
        compensation_manage=P.COMPENSATION_MANAGE in perms,
        documents=is_self or P.DOCUMENTS_READ in perms,
        is_self=is_self,
    )


def to_detail(db: Session, auth: AuthContext, e: Employee) -> S.EmployeeDetail:
    access = access_for(auth, e)
    personal = payroll = None
    if access.personal:
        from app.modules.employees.models import EmergencyContact

        contacts = db.scalars(
            select(EmergencyContact)
            .where(EmergencyContact.employee_id == e.id)
            .order_by(EmergencyContact.name)
        )
        personal = S.PersonalOut(
            **{f: getattr(e, f) for f in PERSONAL_FIELDS},
            emergency_contacts=[
                S.EmergencyContactOut(id=c.id, name=c.name, relationship=c.relationship_, phone=c.phone)
                for c in contacts
            ],
        )
    if access.payroll:
        comp = current_compensation(db, e.id)
        payroll = S.PayrollOut(
            **{f: getattr(e, f) for f in PAYROLL_FIELDS},
            current_compensation=S.CompensationOut.model_validate(comp) if comp else None,
        )
    base = to_list_item(e).model_dump()
    return S.EmployeeDetail(
        **base,
        employment_type=e.employment_type,
        contract_type=e.contract_type,
        work_schedule=e.work_schedule,
        termination_date=e.termination_date,
        termination_reason=e.termination_reason,
        cost_center=_ref(e.cost_center),
        user_id=e.user_id if access.manage else None,
        mother_last_name=e.mother_last_name,
        personal=personal,
        payroll=payroll,
        access=access,
    )


# ---------------------------------------------------------------- writes
def _jsonable(v: Any) -> Any:
    return v.isoformat() if isinstance(v, date) else (str(v) if isinstance(v, uuid.UUID) else v)


def _next_number(db: Session) -> str:
    n = (db.scalar(select(func.count(Employee.id))) or 0) + 1
    while db.scalar(select(Employee.id).where(Employee.employee_number == f"E{n:04d}")) is not None:
        n += 1
    return f"E{n:04d}"


def _check_manager(db: Session, employee_id: uuid.UUID | None, manager_id: uuid.UUID) -> None:
    if employee_id is not None and manager_id == employee_id:
        raise bad_request("manager_cycle", "An employee cannot be their own manager")
    seen: set[uuid.UUID] = set()
    cur: uuid.UUID | None = manager_id
    while cur is not None and cur not in seen:
        if employee_id is not None and cur == employee_id:
            raise bad_request("manager_cycle", "That reporting line would create a cycle")
        seen.add(cur)
        cur = db.scalar(select(Employee.manager_id).where(Employee.id == cur))


def _assert_unique(db: Session, field: str, value: str, exclude: uuid.UUID | None) -> None:
    col = {"curp": Employee.curp_idx, "nss": Employee.nss_idx}.get(field)
    if col is not None:
        q = select(Employee.id).where(col == blind_index(value))
    elif field == "work_email":
        q = select(Employee.id).where(func.lower(Employee.work_email) == value.lower())
    else:  # employee_number
        q = select(Employee.id).where(Employee.employee_number == value)
    if exclude:
        q = q.where(Employee.id != exclude)
    if db.scalar(q) is not None:
        raise conflict("duplicate_identifier", f"Another employee already has this {field}")


def _label(db: Session, field: str, value: Any) -> Any:
    if value is None or field not in REFS:
        return _jsonable(value)
    model, _ = REFS[field]
    obj = db.scalar(select(model).where(model.id == value))  # type: ignore
    if obj is None:
        return None
    return full_name(obj) if model is Employee else (getattr(obj, "name", None) or obj.code)


def apply_changes(db: Session, emp: Employee, patch: dict[str, Any]) -> dict[str, Any]:
    """Applies a flat dict of field->value, validating references/uniqueness. Returns the history diff
    (old/new for core fields; just 'changed' for sensitive sections so secrets never enter history)."""
    changes: dict[str, Any] = {}
    with db.no_autoflush:  # the row is half-built while we validate field by field
        _apply_fields(db, emp, patch, changes)
    return changes


def _apply_fields(db: Session, emp: Employee, patch: dict[str, Any], changes: dict[str, Any]) -> None:
    for key, new in patch.items():
        if new is None and key in REQUIRED:
            raise AppError(422, "validation_error", f"{key} cannot be empty", {"field": key})
        if key in REFS and new is not None:
            ref_or_422(db, REFS[key][0], new, key)
            if key == "manager_id":
                _check_manager(db, emp.id if emp.id and emp in db else None, new)
        if new is not None and key in ("curp", "nss", "work_email", "employee_number"):
            _assert_unique(db, key, new, emp.id if emp in db else None)
        old = getattr(emp, key)
        if old == new:
            continue
        setattr(emp, key, new)
        if key == "curp":
            emp.curp_idx = blind_index(new) if new else None
        if key == "nss":
            emp.nss_idx = blind_index(new) if new else None
        if key in PERSONAL_FIELDS or key in PAYROLL_FIELDS:
            changes[key] = "changed"
        else:
            changes[key.removesuffix("_id")] = [_label(db, key, old), _label(db, key, new)]


def _status_rules(emp: Employee, patch: dict[str, Any]) -> None:
    status = patch.get("status", emp.status)
    if status == "terminated" and emp.termination_date is None and "termination_date" not in patch:
        patch["termination_date"] = date.today()
    elif status != "terminated" and emp.status == "terminated" and "status" in patch:
        patch.setdefault("termination_date", None)
        patch.setdefault("termination_reason", None)


def _need_comp_manage(auth: AuthContext) -> None:
    if P.COMPENSATION_MANAGE not in auth.permissions:
        raise forbidden("You cannot edit payroll or compensation data")


def _autolink(db: Session, emp: Employee) -> None:
    """Link the employee to a company member whose login email equals the work email."""
    if not emp.work_email or emp.user_id is not None:
        return
    from app.modules.identity.models import User

    user = db.scalar(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(func.lower(User.email) == emp.work_email)
    )
    if user and db.scalar(select(Employee.id).where(Employee.user_id == user.id)) is None:
        emp.user_id = user.id


def create_employee(db: Session, auth: AuthContext, data: S.EmployeeCreateIn) -> Employee:
    if data.payroll or data.compensation:
        _need_comp_manage(auth)
    flat: dict[str, Any] = data.model_dump(
        exclude_unset=True, exclude={"personal", "payroll", "compensation"}
    )
    flat["employee_number"] = flat.get("employee_number") or _next_number(db)
    flat.setdefault("status", "active")
    flat.setdefault("employment_type", "full_time")
    for section in (data.personal, data.payroll):
        if section:
            flat.update(section.model_dump(exclude_unset=True))
    if flat["status"] == "terminated":
        flat.setdefault("termination_date", date.today())
    emp = Employee(company_id=auth.company_id)
    db.add(emp)
    emp.id = uuid.uuid4()
    apply_changes(db, emp, flat)
    _autolink(db, emp)
    db.flush()
    db.add(EmployeeChange(employee_id=emp.id, changed_by_user_id=auth.user.id, changes={"event": "created"}))
    if data.compensation:
        add_compensation(db, auth, emp, data.compensation, reason_default="Initial salary")
    audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="employee.created",
        entity_type="employee",
        entity_id=emp.id,
        details={"employee_number": emp.employee_number},
        ip=auth.ip,
    )
    return emp


def update_employee(db: Session, auth: AuthContext, emp: Employee, data: S.EmployeeUpdateIn) -> Employee:
    patch = data.model_dump(exclude_unset=True, exclude={"personal", "payroll"})
    if data.personal:
        patch.update(data.personal.model_dump(exclude_unset=True))
    if data.payroll:
        _need_comp_manage(auth)
        patch.update(data.payroll.model_dump(exclude_unset=True))
    _status_rules(emp, patch)
    changes = apply_changes(db, emp, patch)
    if "work_email" in changes:
        emp.user_id = emp.user_id  # explicit: email edits never silently re-link an existing login
        _autolink(db, emp)
    if changes:
        db.add(EmployeeChange(employee_id=emp.id, changed_by_user_id=auth.user.id, changes=changes))
        audit(
            db,
            company_id=auth.company_id,
            actor_user_id=auth.user.id,
            action="employee.updated",
            entity_type="employee",
            entity_id=emp.id,
            details={"fields": sorted(changes)},
            ip=auth.ip,
        )
    return emp


def add_compensation(
    db: Session, auth: AuthContext, emp: Employee, data: S.CompensationIn, reason_default: str | None = None
) -> CompensationRecord:
    _need_comp_manage(auth)
    rec = CompensationRecord(
        employee_id=emp.id,
        effective_date=data.effective_date,
        daily_salary=data.daily_salary,
        sbc_daily=data.sbc_daily,
        reason=data.reason or reason_default,
        created_by_user_id=auth.user.id,
    )
    db.add(rec)
    db.flush()
    audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="compensation.added",
        entity_type="employee",
        entity_id=emp.id,
        details={"effective_date": data.effective_date.isoformat()},
        ip=auth.ip,
    )  # amounts are deliberately not logged
    return rec


def link_user(db: Session, auth: AuthContext, emp: Employee, user_id: uuid.UUID | None) -> Employee:
    if user_id is not None:
        member = db.scalar(select(Membership).where(Membership.user_id == user_id))  # tenant-scoped
        if member is None:
            raise AppError(
                422, "invalid_reference", "That user is not a member of this company", {"field": "user_id"}
            )
        other = db.scalar(select(Employee.id).where(Employee.user_id == user_id, Employee.id != emp.id))
        if other is not None:
            raise conflict("already_linked", "That login is already linked to another employee")
    emp.user_id = user_id
    db.add(
        EmployeeChange(
            employee_id=emp.id,
            changed_by_user_id=auth.user.id,
            changes={"login": "linked" if user_id else "unlinked"},
        )
    )
    audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="employee.login_linked",
        entity_type="employee",
        entity_id=emp.id,
        details={"linked": user_id is not None},
        ip=auth.ip,
    )
    return emp
