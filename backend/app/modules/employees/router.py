import re
import uuid
from datetime import date, timedelta
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, or_, select

from app.core import permissions as P
from app.core.deps import AuthContext, AuthDep, DbDep, require
from app.core.errors import AppError, bad_request, forbidden, not_found
from app.core.queries import get_or_404
from app.modules.employees import importing, service
from app.modules.employees import schemas as S
from app.modules.employees.models import (
    CompensationRecord,
    Document,
    EmergencyContact,
    Employee,
    EmployeeChange,
)
from app.modules.identity.models import User
from app.modules.identity.schemas import Page
from app.modules.identity.service import audit

router = APIRouter(prefix="/api/employees", tags=["employees"])
docs_router = APIRouter(prefix="/api/documents", tags=["documents"])
org_router = APIRouter(prefix="/api/org", tags=["org"])

ReadAuth = Annotated[AuthContext, Depends(require(P.EMPLOYEES_READ))]
ManageAuth = Annotated[AuthContext, Depends(require(P.EMPLOYEES_MANAGE))]
LimitQ = Annotated[int, Query(ge=1, le=200)]
OffsetQ = Annotated[int, Query(ge=0)]


def _employee(db: DbDep, employee_id: uuid.UUID) -> Employee:
    return get_or_404(db, Employee, employee_id, "Employee")


# ---------------------------------------------------------------- directory
@router.get("", response_model=Page[S.EmployeeListItem])
def list_employees(
    auth: ReadAuth,
    db: DbDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: S.Status | None = None,
    department_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    manager_id: uuid.UUID | None = None,
    limit: LimitQ = 25,
    offset: OffsetQ = 0,
):
    where = []
    if q:
        like = f"%{q.strip().lower()}%"
        full = func.lower(Employee.first_name + " " + Employee.last_name)
        where.append(
            or_(
                full.like(like),
                func.lower(Employee.work_email).like(like),
                func.lower(Employee.employee_number).like(like),
                func.lower(Employee.last_name).like(like),
            )
        )
    for col, val in (
        (Employee.status, status),
        (Employee.department_id, department_id),
        (Employee.location_id, location_id),
        (Employee.manager_id, manager_id),
    ):
        if val is not None:
            where.append(col == val)
    total = db.scalar(select(func.count(Employee.id)).where(*where)) or 0
    rows = db.scalars(
        select(Employee)
        .where(*where)
        .order_by(Employee.last_name, Employee.first_name, Employee.id)
        .limit(limit)
        .offset(offset)
    ).unique()
    return Page[S.EmployeeListItem](
        items=[service.to_list_item(e) for e in rows], total=total, limit=limit, offset=offset
    )


@router.post("", response_model=S.EmployeeDetail, status_code=201)
def create_employee(body: S.EmployeeCreateIn, auth: ManageAuth, db: DbDep):
    emp = service.create_employee(db, auth, body)
    db.flush()
    return service.to_detail(db, auth, emp)


@router.get("/me", response_model=S.EmployeeDetail)
def my_employee_record(auth: AuthDep, db: DbDep):
    emp = db.scalars(select(Employee).where(Employee.user_id == auth.user.id)).first()
    if emp is None:
        raise not_found("Employee record for your login")
    return service.to_detail(db, auth, emp)


@router.post("/import", response_model=S.ImportReport)
async def import_employees(
    request: Request, auth: ManageAuth, db: DbDep, dry_run: bool = True, create_missing: bool = False
):
    body = await request.body()
    if len(body) > 5 * 1024 * 1024:
        raise AppError(413, "too_large", "CSV file is too large (5 MB max)")
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise bad_request("bad_encoding", "The CSV file must be UTF-8 encoded") from None
    return importing.run_import(db, auth, text, dry_run=dry_run, create_missing=create_missing)


@router.get("/{employee_id}", response_model=S.EmployeeDetail)
def get_employee(employee_id: uuid.UUID, auth: ReadAuth, db: DbDep):
    return service.to_detail(db, auth, _employee(db, employee_id))


@router.patch("/{employee_id}", response_model=S.EmployeeDetail)
def update_employee(employee_id: uuid.UUID, body: S.EmployeeUpdateIn, auth: ManageAuth, db: DbDep):
    emp = service.update_employee(db, auth, _employee(db, employee_id), body)
    db.flush()
    return service.to_detail(db, auth, emp)


