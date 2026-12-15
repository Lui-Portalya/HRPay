import pytest

from tests.conftest import PASSWORD, invite_and_join, signup


def test_invite_accept_flow_and_single_use(client, new_client):
    signup(client)
    r = client.post("/api/invitations", json={"email": "New.Hire@Example.com", "role": "employee"})
    assert r.status_code == 201 and r.json()["email"] == "new.hire@example.com"
    token = r.json()["accept_url"].split("token=")[1]

    anon = new_client()
    look = anon.get("/api/auth/invitation", params={"token": token}).json()
    assert look["company_name"] == "Acme" and look["user_exists"] is False

    r = anon.post(
        "/api/auth/accept-invite",
        json={"token": token, "full_name": "New Hire", "password": PASSWORD},
    )
    assert r.status_code == 200 and r.json()["role"] == "employee"
    assert (
        new_client()
        .post("/api/auth/accept-invite", json={"token": token, "full_name": "x", "password": PASSWORD})
        .status_code
        == 404
    )


def test_accept_requires_name_and_strong_password_for_new_user(client, new_client):
    signup(client)
    token = (
        client.post("/api/invitations", json={"email": "a@b.com", "role": "employee"})
        .json()["accept_url"]
        .split("token=")[1]
    )
    anon = new_client()
    assert (
        anon.post("/api/auth/accept-invite", json={"token": token, "password": PASSWORD}).status_code == 400
    )
    assert (
        anon.post(
            "/api/auth/accept-invite", json={"token": token, "full_name": "A", "password": "short"}
        ).status_code
        == 400
    )


def test_revoked_invitation_cannot_be_used(client, new_client):
    signup(client)
    r = client.post("/api/invitations", json={"email": "a@b.com", "role": "employee"}).json()
    token = r["accept_url"].split("token=")[1]
    assert client.delete(f"/api/invitations/{r['id']}").status_code == 204
    assert (
        new_client()
        .post("/api/auth/accept-invite", json={"token": token, "full_name": "A", "password": PASSWORD})
        .status_code
        == 404
    )


def test_reinviting_replaces_pending_invite(client, new_client):
    signup(client)
    t1 = (
        client.post("/api/invitations", json={"email": "a@b.com", "role": "employee"})
        .json()["accept_url"]
        .split("token=")[1]
    )
    client.post("/api/invitations", json={"email": "a@b.com", "role": "manager"})
    assert len(client.get("/api/invitations").json()) == 1
    assert (
        new_client()
        .post("/api/auth/accept-invite", json={"token": t1, "full_name": "A", "password": PASSWORD})
        .status_code
        == 404
    )


