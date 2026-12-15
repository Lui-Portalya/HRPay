# mypy: disable-error-code="attr-defined,var-annotated,arg-type,operator"
import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.core.deps import AuthContext, DbDep, require
from app.core.errors import conflict
from app.core.queries import get_or_404, ref_or_422
from app.modules.employees.models import Employee
from app.modules.identity.service import audit
from app.modules.org import schemas as S
from app.modules.org.models import CostCenter, Department, JobTitle, Location

ReadAuth = Annotated[AuthContext, Depends(require(P.ORG_READ))]
ManageAuth = Annotated[AuthContext, Depends(require(P.ORG_MANAGE))]


def _crud(
    prefix: str,
    tag: str,
    model: type,
    in_schema: type[BaseModel],
    out_schema: type[BaseModel],
    label: str,
    unique_field: str,
    employee_fk: str | None,
    order_by: Callable,
    before_save: Callable[[Session, object, BaseModel], None] | None = None,
    extra_in_use: Callable[[Session, object], bool] | None = None,
) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=[tag])

    def _dup(db: Session, value: str, exclude: uuid.UUID | None = None) -> None:
        col = getattr(model, unique_field)
        q = select(model.id).where(func.lower(col) == value.lower())  # type: ignore[attr-defined]
        if exclude:
            q = q.where(model.id != exclude)  # type: ignore[attr-defined]
        if db.scalar(q) is not None:
            raise conflict("duplicate", f"A {label} with this {unique_field} already exists")

    @router.get("", response_model=list[out_schema])  # type: ignore[valid-type]
    def list_items(auth: ReadAuth, db: DbDep):
        return list(db.scalars(select(model).order_by(order_by(model))))

    @router.post("", response_model=out_schema, status_code=201)  # type: ignore[valid-type]
    def create_item(body: in_schema, auth: ManageAuth, db: DbDep):  # type: ignore[valid-type]
        _dup(db, getattr(body, unique_field))
        obj = model(**body.model_dump())
        if before_save:
            before_save(db, obj, body)
        db.add(obj)
        db.flush()
        audit(
            db,
            company_id=auth.company_id,
            actor_user_id=auth.user.id,
            action=f"{label}.created",
            entity_type=label,
            entity_id=obj.id,
            details=body.model_dump(mode="json"),
            ip=auth.ip,
        )
        return obj

    @router.patch("/{item_id}", response_model=out_schema)  # type: ignore[valid-type]
    def update_item(item_id: uuid.UUID, body: in_schema, auth: ManageAuth, db: DbDep):  # type: ignore[valid-type]
        obj = get_or_404(db, model, item_id, label)
        _dup(db, getattr(body, unique_field), exclude=obj.id)  # type: ignore[attr-defined]
        if before_save:
            before_save(db, obj, body)
        for k, v in body.model_dump().items():
            setattr(obj, k, v)
        audit(
            db,
            company_id=auth.company_id,
            actor_user_id=auth.user.id,
            action=f"{label}.updated",
            entity_type=label,
            entity_id=obj.id,
            details=body.model_dump(mode="json"),
            ip=auth.ip,
        )
        return obj

    @router.delete("/{item_id}", status_code=204)
    def delete_item(item_id: uuid.UUID, auth: ManageAuth, db: DbDep):
        obj = get_or_404(db, model, item_id, label)
        used = False
        if employee_fk:
            used = (
                db.scalar(
                    select(func.count(Employee.id)).where(getattr(Employee, employee_fk) == obj.id)  # type: ignore[attr-defined]
                )
                > 0
            )
        if extra_in_use and extra_in_use(db, obj):
            used = True
        if used:
            raise conflict("in_use", f"This {label} is still in use and cannot be deleted")
        audit(
            db,
            company_id=auth.company_id,
            actor_user_id=auth.user.id,
            action=f"{label}.deleted",
            entity_type=label,
            entity_id=obj.id,
            ip=auth.ip,
        )
        db.delete(obj)

    return router


def _dept_before_save(db: Session, obj, body: S.DepartmentIn) -> None:
    ref_or_422(db, Department, body.parent_id, "parent_id")
    # No cycles: walk up from the proposed parent; it must never reach this department.
    current_id = obj.id if getattr(obj, "id", None) else None
    seen: set[uuid.UUID] = set()
    pid = body.parent_id
    while pid is not None and pid not in seen:
        if current_id is not None and pid == current_id:
            raise conflict("department_cycle", "A department cannot be its own ancestor")
        seen.add(pid)
        parent = db.scalar(select(Department).where(Department.id == pid))
        pid = parent.parent_id if parent else None


def _dept_has_children(db: Session, obj) -> bool:
    return db.scalar(select(func.count(Department.id)).where(Department.parent_id == obj.id)) > 0


routers = [
    _crud(
        "/api/departments",
        "org",
        Department,
        S.DepartmentIn,
        S.DepartmentOut,
        "department",
        "name",
        "department_id",
        lambda m: m.name,
        _dept_before_save,
        _dept_has_children,
    ),
    _crud(
        "/api/locations",
        "org",
        Location,
        S.LocationIn,
        S.LocationOut,
        "location",
        "name",
        "location_id",
        lambda m: m.name,
    ),
    _crud(
        "/api/cost-centers",
        "org",
        CostCenter,
        S.CostCenterIn,
        S.CostCenterOut,
        "cost_center",
        "code",
        "cost_center_id",
        lambda m: m.code,
    ),
    _crud(
        "/api/job-titles",
        "org",
        JobTitle,
        S.JobTitleIn,
        S.JobTitleOut,
        "job_title",
        "name",
        "job_title_id",
        lambda m: m.name,
    ),
]