@router.post("/{employee_id}/link-user", response_model=S.EmployeeDetail)
def link_user(employee_id: uuid.UUID, body: S.LinkUserIn, auth: ManageAuth, db: DbDep):
    emp = service.link_user(db, auth, _employee(db, employee_id), body.user_id)
    db.flush()
    return service.to_detail(db, auth, emp)


@router.put("/{employee_id}/emergency-contacts", response_model=list[S.EmergencyContactOut])
def replace_emergency_contacts(
    employee_id: uuid.UUID, body: S.EmergencyContactsIn, auth: ManageAuth, db: DbDep
):
    emp = _employee(db, employee_id)
    for c in db.scalars(select(EmergencyContact).where(EmergencyContact.employee_id == emp.id)):
        db.delete(c)
    db.flush()
    new = [
        EmergencyContact(employee_id=emp.id, name=c.name, relationship_=c.relationship, phone=c.phone)
        for c in body.contacts
    ]
    db.add_all(new)
    db.add(
        EmployeeChange(
            employee_id=emp.id, changed_by_user_id=auth.user.id, changes={"emergency_contacts": "changed"}
        )
    )
    db.flush()
    return [
        S.EmergencyContactOut(id=c.id, name=c.name, relationship=c.relationship_, phone=c.phone) for c in new
    ]


@router.get("/{employee_id}/history", response_model=list[S.EmployeeChangeOut])
def employee_history(employee_id: uuid.UUID, auth: ManageAuth, db: DbDep):
    emp = _employee(db, employee_id)
    rows = db.scalars(
        select(EmployeeChange)
        .where(EmployeeChange.employee_id == emp.id)
        .order_by(EmployeeChange.changed_at.desc(), EmployeeChange.id)
    )
    emails = {
        u.id: u.email
        for u in db.scalars(
            select(User).where(
                User.id.in_(
                    select(EmployeeChange.changed_by_user_id).where(EmployeeChange.employee_id == emp.id)
                )
            )
        )
    }
    return [
        S.EmployeeChangeOut(
            id=r.id,
            changed_at=r.changed_at,
            changed_by_email=emails.get(r.changed_by_user_id) if r.changed_by_user_id else None,
            changes=r.changes,
        )
        for r in rows
    ]


# ---------------------------------------------------------------- compensation
def _can_see_comp(auth: AuthContext, emp: Employee) -> None:
    if not service.access_for(auth, emp).payroll:
        raise forbidden()


@router.get("/{employee_id}/compensation", response_model=list[S.CompensationOut])
def compensation_history(employee_id: uuid.UUID, auth: AuthDep, db: DbDep):
    emp = _employee(db, employee_id)
    _can_see_comp(auth, emp)
    return list(
        db.scalars(
            select(CompensationRecord)
            .where(CompensationRecord.employee_id == emp.id)
            .order_by(CompensationRecord.effective_date.desc(), CompensationRecord.id)
        )
    )


@router.post("/{employee_id}/compensation", response_model=S.CompensationOut, status_code=201)
def add_compensation(
    employee_id: uuid.UUID,
    body: S.CompensationIn,
    auth: Annotated[AuthContext, Depends(require(P.COMPENSATION_MANAGE))],
    db: DbDep,
):
    return service.add_compensation(db, auth, _employee(db, employee_id), body)