def test_cannot_invite_existing_member(client, new_client):
    signup(client)
    j = new_client()
    _, email = invite_and_join(client, j, "employee")
    r = client.post("/api/invitations", json={"email": email, "role": "manager"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_member"


def test_invalid_role_rejected(client):
    signup(client)
    r = client.post("/api/invitations", json={"email": "a@b.com", "role": "emperor"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_role"


# ------------------------------------------------------------------ permission matrix
# (role, method, path-template, expected status)  -- bodies chosen to be valid
MATRIX = [
    ("owner", "GET", "/api/company", 200),
    ("owner", "GET", "/api/users", 200),
    ("owner", "GET", "/api/audit-logs", 200),
    ("owner", "GET", "/api/invitations", 200),
    ("hr_admin", "GET", "/api/users", 200),
    ("hr_admin", "GET", "/api/audit-logs", 200),
    ("hr_admin", "GET", "/api/invitations", 200),
    ("manager", "GET", "/api/company", 200),
    ("manager", "GET", "/api/users", 200),
    ("manager", "GET", "/api/audit-logs", 403),
    ("manager", "GET", "/api/invitations", 403),
    ("employee", "GET", "/api/company", 200),
    ("employee", "GET", "/api/users", 403),
    ("employee", "GET", "/api/audit-logs", 403),
    ("employee", "GET", "/api/invitations", 403),
    ("payroll", "GET", "/api/users", 200),
    ("payroll", "GET", "/api/audit-logs", 403),
    ("auditor", "GET", "/api/users", 200),
    ("auditor", "GET", "/api/audit-logs", 200),
    ("auditor", "GET", "/api/invitations", 403),
]


@pytest.mark.parametrize(("role", "method", "path", "expected"), MATRIX)
def test_permission_matrix(client, new_client, role, method, path, expected):
    signup(client)
    if role == "owner":
        c = client
    else:
        c = new_client()
        invite_and_join(client, c, role)
    assert c.request(method, path).status_code == expected


@pytest.mark.parametrize("role", ["manager", "employee", "payroll", "auditor"])
def test_non_admin_roles_cannot_write(client, new_client, role):
    signup(client)
    c = new_client()
    invite_and_join(client, c, role)
    members = client.get("/api/users").json()["items"]
    target = members[0]["id"]
    assert c.patch("/api/company", json={"name": "Hacked"}).status_code == 403
    assert c.patch(f"/api/users/{target}", json={"role": "employee"}).status_code == 403
    assert c.delete(f"/api/users/{target}").status_code == 403
    assert c.post("/api/invitations", json={"email": "x@y.com", "role": "employee"}).status_code == 403


def _member_id(c, email):
    return next(m["id"] for m in c.get("/api/users").json()["items"] if m["email"] == email)


def test_owner_can_change_role_and_suspend(client, new_client):
    signup(client)
    j = new_client()
    _, email = invite_and_join(client, j, "employee")
    mid = _member_id(client, email)
    r = client.patch(f"/api/users/{mid}", json={"role": "manager"})
    assert r.status_code == 200 and r.json()["role"] == "manager"
    assert j.get("/api/users").status_code == 200  # manager can now list users
    assert client.patch(f"/api/users/{mid}", json={"status": "suspended"}).status_code == 200
    assert j.get("/api/auth/me").status_code == 401  # suspension is immediate
    assert client.delete(f"/api/users/{mid}").status_code == 204


def test_hr_admin_cannot_touch_owner_or_grant_owner(client, new_client):
    me, owner_email = signup(client)
    hr = new_client()
    invite_and_join(client, hr, "hr_admin")
    emp = new_client()
    _, emp_email = invite_and_join(client, emp, "employee")
    owner_mid = _member_id(client, owner_email)
    assert hr.patch(f"/api/users/{owner_mid}", json={"role": "employee"}).status_code == 403
    assert hr.delete(f"/api/users/{owner_mid}").status_code == 403
    assert hr.patch(f"/api/users/{_member_id(hr, emp_email)}", json={"role": "owner"}).status_code == 403
    assert hr.post("/api/invitations", json={"email": "z@z.com", "role": "owner"}).status_code == 403
    assert hr.post("/api/invitations", json={"email": "z@z.com", "role": "manager"}).status_code == 201


def test_co_owner_can_demote_other_owner_but_not_self(client, new_client):
    signup(client)
    second = new_client()
    _, e2 = invite_and_join(client, second, "owner")
    mid2 = _member_id(client, e2)
    first_mid = next(m["id"] for m in client.get("/api/users").json()["items"] if m["email"] != e2)
    assert second.patch(f"/api/users/{first_mid}", json={"role": "employee"}).status_code == 200
    assert second.patch(f"/api/users/{mid2}", json={"role": "employee"}).status_code == 400
    assert second.delete(f"/api/users/{mid2}").status_code == 400


def test_cannot_demote_only_other_owner_when_actor_is_last(client, new_client):
    """Direct service-level guard: removing the final active owner is a conflict."""
    from sqlalchemy import select

    from app.core.tenancy import tenant_bypass
    from app.modules.identity import service
    from app.modules.identity.models import Membership

    me, _ = signup(client)
    app = client.app
    with app.state.sessionmaker() as db:
        with tenant_bypass(db):
            owner = db.scalar(select(Membership).where(Membership.role == "owner"))
            actor = Membership(company_id=owner.company_id, user_id=owner.user_id, role="owner")
            actor.id = __import__("uuid").uuid4()
        from app.core.errors import AppError

        with pytest.raises(AppError) as e:
            service.update_member(db, target=owner, actor=actor, role="employee", status=None, ip=None)
        assert e.value.code == "last_owner"


def test_audit_log_records_actions(client, new_client):
    signup(client)
    invite_and_join(client, new_client(), "employee")
    client.patch("/api/company", json={"name": "Acme Renamed"})
    items = client.get("/api/audit-logs").json()["items"]
    actions = [i["action"] for i in items]
    for a in ("company.created", "invitation.created", "invitation.accepted", "company.updated"):
        assert a in actions
    assert client.get("/api/audit-logs", params={"action": "company.updated"}).json()["total"] == 1


def test_members_pagination(client, new_client):
    signup(client)
    for i in range(3):
        invite_and_join(client, new_client(), "employee", email=f"p{i}@example.com")
    page = client.get("/api/users", params={"limit": 2, "offset": 0}).json()
    assert page["total"] == 4 and len(page["items"]) == 2
    page2 = client.get("/api/users", params={"limit": 2, "offset": 2}).json()
    assert len(page2["items"]) == 2
    assert {m["id"] for m in page["items"]}.isdisjoint({m["id"] for m in page2["items"]})
