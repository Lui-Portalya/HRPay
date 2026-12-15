"""CSV import. All-or-nothing: either every row is valid and created, or nothing is written."""

import csv
import io
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import AuthContext
from app.core.errors import AppError
from app.modules.employees import schemas as S
from app.modules.employees import service
from app.modules.employees.models import Employee
from app.modules.identity.service import audit
from app.modules.org.models import CostCenter, Department, JobTitle, Location

MAX_ROWS = 1000
REQUIRED_COLUMNS = {"first_name", "last_name", "hire_date"}
CORE_COLUMNS = {
    "employee_number",
    "first_name",
    "last_name",
    "mother_last_name",
    "work_email",
    "hire_date",
    "status",
    "employment_type",
    "contract_type",
    "work_schedule",
}
PERSONAL_COLUMNS = {"phone", "personal_email", "birth_date", "curp", "rfc", "nss"}
LOOKUP_COLUMNS = {"department", "location", "job_title", "cost_center", "manager_employee_number"}
ALL_COLUMNS = CORE_COLUMNS | PERSONAL_COLUMNS | LOOKUP_COLUMNS


def _lookup(db: Session, model: Any, field: str) -> dict[str, Any]:
    return {getattr(o, field).lower(): o for o in db.scalars(select(model))}


def run_import(
    db: Session, auth: AuthContext, text: str, *, dry_run: bool, create_missing: bool
) -> S.ImportReport:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    headers = [h.strip() for h in (reader.fieldnames or [])]
    header_errors = [f"Missing required column: {c}" for c in sorted(REQUIRED_COLUMNS - set(headers))]
    header_errors += [f"Unknown column: {c}" for c in headers if c not in ALL_COLUMNS]
    if header_errors:
        return S.ImportReport(
            dry_run=dry_run, total=0, valid=0, created=0, rows=[], header_errors=header_errors
        )
    raw_rows = list(reader)
    if len(raw_rows) > MAX_ROWS:
        raise AppError(413, "too_many_rows", f"At most {MAX_ROWS} rows per import")

    deps = _lookup(db, Department, "name")
    locs = _lookup(db, Location, "name")
    titles = _lookup(db, JobTitle, "name")
    centers = _lookup(db, CostCenter, "code")
    existing_numbers = {n.lower() for n in db.scalars(select(Employee.employee_number))}
    existing_emails = {e.lower() for e in db.scalars(select(Employee.work_email)) if e}

    results: list[S.ImportRowResult] = []
    parsed: list[tuple[int, S.EmployeeCreateIn, dict[str, str]]] = []
    seen_numbers: set[str] = set()
    seen_emails: set[str] = set()
    to_create: dict[str, set[str]] = {
        "department": set(),
        "location": set(),
        "job_title": set(),
        "cost_center": set(),
    }

    for i, raw in enumerate(raw_rows, start=2):  # header is row 1
        row = {k.strip(): (v or "").strip() for k, v in raw.items() if k}
        errors: list[str] = []
        number = row.get("employee_number") or None
        if number:
            if number.lower() in existing_numbers | seen_numbers:
                errors.append(f"employee_number {number} already exists")
            seen_numbers.add(number.lower())
        email = (row.get("work_email") or "").lower()
        if email:
            if email in existing_emails | seen_emails:
                errors.append(f"work_email {email} already exists")
            seen_emails.add(email)

        for col, table in (
            ("department", deps),
            ("location", locs),
            ("job_title", titles),
            ("cost_center", centers),
        ):
            val = row.get(col)
            if val and val.lower() not in table:
                if create_missing:
                    to_create[col].add(val)
                else:
                    errors.append(f"unknown {col}: {val}")

        payload: dict[str, Any] = {k: v for k, v in row.items() if k in CORE_COLUMNS and v}
        personal = {k: v for k, v in row.items() if k in PERSONAL_COLUMNS and v}
        if personal:
            payload["personal"] = personal
        try:
            data = S.EmployeeCreateIn.model_validate(payload)
        except ValidationError as e:
            for err in e.errors():
                loc = ".".join(str(p) for p in err["loc"])
                errors.append(f"{loc}: {err['msg']}")
            data = None
        results.append(S.ImportRowResult(row=i, ok=not errors, employee_number=number, errors=errors))
        if data is not None and not errors:
            parsed.append((i, data, row))

    # manager references: must exist in DB or elsewhere in the file
    file_numbers = {r.employee_number.lower() for r in results if r.employee_number}
    db_numbers = existing_numbers
    for res, (_, _, row) in zip([r for r in results if r.ok], parsed, strict=False):
        m = row.get("manager_employee_number")
        if m and m.lower() not in file_numbers | db_numbers:
            res.ok = False
            res.errors.append(f"unknown manager_employee_number: {m}")

    valid = sum(1 for r in results if r.ok)
    all_ok = valid == len(results) and len(results) > 0
    report = S.ImportReport(dry_run=dry_run, total=len(results), valid=valid, created=0, rows=results)
    if dry_run or not all_ok:
        return report

    # ---- apply (single transaction; request teardown commits or rolls back)
    for col, model, label in (
        ("department", Department, deps),
        ("location", Location, locs),
        ("job_title", JobTitle, titles),
    ):
        for name in sorted(to_create[col]):
            obj = model(name=name)
            db.add(obj)
            db.flush()
            label[name.lower()] = obj
    for code in sorted(to_create["cost_center"]):
        cc = CostCenter(code=code, name=code)
        db.add(cc)
        db.flush()
        centers[code.lower()] = cc

    created: dict[str, Employee] = {}
    pending_managers: list[tuple[Employee, str]] = []
    for _, data, row in parsed:
        data.department_id = deps[row["department"].lower()].id if row.get("department") else None
        data.location_id = locs[row["location"].lower()].id if row.get("location") else None
        data.job_title_id = titles[row["job_title"].lower()].id if row.get("job_title") else None
        data.cost_center_id = centers[row["cost_center"].lower()].id if row.get("cost_center") else None
        emp = service.create_employee(db, auth, data)
        created[emp.employee_number.lower()] = emp
        if row.get("manager_employee_number"):
            pending_managers.append((emp, row["manager_employee_number"].lower()))
    db.flush()
    for emp, mnum in pending_managers:
        mgr = created.get(mnum) or db.scalar(
            select(Employee).where(func.lower(Employee.employee_number) == mnum)
        )
        assert mgr is not None
        service._check_manager(db, emp.id, mgr.id)
        emp.manager_id = mgr.id
        db.flush()
    audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="employee.imported",
        entity_type="employee",
        entity_id=uuid.uuid4().hex[:8],
        details={"count": len(created)},
        ip=auth.ip,
    )
    report.created = len(created)
    report.dry_run = False
    return report