# ---------------------------------------------------------------- documents
_MAGIC = ((b"%PDF-", "application/pdf"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"))


def _sniff(data: bytes) -> str | None:
    return next((ct for magic, ct in _MAGIC if data.startswith(magic)), None)


def _safe_filename(name: str) -> str:
    base = re.sub(r"[\x00-\x1f\\/]", "_", name.strip().split("/")[-1].split("\\")[-1])
    return (base or "file")[:255]


def _doc_out(d: Document) -> S.DocumentOut:
    return S.DocumentOut(
        id=d.id,
        employee_id=d.employee_id,
        category=d.category,
        title=d.title,
        filename=d.filename,
        content_type=d.content_type,
        size_bytes=d.size_bytes,
        expires_on=d.expires_on,
        uploaded_at=d.uploaded_at,
    )


@router.get("/{employee_id}/documents", response_model=list[S.DocumentOut])
def list_documents(employee_id: uuid.UUID, auth: AuthDep, db: DbDep):
    emp = _employee(db, employee_id)
    if not service.access_for(auth, emp).documents:
        raise forbidden()
    return [
        _doc_out(d)
        for d in db.scalars(
            select(Document).where(Document.employee_id == emp.id).order_by(Document.uploaded_at.desc())
        )
    ]


@router.post("/{employee_id}/documents", response_model=S.DocumentOut, status_code=201)
async def upload_document(
    employee_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(require(P.DOCUMENTS_MANAGE))],
    db: DbDep,
    title: Annotated[str, Query(min_length=1, max_length=200)],
    filename: Annotated[str, Query(min_length=1, max_length=255)],
    category: S.DocCategory = "other",
    expires_on: date | None = None,
):
    emp = _employee(db, employee_id)
    limit = request.app.state.settings.max_upload_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise AppError(413, "too_large", f"File exceeds {limit // (1024 * 1024)} MB")
    data = await request.body()
    if not data:
        raise bad_request("empty_file", "The file is empty")
    if len(data) > limit:
        raise AppError(413, "too_large", f"File exceeds {limit // (1024 * 1024)} MB")
    content_type = _sniff(data)
    if content_type is None:
        raise AppError(415, "unsupported_type", "Only PDF, PNG and JPEG files are accepted")
    import hashlib

    key = request.app.state.storage.save(auth.company_id, data)
    doc = Document(
        employee_id=emp.id,
        category=category,
        title=title.strip(),
        filename=_safe_filename(filename),
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_key=key,
        expires_on=expires_on,
        uploaded_by_user_id=auth.user.id,
    )
    db.add(doc)
    db.flush()
    audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="document.uploaded",
        entity_type="document",
        entity_id=doc.id,
        details={"employee_id": str(emp.id), "category": category},
        ip=auth.ip,
    )
    return _doc_out(doc)


@docs_router.get("/expiring", response_model=list[S.ExpiringDocumentOut])
def expiring_documents(
    auth: Annotated[AuthContext, Depends(require(P.DOCUMENTS_READ))],
    db: DbDep,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
):
    horizon = date.today() + timedelta(days=days)
    out = []
    for d, e in db.execute(
        select(Document, Employee)
        .join(Employee, Employee.id == Document.employee_id)
        .where(Document.expires_on.is_not(None), Document.expires_on <= horizon)
        .order_by(Document.expires_on)
    ).unique():
        out.append(
            S.ExpiringDocumentOut(
                **_doc_out(d).model_dump(),
                employee_name=service.full_name(e),
                days_left=(d.expires_on - date.today()).days if d.expires_on else 0,
            )
        )
    return out


@docs_router.get("/{document_id}/download")
def download_document(document_id: uuid.UUID, request: Request, auth: AuthDep, db: DbDep):
    doc = get_or_404(db, Document, document_id, "Document")
    emp = _employee(db, doc.employee_id)
    if not service.access_for(auth, emp).documents:
        raise forbidden()
    data = request.app.state.storage.read(doc.storage_key)
    audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="document.downloaded",
        entity_type="document",
        entity_id=doc.id,
        ip=auth.ip,
    )
    return Response(
        data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(doc.filename)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@docs_router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(require(P.DOCUMENTS_MANAGE))],
    db: DbDep,
):
    doc = get_or_404(db, Document, document_id, "Document")
    audit(
        db,
        company_id=auth.company_id,
        actor_user_id=auth.user.id,
        action="document.deleted",
        entity_type="document",
        entity_id=doc.id,
        details={"title": doc.title},
        ip=auth.ip,
    )
    request.app.state.storage.delete(doc.storage_key)
    db.delete(doc)


# ---------------------------------------------------------------- org chart
@org_router.get("/chart", response_model=list[S.OrgChartNode])
def org_chart(auth: Annotated[AuthContext, Depends(require(P.EMPLOYEES_READ))], db: DbDep):
    emps = list(
        db.scalars(
            select(Employee)
            .where(Employee.status != "terminated")
            .order_by(Employee.last_name, Employee.first_name)
        ).unique()
    )
    ids = {e.id for e in emps}
    children: dict[uuid.UUID | None, list[Employee]] = {}
    for e in emps:
        parent = e.manager_id if e.manager_id in ids else None  # orphaned reports float to the top
        children.setdefault(parent, []).append(e)

    def build(e: Employee, seen: frozenset[uuid.UUID]) -> S.OrgChartNode:
        kids = [build(c, seen | {e.id}) for c in children.get(e.id, []) if c.id not in seen]
        return S.OrgChartNode(
            id=e.id,
            full_name=service.full_name(e),
            status=e.status,
            job_title=e.job_title.name if e.job_title else None,
            department=e.department.name if e.department else None,
            children=kids,
        )

    return [build(r, frozenset()) for r in children.get(None, [])]
