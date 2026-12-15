import uuid
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found

M = TypeVar("M")


def get_or_404[M](db: Session, model: type[M], id_: uuid.UUID, what: str) -> M:
    """Tenant-scoped lookup (the session filter makes other companies' rows invisible -> 404)."""
    obj = db.scalar(select(model).where(model.id == id_))  # type: ignore[attr-defined,arg-type]
    if obj is None:
        raise not_found(what)
    return obj


def ref_or_422[M](db: Session, model: type[M], id_: uuid.UUID | None, field: str) -> M | None:
    if id_ is None:
        return None
    obj = db.scalar(select(model).where(model.id == id_))  # type: ignore[attr-defined,arg-type]
    if obj is None:
        raise AppError(422, "invalid_reference", f"{field} does not exist in this company", {"field": field})
    return obj
