import pytest
from sqlalchemy import select

from app import seed
from app.core.config import Settings
from app.core.tenancy import tenant_bypass
from app.models import Base
from app.modules.employees.models import Employee
from app.modules.identity.models import Company, User

PASSWORD = seed.PASSWORD


@pytest.fixture
def seeded(app, settings, capsys):
    Base.metadata.create_all(app.state.engine)
    assert seed.main([], settings=settings) == 0
    capsys.readouterr()
    return app


def login(new_client, email):
    c = new_client()
    r = c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, (email, r.text)
    return c, r.json()


def test_everything_is_obviously_fake(seeded):
    with seeded.state.sessionmaker() as db, tenant_bypass(db):
        companies = list(db.scalars(select(Company)))
        assert len(companies) == 2
        assert all(c.name.startswith("TEST Company") and "FAKE" in c.name for c in companies)
        for u in db.scalars(select(User)):
            assert u.email.endswith(
                ("@company1.example.com", "@company2.example.com", "@platform.example.com")
            ), u.email
            assert u.full_name.startswith("Test"), u.full_name
        emps = list(db.scalars(select(Employee)).unique())
        assert len(emps) == 34
        for e in emps:
            assert e.first_name.startswith("Test"), e.first_name
            assert e.work_email.endswith(("@company1.example.com", "@company2.example.com"))
            assert e.curp.startswith("TEST") and e.rfc.startswith("TEST")
            assert e.bank_name == "Test Bank (FAKE)"
            assert e.employee_number.startswith(("C1-", "C2-"))


def test_seed_is_idempotent_and_reset_recreates(seeded, settings, capsys):
    assert seed.main([], settings=settings) == 0
    assert "already present" in capsys.readouterr().out
    with seeded.state.sessionmaker() as db, tenant_bypass(db):
        assert len(list(db.scalars(select(Company)))) == 2
    assert seed.main(["--reset"], settings=settings) == 0
    with seeded.state.sessionmaker() as db, tenant_bypass(db):
        assert len(list(db.scalars(select(Company)))) == 2
        assert len(list(db.scalars(select(User)))) == 14  # 6 roles x 2 companies + multi + super admin
        assert len(list(db.scalars(select(Employee)).unique())) == 34


def test_refuses_production(settings, tmp_path, capsys):
    prod = Settings(
        env="production",
        secret_key="s" * 40,
        cookie_secure=True,
        encryption_keys="k" * 43 + "=",
        database_url=settings.database_url,
    )
    assert seed.main([], settings=prod) == 2
    assert "Refusing" in capsys.readouterr().err


@pytest.mark.parametrize("role", ["owner", "hr", "manager", "employee", "payroll", "auditor"])
def test_every_seeded_login_works_for_both_companies(seeded, new_client, role):
    for n in (1, 2):
        c, me = login(new_client, f"{role}@company{n}.example.com")
        assert me["company"]["name"] == f"TEST Company {n} (FAKE DATA)"
        assert c.get("/api/employees").json()["total"] >= 10


def test_seeded_roles_see_the_right_things(seeded, new_client):
    owner, _ = login(new_client, "owner@company1.example.com")
    assert owner.get("/api/employees").json()["total"] == 24
    emp_c, me = login(new_client, "employee@company1.example.com")
    own = emp_c.get("/api/employees/me").json()
    assert own["work_email"] == "employee@company1.example.com" and own["personal"] and own["payroll"]
    assert me["employee_id"] == own["id"]
    boss_id = next(
        e["id"]
        for e in owner.get("/api/employees", params={"limit": 100}).json()["items"]
        if e["work_email"] == "owner@company1.example.com"
    )
    assert emp_c.get(f"/api/employees/{boss_id}").json()["payroll"] is None
    aud, _ = login(new_client, "auditor@company1.example.com")
    assert aud.get("/api/audit-logs").json()["total"] > 20
    pay, _ = login(new_client, "payroll@company1.example.com")
    d = pay.get(f"/api/employees/{boss_id}").json()
    assert d["payroll"]["current_compensation"]["daily_salary"] and d["personal"]["curp"].startswith("TEST")
    assert pay.get("/api/audit-logs").status_code == 403


def test_seeded_tenants_are_isolated(seeded, new_client):
    o1, _ = login(new_client, "owner@company1.example.com")
    o2, _ = login(new_client, "owner@company2.example.com")
    assert o2.get("/api/employees").json()["total"] == 10
    n1 = {e["employee_number"] for e in o1.get("/api/employees", params={"limit": 100}).json()["items"]}
    n2 = {e["employee_number"] for e in o2.get("/api/employees", params={"limit": 100}).json()["items"]}
    assert all(n.startswith("C1-") for n in n1) and all(n.startswith("C2-") for n in n2)
    c2_emp = next(iter(o2.get("/api/employees").json()["items"]))["id"]
    assert o1.get(f"/api/employees/{c2_emp}").status_code == 404


def test_multi_company_login_and_switch(seeded, new_client):
    c, me = login(new_client, "multi@company1.example.com")
    assert {m["role"] for m in me["memberships"]} == {"employee", "hr_admin"}
    other = next(m for m in me["memberships"] if m["role"] == "hr_admin")
    r = c.post("/api/auth/switch-company", json={"company_id": other["company_id"]})
    assert r.json()["role"] == "hr_admin"


def test_seeded_org_structure_documents_and_chart(seeded, new_client):
    hr, _ = login(new_client, "hr@company1.example.com")
    assert len(hr.get("/api/locations").json()) == 3
    assert {d["name"] for d in hr.get("/api/departments").json()} >= {"Engineering", "Platform", "Sales"}
    expiring = hr.get("/api/documents/expiring", params={"days": 30}).json()
    assert sorted(i["days_left"] for i in expiring) == [-5, 12]
    doc = hr.get(f"/api/employees/{expiring[0]['employee_id']}/documents").json()[0]
    pdf = hr.get(f"/api/documents/{doc['id']}/download").content
    assert pdf.startswith(b"%PDF-") and b"FAKE" in pdf
    chart = hr.get("/api/org/chart").json()
    assert len(chart) >= 1 and chart[0]["children"]
    statuses = {e["status"] for e in hr.get("/api/employees", params={"limit": 100}).json()["items"]}
    assert statuses == {"active", "on_leave", "terminated"}
    assert len(hr.get("/api/invitations").json()) == 1  # the pending demo invitation
