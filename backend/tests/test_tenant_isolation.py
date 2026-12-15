"""Company A must never see or touch Company B's data, through any endpoint or the ORM."""

import uuid

import pytest
from sqlalchemy import select

from app.core.tenancy import CrossTenantWriteError, set_tenant, tenant_bypass
from app.modules.identity.models import AuditLog, Invitation, Membership
from tests.conftest import PASSWORD, invite_and_join


@pytest.fixture
def two_tenants(make_tenant, new_client):
    a, a_me, a_email = make_tenant("Alpha Corp")
    b, b_me, b_email = make_tenant("Beta Corp")
    # Give each tenant extra rows: a member, a pending invite.
    invite_and_join(a, new_client(), "employee", email="alpha-emp@example.com")
    invite_and_join(b, new_client(), "employee", email="beta-emp@example.com")
    ia = a.post("/api/invitations", json={"email": "alpha-pending@example.com", "role": "manager"}).json()
    ib = b.post("/api/invitations", json={"email": "beta-pending@example.com", "role": "manager"}).json()
    return {"a": a, "b": b, "a_me": a_me, "b_me": b_me, "inv_a": ia, "inv_b": ib}


def test_member_lists_are_disjoint(two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    ea = {m["email"] for m in a.get("/api/users").json()["items"]}
    eb = {m["email"] for m in b.get("/api/users").json()["items"]}
    assert "alpha-emp@example.com" in ea and "beta-emp@example.com" not in ea
    assert "beta-emp@example.com" in eb and "alpha-emp@example.com" not in eb


def test_audit_and_invitation_lists_are_disjoint(two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    assert {i["email"] for i in a.get("/api/invitations").json()} == {"alpha-pending@example.com"}
    assert {i["email"] for i in b.get("/api/invitations").json()} == {"beta-pending@example.com"}
    for c, other in ((a, "beta"), (b, "alpha")):
        blob = str(c.get("/api/audit-logs", params={"limit": 200}).json()).lower()
        assert other not in blob


def test_cross_tenant_member_access_is_404(two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    b_member = b.get("/api/users").json()["items"][-1]["id"]
    assert a.patch(f"/api/users/{b_member}", json={"role": "auditor"}).status_code == 404
    assert a.delete(f"/api/users/{b_member}").status_code == 404
    # ...and B's member is untouched.
    assert next(m for m in b.get("/api/users").json()["items"] if m["id"] == b_member)["role"] != "auditor"


def test_cross_tenant_invitation_revoke_is_404(two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    assert a.delete(f"/api/invitations/{two_tenants['inv_b']['id']}").status_code == 404
    assert len(b.get("/api/invitations").json()) == 1


def test_company_endpoint_only_returns_own_company(two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    assert a.get("/api/company").json()["name"] == "Alpha Corp"
    assert b.get("/api/company").json()["name"] == "Beta Corp"
    a.patch("/api/company", json={"name": "Alpha Renamed"})
    assert b.get("/api/company").json()["name"] == "Beta Corp"


def test_token_for_company_you_do_not_belong_to_is_rejected(two_tenants, settings, new_client):
    from app.core.security import create_access_token

    a_user = two_tenants["a_me"]["user"]["id"]
    b_company = two_tenants["b_me"]["company"]["id"]
    forged = create_access_token(secret=settings.secret_key, user_id=a_user, company_id=b_company, minutes=5)
    r = new_client().get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_cannot_switch_into_other_company(two_tenants):
    a = two_tenants["a"]
    r = a.post("/api/auth/switch-company", json={"company_id": two_tenants["b_me"]["company"]["id"]})
    assert r.status_code == 403


def test_invitation_for_other_company_cannot_be_seen_via_lookup_of_wrong_token(two_tenants, new_client):
    assert new_client().get("/api/auth/invitation", params={"token": "x" * 20}).status_code == 404


# ------------------------------------------------------------------ ORM-level guard
def test_orm_scoping_filters_selects(two_tenants, app):
    a_cid = uuid.UUID(two_tenants["a_me"]["company"]["id"])
    with app.state.sessionmaker() as db:
        with tenant_bypass(db):
            all_rows = db.scalars(select(Membership)).unique().all()
        assert len({m.company_id for m in all_rows}) == 2
        set_tenant(db, a_cid)
        scoped = db.scalars(select(Membership)).unique().all()
        assert scoped and {m.company_id for m in scoped} == {a_cid}
        assert {i.company_id for i in db.scalars(select(Invitation)).unique()} == {a_cid}
        assert {r.company_id for r in db.scalars(select(AuditLog)).unique()} == {a_cid}


def test_orm_refuses_cross_tenant_writes(two_tenants, app):
    a_cid = uuid.UUID(two_tenants["a_me"]["company"]["id"])
    b_cid = uuid.UUID(two_tenants["b_me"]["company"]["id"])
    with app.state.sessionmaker() as db:
        set_tenant(db, a_cid)
        db.add(AuditLog(company_id=b_cid, action="x", entity_type="x"))
        with pytest.raises(CrossTenantWriteError):
            db.flush()
        db.rollback()
        db.add(AuditLog(action="stamped", entity_type="x"))  # company_id auto-stamped
        db.flush()
        row = db.scalar(select(AuditLog).where(AuditLog.action == "stamped"))
        assert row.company_id == a_cid


def test_orm_refuses_modifying_other_tenants_row(two_tenants, app):
    a_cid = uuid.UUID(two_tenants["a_me"]["company"]["id"])
    with app.state.sessionmaker() as db:
        with tenant_bypass(db):
            foreign = db.scalar(select(Membership).where(Membership.company_id != a_cid))
        set_tenant(db, a_cid)
        foreign.role = "owner"
        with pytest.raises(CrossTenantWriteError):
            db.flush()
        db.rollback()


def test_shared_user_sees_per_company_data_after_switch(make_tenant, new_client):
    """One person in two companies: data follows the *active* company."""
    a, a_me, a_email = make_tenant("Alpha Corp")
    b, _, _ = make_tenant("Beta Corp")
    token = (
        b.post("/api/invitations", json={"email": a_email, "role": "employee"})
        .json()["accept_url"]
        .split("token=")[1]
    )
    a.post("/api/auth/accept-invite", json={"token": token, "password": PASSWORD})  # now active in Beta
    assert a.get("/api/company").json()["name"] == "Beta Corp"
    assert a.get("/api/users").status_code == 403  # employee in Beta
    a.post("/api/auth/switch-company", json={"company_id": a_me["company"]["id"]})
    assert a.get("/api/company").json()["name"] == "Alpha Corp"
    assert a.get("/api/users").status_code == 200  # owner in Alpha
