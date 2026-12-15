"""Platform super admin: separate session, cross-company console, suspension."""

import pytest

from app.core.cookies import ACCESS_COOKIE, PLATFORM_COOKIE
from app.core.security import hash_password
from app.modules.identity.models import User
from tests.conftest import PASSWORD

OPS_EMAIL = "ops@platform.example.com"


@pytest.fixture
def make_admin(app):
    def _make(email: str = OPS_EMAIL, active: bool = True, admin: bool = True):
        with app.state.sessionmaker() as db:
            db.add(
                User(
                    email=email,
                    full_name="Test Ops (FAKE)",
                    password_hash=hash_password(PASSWORD),
                    is_platform_admin=admin,
                    is_active=active,
                )
            )
            db.commit()
        return email

    return _make


@pytest.fixture
def ops(new_client, make_admin):
    email = make_admin()
    c = new_client()
    r = c.post("/api/platform/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return c


def test_login_sets_platform_cookie_not_tenant_cookie(new_client, make_admin):
    email = make_admin()
    c = new_client()
    r = c.post("/api/platform/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200
    assert r.json()["email"] == email
    assert PLATFORM_COOKIE in c.cookies
    assert ACCESS_COOKIE not in c.cookies
    assert c.get("/api/platform/me").json()["email"] == email


def test_platform_session_is_not_a_tenant_session(ops):
    assert ops.get("/api/auth/me").status_code == 401
    assert ops.get("/api/employees").status_code == 401
    assert ops.get("/api/users").status_code == 401


def test_tenant_session_is_not_a_platform_session(make_tenant):
    c, _, _ = make_tenant()
    assert c.get("/api/platform/me").status_code == 401
    assert c.get("/api/platform/companies").status_code == 401


def test_even_a_company_owner_cannot_log_in_to_the_console(make_tenant, new_client):
    _, _, email = make_tenant()
    c = new_client()
    r = c.post("/api/platform/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"


def test_platform_admin_cannot_use_tenant_login_without_membership(new_client, make_admin):
    email = make_admin()
    c = new_client()
    assert c.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 403


def test_bad_password_and_inactive_account_rejected(new_client, make_admin):
    email = make_admin()
    c = new_client()
    assert c.post("/api/platform/auth/login", json={"email": email, "password": "nope"}).status_code == 401
    make_admin("gone@platform.example.com", active=False)
    r = c.post("/api/platform/auth/login", json={"email": "gone@platform.example.com", "password": PASSWORD})
    assert r.status_code == 401


def test_login_is_throttled(new_client, make_admin):
    email = make_admin()
    c = new_client()
    for _ in range(5):
        c.post("/api/platform/auth/login", json={"email": email, "password": "wrong"})
    r = c.post("/api/platform/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 429


def test_revoking_the_flag_locks_out_an_existing_session(ops, app):
    assert ops.get("/api/platform/me").status_code == 200
    with app.state.sessionmaker() as db:
        u = db.query(User).filter_by(email=OPS_EMAIL).one()
        u.is_platform_admin = False
        db.commit()
    assert ops.get("/api/platform/me").status_code == 401


def test_logout_clears_the_session(ops):
    assert ops.post("/api/platform/auth/logout").status_code == 204
    assert ops.get("/api/platform/me").status_code == 401


def test_csrf_is_required_for_state_changes(ops, make_tenant):
    _, me, _ = make_tenant("Csrf Co")
    cid = me["company"]["id"]
    csrf = ops.cookies.get("hrpay_csrf")
    r = ops.patch(
        f"/api/platform/companies/{cid}/status", json={"status": "suspended"}, headers={"X-CSRF-Token": "bad"}
    )
    assert r.status_code == 403
    assert csrf


def test_list_and_detail_show_every_company_with_counts(ops, make_tenant):
    a, me_a, _ = make_tenant("Alpha Co")
    make_tenant("Beta Co")
    a.post(
        "/api/employees",
        json={"first_name": "Test", "last_name": "One", "hire_date": "2024-01-01"},
    )
    page = ops.get("/api/platform/companies").json()
    assert page["total"] == 2
    by_name = {c["name"]: c for c in page["items"]}
    assert by_name["Alpha Co"]["employee_count"] == 1
    assert by_name["Alpha Co"]["member_count"] == 1
    assert by_name["Beta Co"]["employee_count"] == 0
    assert ops.get("/api/platform/companies", params={"q": "alp"}).json()["total"] == 1

    d = ops.get(f"/api/platform/companies/{me_a['company']['id']}").json()
    assert d["status"] == "active"
    assert [m["role"] for m in d["members"]] == ["owner"]
    # accounts only: no employee/personal/salary data anywhere in the payload
    assert "employees" not in d and "personal" not in str(d) and "salary" not in str(d)


def test_unknown_company_is_404(ops):
    assert ops.get("/api/platform/companies/00000000-0000-0000-0000-000000000001").status_code == 404


def test_stats(ops, make_tenant):
    make_tenant("Co A")
    make_tenant("Co B")
    s = ops.get("/api/platform/stats").json()
    assert s["companies"] == 2 and s["active_companies"] == 2 and s["suspended_companies"] == 0
    assert s["users"] == 3  # two owners + the operator


def test_suspend_locks_members_out_everywhere_and_reactivate_restores(ops, make_tenant, new_client):
    owner, me, email = make_tenant("Suspend Co")
    cid = me["company"]["id"]
    assert owner.get("/api/auth/me").status_code == 200

    r = ops.patch(
        f"/api/platform/companies/{cid}/status", json={"status": "suspended", "reason": "unpaid (FAKE)"}
    )
    assert r.status_code == 200
    assert r.json()["status"] == "suspended" and r.json()["suspended_reason"] == "unpaid (FAKE)"

    # existing session dies immediately
    r = owner.get("/api/employees")
    assert r.status_code == 403 and r.json()["error"]["code"] == "company_suspended"
    # refresh and new login are refused too
    assert owner.post("/api/auth/refresh").status_code == 401
    fresh = new_client()
    r = fresh.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 403 and r.json()["error"]["code"] == "company_suspended"
    # filtered from the other lists
    assert ops.get("/api/platform/companies", params={"status": "suspended"}).json()["total"] == 1
    assert ops.get("/api/platform/stats").json()["suspended_companies"] == 1

    r = ops.patch(f"/api/platform/companies/{cid}/status", json={"status": "active"})
    assert r.json()["status"] == "active" and r.json()["suspended_at"] is None
    assert fresh.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200


def test_suspension_is_audited_in_the_company_log(ops, make_tenant):
    owner, me, _ = make_tenant("Audit Co")
    cid = me["company"]["id"]
    ops.patch(f"/api/platform/companies/{cid}/status", json={"status": "suspended", "reason": "test"})
    ops.patch(f"/api/platform/companies/{cid}/status", json={"status": "active"})
    logs = owner.get("/api/audit-logs", params={"limit": 50}).json()["items"]
    actions = [(row["action"], row["actor_email"]) for row in logs if row["action"].startswith("platform.")]
    assert ("platform.company_suspended", OPS_EMAIL) in actions
    assert ("platform.company_reactivated", OPS_EMAIL) in actions


def test_multi_company_user_skips_a_suspended_company(ops, make_tenant, new_client):
    owner_a, me_a, email_a = make_tenant("Keep Co")
    owner_b, me_b, _ = make_tenant("Drop Co")
    from tests.conftest import invite_and_join

    joiner = new_client()
    invite_and_join(owner_b, joiner, "employee", email=email_a)  # owner A also joins company B
    ops.patch(f"/api/platform/companies/{me_b['company']['id']}/status", json={"status": "suspended"})
    me = new_client()
    r = me.post("/api/auth/login", json={"email": email_a, "password": PASSWORD})
    assert r.status_code == 200
    assert [m["company_name"] for m in r.json()["memberships"]] == ["Keep Co"]
    r = me.post("/api/auth/switch-company", json={"company_id": me_b["company"]["id"]})
    assert r.status_code == 403


def test_invalid_status_is_rejected(ops, make_tenant):
    _, me, _ = make_tenant()
    r = ops.patch(f"/api/platform/companies/{me['company']['id']}/status", json={"status": "deleted"})
    assert r.status_code == 422


def test_create_platform_admin_cli(app, settings, monkeypatch):
    from app import create_platform_admin as cli

    monkeypatch.setenv("HRPAY_DATABASE_URL", settings.database_url)
    from app.core import config

    config.get_settings.cache_clear()
    assert (
        cli.main(["--email", "New.Ops@Platform.example.com", "--name", "New Ops"], password="a-long-password")
        == 0
    )
    with app.state.sessionmaker() as db:
        u = db.query(User).filter_by(email="new.ops@platform.example.com").one()
        assert u.is_platform_admin
    assert cli.main(["--email", "x@platform.example.com", "--name", "X"], password="short") == 1
    config.get_settings.cache_clear()


def test_seed_creates_a_fake_super_admin(settings, app):
    from app import seed

    assert seed.main([], settings=settings) == 0
    with app.state.sessionmaker() as db:
        u = db.query(User).filter_by(email=seed.SUPERADMIN_EMAIL).one()
        assert u.is_platform_admin and "FAKE" in u.full_name
    assert seed.main(["--reset"], settings=settings) == 0  # survives a reset, still exactly one
    with app.state.sessionmaker() as db:
        assert db.query(User).filter_by(email=seed.SUPERADMIN_EMAIL).count() == 1
