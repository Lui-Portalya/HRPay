"""Demo data for development and manual testing. EVERYTHING here is obviously fake:

* companies are named "TEST Company N (FAKE DATA)"
* every address is under reserved ``companyN.example.com`` (RFC 2606: can never reach a real person)
* employees are "TestNN Employee CompanyN", IDs are synthetic (CURP/RFC start with TEST, NSS/CLABE are
  zero-padded counters with valid check digits, bank is "Test Bank (FAKE)"), documents say FAKE.

Usage:  python -m app.seed            # create (skips if already present)
        python -m app.seed --reset    # delete the fake companies/users and recreate
Never runs when HRPAY_ENV=production.
"""

import argparse
import hashlib
import random
import sys
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import Settings, get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.deps import AuthContext
from app.core.permissions import ALL_PERMISSIONS, Role
from app.core.security import hash_password
from app.core.storage import LocalStorage
from app.core.tenancy import set_tenant, tenant_bypass
from app.models import Base as _Base  # noqa: F401  (registers all models)
from app.modules.employees import mx_ids, service
from app.modules.employees import schemas as S
from app.modules.employees.models import Document, Employee
from app.modules.identity.models import Company, Membership, User
from app.modules.identity.service import create_invitation
from app.modules.org.models import CostCenter, Department, JobTitle, Location

PASSWORD = "TestPassword123!"  # fake accounts only
SUPERADMIN_EMAIL = "superadmin@platform.example.com"  # fake platform operator (not in any company)
_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

ROLE_USERS = [  # (login local-part, role, last_name label)
    ("owner", Role.OWNER, "Owner"),
    ("hr", Role.HR_ADMIN, "HR Admin"),
    ("manager", Role.MANAGER, "Manager"),
    ("employee", Role.EMPLOYEE, "Employee"),
    ("payroll", Role.PAYROLL, "Payroll"),
    ("auditor", Role.AUDITOR, "Auditor"),
]

LOCATIONS = [
    ("Mexico City HQ (FAKE)", "Av. Falsa 123", "Ciudad de Mexico", "CDMX", "00000"),
    ("Guadalajara Office (FAKE)", "Calle Inventada 45", "Guadalajara", "Jalisco", "00000"),
    ("Monterrey Plant (FAKE)", "Blvd. Ficticio 7", "Monterrey", "Nuevo Leon", "00000"),
]
DEPARTMENTS = [  # (name, parent)
    ("Executive", None),
    ("Engineering", None),
    ("Platform", "Engineering"),
    ("Applications", "Engineering"),
    ("Sales", None),
    ("Human Resources", None),
    ("Finance", None),
    ("Operations", None),
]
TITLES = [
    ("Chief Executive", "L7"),
    ("Director", "L6"),
    ("Manager", "L5"),
    ("Senior Specialist", "L4"),
    ("Specialist", "L3"),
    ("Associate", "L2"),
    ("Intern", "L1"),
]
COST_CENTERS = [
    ("CC-100", "Corporate"),
    ("CC-200", "Engineering"),
    ("CC-300", "Sales"),
    ("CC-400", "Operations"),
]

COMPANIES = [
    {"n": 1, "employees": 24, "slug": "test-company-1", "freq": "biweekly"},
    {"n": 2, "employees": 10, "slug": "test-company-2", "freq": "monthly"},
]


# ---- synthetic identifiers (valid check digits, obviously fake) ------------------------------
def fake_curp(i: int) -> str:
    base = "TEST000101HNEXXX" + _ALNUM[i % 36]
    return base + str(mx_ids.curp_check_digit(base))


def fake_nss(i: int) -> str:
    base = f"{i:010d}"
    return base + str(mx_ids.nss_check_digit(base))


def fake_clabe(i: int) -> str:
    base = f"000000{i:011d}"
    return base + str(mx_ids.clabe_check_digit(base))


