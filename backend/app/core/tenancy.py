"""Tenant isolation safety net.

Every table that carries ``company_id`` inherits ``TenantMixin``. Once a request is
authenticated, ``session.info["company_id"]`` is set and:

* every ORM SELECT on a tenant table is automatically filtered by that company;
* any new tenant row is stamped with that company (and rejected if it names another).

Cross-company access (e.g. listing all of a user's memberships at login) must be explicit
through ``tenant_bypass``, which keeps it greppable and reviewable.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import event
from sqlalchemy.orm import Session, with_loader_criteria

from app.core.models_base import TenantMixin

_KEY = "company_id"


def set_tenant(session: Session, company_id: uuid.UUID) -> None:
    session.info[_KEY] = company_id


def current_tenant(session: Session) -> uuid.UUID | None:
    return session.info.get(_KEY)


@contextmanager
def tenant_bypass(session: Session) -> Iterator[None]:
    """Temporarily disable tenant scoping. Use sparingly and only with explicit filters."""
    previous = session.info.pop(_KEY, None)
    try:
        yield
    finally:
        if previous is not None:
            session.info[_KEY] = previous


class CrossTenantWriteError(Exception):
    pass


@event.listens_for(Session, "do_orm_execute")
def _scope_selects(state) -> None:
    cid = state.session.info.get(_KEY)
    if cid is None or not state.is_select:
        return
    state.statement = state.statement.options(
        with_loader_criteria(
            TenantMixin,
            lambda cls: cls.company_id == cid,
            include_aliases=True,
        )
    )


@event.listens_for(Session, "before_flush")
def _stamp_new_rows(session: Session, _ctx, _instances) -> None:
    cid = session.info.get(_KEY)
    if cid is None:
        return
    for obj in session.new:
        if isinstance(obj, TenantMixin):
            if obj.company_id is None:
                obj.company_id = cid
            elif obj.company_id != cid:
                raise CrossTenantWriteError(
                    f"{type(obj).__name__} belongs to another company than the current tenant"
                )
    for obj in session.dirty:
        if isinstance(obj, TenantMixin) and obj.company_id != cid:
            raise CrossTenantWriteError(f"{type(obj).__name__} modified outside current tenant")