def fake_pdf(title: str) -> bytes:
    """A tiny but valid one-page PDF that says FAKE."""
    text = f"FAKE TEST DOCUMENT - {title} - not a real document"
    stream = f"BT /F1 14 Tf 40 760 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


# ---- reset ---------------------------------------------------------------------------------
def reset(db: Session, storage: LocalStorage) -> None:
    slugs = [c["slug"] for c in COMPANIES]
    with tenant_bypass(db):
        companies = list(db.scalars(select(Company).where(Company.slug.in_(slugs))))
        ids = [c.id for c in companies]
        for key in db.scalars(select(Document.storage_key).where(Document.company_id.in_(ids))):
            storage.delete(key)
        # Break the employee self-reference first so cascades never fight the FK.
        db.execute(update(Employee).where(Employee.company_id.in_(ids)).values(manager_id=None))
        for c in companies:
            db.delete(c)
        db.flush()
        domains = [f"@company{c['n']}.example.com" for c in COMPANIES] + ["@platform.example.com"]
        for u in db.scalars(select(User)):
            if any(u.email.endswith(d) for d in domains):
                db.delete(u)
    db.commit()


# ---- build one company -----------------------------------------------------------------------
def build_company(
    db: Session, storage: LocalStorage, spec: dict, rng: random.Random, settings: Settings
) -> dict:
    n = spec["n"]
    domain = f"company{n}.example.com"
    company = Company(name=f"TEST Company {n} (FAKE DATA)", slug=spec["slug"], locale="en")
    db.add(company)
    db.flush()
    set_tenant(db, company.id)

    users: dict[str, User] = {}
    pw = hash_password(PASSWORD)
    for local, role, label in ROLE_USERS:
        u = User(email=f"{local}@{domain}", full_name=f"Test {label} Company{n}", password_hash=pw)
        db.add(u)
        db.flush()
        db.add(Membership(company_id=company.id, user_id=u.id, role=role))
        users[local] = u
    db.flush()
    owner_membership = db.scalar(select(Membership).where(Membership.user_id == users["owner"].id))
    assert owner_membership is not None
    auth = AuthContext(
        user=users["owner"],
        membership=owner_membership,
        company=company,
        permissions=ALL_PERMISSIONS,
        ip=None,
    )

    locs = [
        Location(name=nm, street=st, city=ci, state=sa, postal_code=pc, country="MX")
        for nm, st, ci, sa, pc in LOCATIONS[: 3 if n == 1 else 2]
    ]
    db.add_all(locs)
    depts: dict[str, Department] = {}
    for name, parent in DEPARTMENTS if n == 1 else DEPARTMENTS[:1] + DEPARTMENTS[4:7]:
        d = Department(name=name, code=name[:3].upper(), parent_id=depts[parent].id if parent else None)
        db.add(d)
        db.flush()
        depts[name] = d
    titles = {nm: JobTitle(name=nm, level=lv) for nm, lv in TITLES}
    db.add_all(titles.values())
    centers = [CostCenter(code=c, name=nm) for c, nm in COST_CENTERS]
    db.add_all(centers)
    db.flush()

    dept_names = list(depts)
    created: list[Employee] = []

    def make(
        i: int,
        first: str,
        last: str,
        work_email: str,
        title: str,
        dept: str,
        manager: Employee | None,
        hire: date,
        status: str = "active",
        extras: dict | None = None,
    ) -> Employee:
        salary = Decimal(rng.randrange(25000, 150000)) / 100 * 10  # 250.00 - 1500.00 per day
        base_idx = n * 1000 + i
        payload = {
            "employee_number": f"C{n}-{i:04d}",
            "first_name": first,
            "last_name": last,
            "mother_last_name": f"Company{n}",
            "work_email": work_email,
            "hire_date": hire,
            "status": status,
            "employment_type": "full_time",
            "contract_type": rng.choice(["indefinite"] * 4 + ["fixed_term"]),
            "work_schedule": "day",
            "department_id": depts[dept].id,
            "job_title_id": titles[title].id,
            "location_id": rng.choice(locs).id,
            "cost_center_id": rng.choice(centers).id,
            "manager_id": manager.id if manager else None,
            "personal": {
                "personal_email": f"personal{i:02d}@{domain}",
                "phone": f"555-01{i:02d}",
                "birth_date": date(1975 + rng.randrange(0, 28), rng.randrange(1, 13), rng.randrange(1, 28)),
                "nationality": "MX",
                "street": "Calle Falsa 123",
                "neighborhood": "Colonia Ficticia",
                "city": "Ciudad de Mexico",
                "state": "CDMX",
                "postal_code": "00000",
                "country": "MX",
                "curp": fake_curp(base_idx),
                "rfc": f"TEST000101{_ALNUM[base_idx % 36]}XX",
                "nss": fake_nss(base_idx),
            },
            "payroll": {
                "pay_frequency": spec["freq"],
                "bank_name": "Test Bank (FAKE)",
                "clabe": fake_clabe(base_idx),
            },
            "compensation": {
                "effective_date": hire,
                "daily_salary": salary,
                "sbc_daily": (salary * Decimal("1.0452")).quantize(Decimal("0.01")),
                "reason": "Initial salary (FAKE)",
            },
        }
        if extras:
            payload.update(extras)
        emp = service.create_employee(db, auth, S.EmployeeCreateIn.model_validate(payload))
        # a raise for some people, so salary history has more than one row
        if status == "active" and rng.random() < 0.4:
            raise_on = max(hire + timedelta(days=365), date(2023, 1, 1))
            if raise_on < date.today():
                service.add_compensation(
                    db,
                    auth,
                    emp,
                    S.CompensationIn(
                        effective_date=raise_on,
                        daily_salary=(salary * Decimal("1.08")).quantize(Decimal("0.01")),
                        reason="Annual raise (FAKE)",
                    ),
                )
        created.append(emp)
        return emp

    def hire_date() -> date:
        return date(2015, 1, 1) + timedelta(days=rng.randrange(0, 365 * 10))

    # Logins first, so their employee records auto-link by work email.
    ceo = make(1, "Test", "Owner", f"owner@{domain}", "Chief Executive", "Executive", None, date(2015, 3, 1))
    hr = make(2, "Test", "HR Admin", f"hr@{domain}", "Director", "Human Resources", ceo, date(2016, 2, 1))
    mgr_dept = "Engineering" if n == 1 else "Sales"
    mgr = make(3, "Test", "Manager", f"manager@{domain}", "Manager", mgr_dept, ceo, date(2017, 5, 1))
    make(4, "Test", "Employee", f"employee@{domain}", "Specialist", mgr_dept, mgr, date(2021, 8, 16))
    make(5, "Test", "Payroll", f"payroll@{domain}", "Senior Specialist", "Finance", hr, date(2019, 9, 1))
    make(6, "Test", "Auditor", f"auditor@{domain}", "Senior Specialist", "Finance", hr, date(2020, 1, 13))

    managers = [mgr, hr, ceo]
    pool_depts = [d for d in dept_names if d != "Executive"]
    for i in range(7, spec["employees"] + 1):
        title = rng.choice(
            ["Specialist", "Specialist", "Associate", "Senior Specialist", "Manager", "Intern"]
        )
        status = "active"
        extras: dict = {}
        if i == spec["employees"] - 1:
            status = "on_leave"
        if i == spec["employees"]:
            status, extras = (
                "terminated",
                {"termination_reason": "Resigned (FAKE)", "termination_date": date(2025, 6, 30)},
            )
        if i % 9 == 0:
            extras["payroll"] = {
                "pay_frequency": spec["freq"],
                "bank_name": "Test Bank (FAKE)",
                "clabe": fake_clabe(n * 1000 + i),
                "infonavit_credit_number": f"TEST-{i:06d}",
                "infonavit_discount_type": "percentage",
                "infonavit_discount_value": Decimal("20"),
            }
        emp = make(
            i,
            f"Test{i:02d}",
            "Employee",
            f"test{i:02d}@{domain}",
            title,
            rng.choice(pool_depts),
            rng.choice(managers),
            hire_date(),
            status,
            extras,
        )
        if title == "Manager":
            managers.append(emp)

    # a few documents, incl. one expiring soon and one already expired (shows the expiry list)
    uploader = users["hr"]
    docs = [
        (created[3], "Employment contract (FAKE)", "contract", None),
        (created[6], "Passport copy (FAKE)", "identification", date.today() + timedelta(days=12)),
        (created[7], "Work permit (FAKE)", "identification", date.today() - timedelta(days=5)),
        (created[8], "Tax form (FAKE)", "tax", None),
    ]
    for emp, title, cat, exp in docs:
        data = fake_pdf(title)
        db.add(
            Document(
                company_id=company.id,
                employee_id=emp.id,
                category=cat,
                title=title,
                filename=f"{title.split(' (')[0].lower().replace(' ', '_')}.pdf",
                content_type="application/pdf",
                size_bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                storage_key=storage.save(company.id, data),
                expires_on=exp,
                uploaded_by_user_id=uploader.id,
            )
        )

    if n == 1:
        create_invitation(
            db,
            settings,
            company=company,
            actor_id=users["owner"].id,
            actor_role=Role.OWNER,
            email=f"pending.invite@{domain}",
            role="manager",
            ip=None,
        )
    db.flush()
    return {"company": company, "users": users, "count": len(created)}


def _make_superadmin(db: Session) -> None:
    if db.scalar(select(User.id).where(User.email == SUPERADMIN_EMAIL)) is not None:
        return
    db.add(
        User(
            email=SUPERADMIN_EMAIL,
            full_name="Test Super Admin (FAKE)",
            password_hash=hash_password(PASSWORD),
            is_platform_admin=True,
        )
    )


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create FAKE demo data")
    parser.add_argument("--reset", action="store_true", help="delete existing fake companies/users first")
    args = parser.parse_args(argv)
    settings = settings or get_settings()
    if settings.env == "production":
        print("Refusing to seed demo data when HRPAY_ENV=production", file=sys.stderr)
        return 2
    crypto.configure(settings)
    engine = make_engine(settings.database_url)
    storage = LocalStorage(settings.storage_dir)
    sm = make_sessionmaker(engine)
    with sm() as db:
        _make_superadmin(db)  # idempotent; also covers databases seeded before the console existed
        db.commit()
        exists = db.scalar(select(Company.id).where(Company.slug == COMPANIES[0]["slug"])) is not None
        if exists and not args.reset:
            print("Demo data already present. Use --reset to recreate it.")
            return 0
        if args.reset:
            reset(db, storage)
        rng = random.Random(20240501)
        built = []
        for spec in COMPANIES:
            built.append(build_company(db, storage, spec, rng, settings))
            db.info.pop("company_id", None)
        # one person who belongs to both companies (company switcher demo)
        multi = User(
            email="multi@company1.example.com",
            full_name="Test Multi Company1",
            password_hash=hash_password(PASSWORD),
        )
        db.add(multi)
        db.flush()
        for b, role in zip(built, (Role.EMPLOYEE, Role.HR_ADMIN), strict=True):
            db.add(Membership(company_id=b["company"].id, user_id=multi.id, role=role))
        _make_superadmin(db)
        db.commit()

    print("\nFAKE demo data created. All passwords:", PASSWORD, "\n")
    print(f"  Platform console (/platform/login):  {SUPERADMIN_EMAIL}\n")
    for spec, b in zip(COMPANIES, built, strict=True):
        print(f"  {b['company'].name}  ({b['count']} employees)")
        for local, role, _ in ROLE_USERS:
            print(f"    {local}@company{spec['n']}.example.com  ->  {role}")
    print("    multi@company1.example.com  ->  employee in Company 1, hr_admin in Company 2\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
